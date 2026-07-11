from __future__ import annotations

import json
import logging
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Literal
from uuid import UUID, uuid4

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from app.config.settings import database_backend, evaluation_store_path as configured_evaluation_store_path
from app.services.supabase_service import get_admin_client, is_configured as supabase_is_configured
from app.utils.observability import add_trace_outputs, trace_block
from app.utils.text_cleanup import contains_placeholder_reference_language

logger = logging.getLogger(__name__)

DEFAULT_EVALUATOR_MODEL = "gpt-4.1-mini"

RouteType = Literal["blog", "rag", "refinement"]

EVALUATOR_SYSTEM = """You are a quality evaluator for an AI research/content platform.
Score the assistant output against the user request and available metadata.

Rules:
- Be strict but fair.
- Do not rewrite the answer.
- Do not produce long prose.
- Return strict JSON only.
- Do not expose hidden reasoning.
- Use null or empty arrays where unknown.
- Do not hallucinate missing source metadata.
- Current user request overrides memory preferences.
- Placeholder reference language such as "available upon request" is not acceptable in user-facing output.
- Score each dimension from 0 to 10.
"""


class EvaluationScores(BaseModel):
    instruction_following: int = Field(ge=0, le=10)
    grounding: int = Field(ge=0, le=10)
    structure: int = Field(ge=0, le=10)
    citation_quality: int = Field(ge=0, le=10)
    completeness: int = Field(ge=0, le=10)
    conciseness: int = Field(ge=0, le=10)
    overall: int = Field(ge=0, le=10)


class EvaluationRecord(BaseModel):
    evaluation_id: str
    request_id: str
    user_id: str | None = None
    route_type: RouteType
    intent: str | None = None
    created_at: str
    model: str
    scores: EvaluationScores
    flags: list[str] = Field(default_factory=list)
    summary: str = ""
    recommendations: list[str] = Field(default_factory=list)
    passed: bool = False
    revision: dict[str, Any] | None = None


def evaluation_enabled() -> bool:
    return os.getenv("ENABLE_EVALUATION", "").strip().lower() in {"1", "true", "yes", "on"}


def evaluator_model() -> str:
    return os.getenv("EVALUATOR_MODEL", DEFAULT_EVALUATOR_MODEL).strip() or DEFAULT_EVALUATOR_MODEL


def evaluation_store_path() -> Path:
    return configured_evaluation_store_path()


def _timestamp() -> str:
    return datetime.utcnow().isoformat() + "Z"


def _using_supabase_database() -> bool:
    return database_backend() == "supabase"


def _is_uuid(value: str | None) -> bool:
    if not value:
        return False
    try:
        UUID(str(value))
        return True
    except (TypeError, ValueError):
        return False


def _record_payload(record: EvaluationRecord) -> dict[str, Any]:
    return record.model_dump() if hasattr(record, "model_dump") else record.dict()


def _to_supabase_record(record: EvaluationRecord, supabase_id: str | None = None) -> EvaluationRecord:
    next_id = supabase_id or (record.evaluation_id if _is_uuid(record.evaluation_id) else str(uuid4()))
    return record.model_copy(update={"evaluation_id": next_id})


def _get_evaluator_llm() -> ChatOpenAI:
    return ChatOpenAI(model=evaluator_model(), temperature=0)


def _default_scores(score: int = 0) -> dict[str, int]:
    return {
        "instruction_following": score,
        "grounding": score,
        "structure": score,
        "citation_quality": score,
        "completeness": score,
        "conciseness": score,
        "overall": score,
    }


def _safe_sources(sources: list[dict] | None, limit: int = 8) -> list[dict]:
    safe: list[dict] = []
    for source in (sources or [])[:limit]:
        safe.append(
            {
                "type": source.get("type"),
                "label": source.get("label"),
                "filename": source.get("filename"),
                "page": source.get("page"),
                "title": source.get("title"),
                "url": source.get("url"),
                "snippet": str(source.get("snippet") or "")[:240],
            }
        )
    return safe


def _strip_json_fences(text: str) -> str:
    stripped = text.strip()
    match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", stripped, flags=re.DOTALL | re.IGNORECASE)
    return match.group(1).strip() if match else stripped


def _parse_evaluation_json(text: str) -> dict[str, Any]:
    cleaned = _strip_json_fences(text)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{[\s\S]*\}", cleaned)
        if match:
            return json.loads(match.group(0))
        raise


def _record_from_payload(
    payload: dict[str, Any],
    *,
    request_id: str,
    user_id: str | None = None,
    route_type: RouteType,
    intent: str | None,
    model: str,
) -> EvaluationRecord:
    scores = payload.get("scores") if isinstance(payload.get("scores"), dict) else {}
    flags = payload.get("flags") if isinstance(payload.get("flags"), list) else []
    recommendations = payload.get("recommendations") if isinstance(payload.get("recommendations"), list) else []
    overall = int(scores.get("overall", 0) or 0)
    normalized_flags = [str(flag) for flag in flags if flag]
    return EvaluationRecord(
        evaluation_id=str(payload.get("evaluation_id") or f"eval_{uuid4().hex}"),
        request_id=request_id,
        user_id=user_id,
        route_type=route_type,
        intent=intent,
        created_at=str(payload.get("created_at") or _timestamp()),
        model=model,
        scores=EvaluationScores(**{**_default_scores(0), **scores}),
        flags=normalized_flags,
        summary=str(payload.get("summary") or ""),
        recommendations=[str(item) for item in recommendations if item],
        passed=bool(payload.get("passed", overall >= 7 and not normalized_flags)),
    )


def safe_fallback_evaluation(
    *,
    request_id: str,
    user_id: str | None = None,
    route_type: RouteType,
    intent: str | None,
    reason: str,
    flags: list[str] | None = None,
    revision: dict[str, Any] | None = None,
) -> EvaluationRecord:
    return EvaluationRecord(
        evaluation_id=f"eval_{uuid4().hex}",
        request_id=request_id,
        user_id=user_id,
        route_type=route_type,
        intent=intent,
        created_at=_timestamp(),
        model=evaluator_model(),
        scores=EvaluationScores(**_default_scores(0)),
        flags=flags or ["evaluation_failed"],
        summary=f"Evaluation did not complete: {reason}",
        recommendations=["Inspect backend logs and rerun evaluation when evaluator configuration is available."],
        passed=False,
        revision=revision,
    )


def should_evaluate(route_type: str | None, intent: str | None, user_query: str, assistant_output: str) -> bool:
    if not evaluation_enabled():
        return False
    if route_type not in {"blog", "rag", "refinement"}:
        return False
    if intent in {"casual_chat", "clarification_or_planning", "identity_question"} and route_type != "refinement":
        return False
    if len((assistant_output or "").strip()) < 80:
        return False
    if len((user_query or "").strip()) < 2:
        return False
    return True


def _criteria_for(route_type: RouteType) -> str:
    if route_type == "blog":
        return """Evaluate blog quality:
- instruction following, including explicit length/style/format instructions
- structure and logical flow
- research grounding when sources are available
- citation quality, including clean inline citations and no duplicate source blocks
- completeness and conciseness
- output polish: no raw API errors, mojibake, broken markdown, or broken image blocks
- flag placeholder_references and weak_citations if output says references, citations, or sources are available upon request or omitted for brevity
- flag memory_override_risk if memory appears to override current request."""
    if route_type == "rag":
        return """Evaluate PDF RAG answer quality:
- answer should be grounded in retrieved PDF/source metadata
- source usage should be appropriate
- answer should avoid claims unsupported by provided source metadata/snippets
- if context is insufficient, answer should say so
- answer should be complete but focused."""
    return """Evaluate refinement output quality:
- preserves meaning unless user asked for a meaning change
- follows requested tone/format/length
- improves clarity
- avoids adding unsupported claims
- respects user constraints
- flag placeholder_references and weak_citations if output says references, citations, or sources are available upon request or omitted for brevity."""


def _evaluation_prompt(
    *,
    route_type: RouteType,
    user_query: str,
    assistant_output: str,
    intent: str | None,
    sources: list[dict] | None,
    memory_context_present: bool,
    retrieved_context_summary: dict[str, Any] | None,
    generation_metadata: dict[str, Any] | None,
) -> str:
    payload = {
        "route_type": route_type,
        "intent": intent,
        "user_query": user_query[:1200],
        "assistant_output": assistant_output[:6000],
        "source_metadata": _safe_sources(sources),
        "source_count": len(sources or []),
        "memory_context_present": memory_context_present,
        "retrieved_context_summary": retrieved_context_summary or {},
        "generation_metadata": generation_metadata or {},
        "criteria": _criteria_for(route_type),
        "allowed_flags": [
            "possible_hallucination",
            "weak_citations",
            "too_long",
            "too_short",
            "memory_override_risk",
            "poor_structure",
            "missing_sources",
            "placeholder_references",
            "evaluation_parse_failed",
            "evaluation_failed",
        ],
        "required_json_schema": {
            "scores": _default_scores(7),
            "flags": [],
            "summary": "one short sentence",
            "recommendations": ["short actionable recommendation"],
            "passed": True,
        },
    }
    return json.dumps(payload, ensure_ascii=False)


def _run_llm_evaluation(
    *,
    route_type: RouteType,
    request_id: str,
    user_id: str | None = None,
    user_query: str,
    assistant_output: str,
    intent: str | None,
    sources: list[dict] | None,
    memory_context_present: bool,
    retrieved_context_summary: dict[str, Any] | None,
    generation_metadata: dict[str, Any] | None,
) -> EvaluationRecord:
    model = evaluator_model()
    result = _get_evaluator_llm().invoke(
        [
            SystemMessage(content=EVALUATOR_SYSTEM),
            HumanMessage(
                content=_evaluation_prompt(
                    route_type=route_type,
                    user_query=user_query,
                    assistant_output=assistant_output,
                    intent=intent,
                    sources=sources,
                    memory_context_present=memory_context_present,
                    retrieved_context_summary=retrieved_context_summary,
                    generation_metadata=generation_metadata,
                )
            ),
        ]
    )
    payload = _parse_evaluation_json(str(result.content))
    return _record_from_payload(payload, request_id=request_id, user_id=user_id, route_type=route_type, intent=intent, model=model)


def evaluate_blog_output(**kwargs: Any) -> EvaluationRecord:
    return _run_llm_evaluation(route_type="blog", **kwargs)


def evaluate_rag_answer(**kwargs: Any) -> EvaluationRecord:
    return _run_llm_evaluation(route_type="rag", **kwargs)


def evaluate_refinement_output(**kwargs: Any) -> EvaluationRecord:
    return _run_llm_evaluation(route_type="refinement", **kwargs)


def _apply_deterministic_quality_flags(record: EvaluationRecord, assistant_output: str) -> EvaluationRecord:
    if not contains_placeholder_reference_language(assistant_output):
        return record

    flags = list(dict.fromkeys([*record.flags, "placeholder_references", "weak_citations"]))
    scores = record.scores.model_dump()
    scores["citation_quality"] = min(scores.get("citation_quality", 0), 3)
    scores["overall"] = min(scores.get("overall", 0), 5)
    recommendations = list(record.recommendations)
    recommendations.append("Remove placeholder reference language and keep only real references or no reference section.")
    return record.model_copy(
        update={
            "scores": EvaluationScores(**scores),
            "flags": flags,
            "recommendations": list(dict.fromkeys(recommendations)),
            "passed": False,
        }
    )


def load_evaluations() -> list[dict]:
    path = evaluation_store_path()
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.warning("Could not read evaluations file %s: %s", path, exc)
        backup = path.with_suffix(f".corrupt-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}.json")
        try:
            path.replace(backup)
            logger.warning("Moved corrupt evaluations file to %s", backup)
        except Exception:
            logger.warning("Could not move corrupt evaluations file.", exc_info=True)
        return []
    if isinstance(payload, dict) and isinstance(payload.get("evaluations"), list):
        return payload["evaluations"]
    if isinstance(payload, list):
        return payload
    logger.warning("Evaluations file has invalid shape; starting empty.")
    return []


def _save_evaluation_local(record: EvaluationRecord) -> EvaluationRecord:
    path = evaluation_store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    evaluations = load_evaluations()
    evaluations.append(record.model_dump())
    tmp_path = path.with_suffix(f"{path.suffix}.tmp")
    tmp_path.write_text(
        json.dumps({"version": 1, "evaluations": evaluations, "saved_at": _timestamp()}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    tmp_path.replace(path)
    return record


def _save_evaluation_supabase(
    record: EvaluationRecord,
    *,
    conversation_id: str | None = None,
    message_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> EvaluationRecord:
    if not supabase_is_configured():
        raise RuntimeError("Supabase evaluation persistence is not configured.")
    if not record.user_id:
        raise RuntimeError("Supabase evaluation persistence requires user_id.")

    client = get_admin_client()
    saved_record = _to_supabase_record(record)
    local_id = record.evaluation_id if record.evaluation_id != saved_record.evaluation_id else None
    row_metadata = {
        **(metadata or {}),
        "local_evaluation_id": local_id,
    }
    row_metadata = {key: value for key, value in row_metadata.items() if value is not None}

    response = (
        client.table("evaluations")
        .insert(
            {
                "id": saved_record.evaluation_id,
                "user_id": saved_record.user_id,
                "conversation_id": conversation_id if _is_uuid(conversation_id) else None,
                "message_id": message_id if _is_uuid(message_id) else None,
                "request_id": saved_record.request_id,
                "route_type": saved_record.route_type,
                "intent": saved_record.intent,
                "model": saved_record.model,
                "scores": saved_record.scores.model_dump(),
                "flags": saved_record.flags,
                "summary": saved_record.summary,
                "recommendations": saved_record.recommendations,
                "passed": saved_record.passed,
                "revision": saved_record.revision,
                "metadata": row_metadata,
            }
        )
        .execute()
    )
    data = getattr(response, "data", None)
    if not data:
        raise RuntimeError("Supabase evaluation insert returned no row.")
    return saved_record


def save_evaluation(
    record: EvaluationRecord,
    *,
    conversation_id: str | None = None,
    message_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> EvaluationRecord:
    with trace_block(
        "projectx.evaluate.save",
        metadata={
            "request_id": record.request_id,
            "user_id": record.user_id,
            "route_type": record.route_type,
            "overall_score": record.scores.overall,
            "passed": record.passed,
            "flags_count": len(record.flags),
            "flags": record.flags,
            "database_backend": database_backend(),
        },
    ) as run:
        if _using_supabase_database():
            saved_record = _save_evaluation_supabase(
                record,
                conversation_id=conversation_id,
                message_id=message_id,
                metadata=metadata,
            )
            add_trace_outputs(run, persistence_backend="supabase", evaluation_id=saved_record.evaluation_id)
            return saved_record

        saved_record = _save_evaluation_local(record)
        add_trace_outputs(run, persistence_backend="local", evaluation_count=len(load_evaluations()))
        return saved_record


def link_evaluation_to_message(
    *,
    user_id: str,
    evaluation_id: str | None,
    conversation_id: str | None,
    message_id: str | None,
    evaluation: dict[str, Any] | None = None,
) -> bool:
    if not _using_supabase_database() or not evaluation_id or not _is_uuid(evaluation_id):
        return False
    if not supabase_is_configured() or not _is_uuid(message_id):
        return False

    client = get_admin_client()
    try:
        client.table("evaluations").update(
            {
                "conversation_id": conversation_id if _is_uuid(conversation_id) else None,
                "message_id": message_id,
            }
        ).eq("user_id", user_id).eq("id", evaluation_id).execute()

        if evaluation:
            message_response = (
                client.table("messages")
                .select("metadata")
                .eq("user_id", user_id)
                .eq("id", message_id)
                .limit(1)
                .execute()
            )
            rows = getattr(message_response, "data", None) or []
            current_metadata = rows[0].get("metadata") if rows and isinstance(rows[0], dict) else {}
            if not isinstance(current_metadata, dict):
                current_metadata = {}
            next_metadata = {**current_metadata, "evaluation": evaluation}
        else:
            next_metadata = None

        updates: dict[str, Any] = {"evaluation_id": evaluation_id}
        if next_metadata is not None:
            updates["metadata"] = next_metadata
        client.table("messages").update(updates).eq("user_id", user_id).eq("id", message_id).execute()
        return True
    except Exception as exc:
        logger.warning("Could not link evaluation to message evaluation_id=%s message_id=%s error=%s", evaluation_id, message_id, type(exc).__name__)
        return False


def update_evaluation_revision(evaluation_id: str, revision_metadata: dict[str, Any]) -> bool:
    if not evaluation_id:
        return False
    with trace_block(
        "projectx.evaluate.update_revision",
        metadata={"evaluation_id": evaluation_id, "auto_revised": revision_metadata.get("auto_revised")},
    ) as run:
        if _using_supabase_database() and _is_uuid(evaluation_id):
            try:
                get_admin_client().table("evaluations").update({"revision": revision_metadata}).eq("id", evaluation_id).execute()
                add_trace_outputs(run, updated=True, persistence_backend="supabase")
                return True
            except Exception as exc:
                logger.warning("Could not update Supabase evaluation revision evaluation_id=%s error=%s", evaluation_id, type(exc).__name__)
                add_trace_outputs(run, updated=False, persistence_backend="supabase", error=type(exc).__name__)
                return False

        path = evaluation_store_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        evaluations = load_evaluations()
        updated = False
        for item in evaluations:
            if isinstance(item, dict) and item.get("evaluation_id") == evaluation_id:
                item["revision"] = revision_metadata
                updated = True
                break
        if not updated:
            add_trace_outputs(run, updated=False)
            return False
        tmp_path = path.with_suffix(f"{path.suffix}.tmp")
        tmp_path.write_text(
            json.dumps({"version": 1, "evaluations": evaluations, "saved_at": _timestamp()}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp_path.replace(path)
        add_trace_outputs(run, updated=True)
        return True


def evaluate_output(
    *,
    request_id: str,
    user_id: str | None = None,
    user_query: str,
    assistant_output: str,
    route_type: str,
    intent: str | None = None,
    sources: list[dict] | None = None,
    memory_context_present: bool = False,
    retrieved_context_summary: dict[str, Any] | None = None,
    generation_metadata: dict[str, Any] | None = None,
    revision_metadata: dict[str, Any] | None = None,
    conversation_id: str | None = None,
    message_id: str | None = None,
    persistence_metadata: dict[str, Any] | None = None,
) -> EvaluationRecord | None:
    if not should_evaluate(route_type, intent, user_query, assistant_output):
        return None

    typed_route: RouteType = route_type  # type: ignore[assignment]
    with trace_block(
        "projectx.evaluate.output",
        inputs={"query_length": len(user_query or "")},
        metadata={
            "request_id": request_id,
            "user_id": user_id,
            "route_type": typed_route,
            "intent": intent,
            "evaluation_enabled": evaluation_enabled(),
            "assistant_output_length": len(assistant_output or ""),
            "source_count": len(sources or []),
        },
    ) as run:
        try:
            if typed_route == "blog":
                trace_name = "projectx.evaluate.blog_quality"
                evaluator = evaluate_blog_output
            elif typed_route == "rag":
                trace_name = "projectx.evaluate.rag_grounding"
                evaluator = evaluate_rag_answer
            else:
                trace_name = "projectx.evaluate.refinement_quality"
                evaluator = evaluate_refinement_output

            with trace_block(trace_name, metadata={"request_id": request_id, "route_type": typed_route}) as child_run:
                record = evaluator(
                    request_id=request_id,
                    user_id=user_id,
                    user_query=user_query,
                    assistant_output=assistant_output,
                    intent=intent,
                    sources=sources,
                    memory_context_present=memory_context_present,
                    retrieved_context_summary=retrieved_context_summary,
                    generation_metadata=generation_metadata,
                )
                add_trace_outputs(
                    child_run,
                    overall_score=record.scores.overall,
                    passed=record.passed,
                    flags_count=len(record.flags),
                    flags=record.flags,
                )
        except Exception as exc:
            logger.warning("Evaluation failed request_id=%s route_type=%s error=%s", request_id, route_type, exc)
            flag = "evaluation_parse_failed" if isinstance(exc, (json.JSONDecodeError, ValueError)) else "evaluation_failed"
            record = safe_fallback_evaluation(
                request_id=request_id,
                user_id=user_id,
                route_type=typed_route,
                intent=intent,
                reason=type(exc).__name__,
                flags=[flag],
                revision=revision_metadata,
            )

        record = _apply_deterministic_quality_flags(record, assistant_output)
        if revision_metadata:
            record = record.model_copy(update={"revision": revision_metadata})

        try:
            record = save_evaluation(
                record,
                conversation_id=conversation_id,
                message_id=message_id,
                metadata=persistence_metadata,
            )
        except Exception as exc:
            logger.warning("Could not save evaluation request_id=%s: %s", request_id, exc)

        add_trace_outputs(
            run,
            overall_score=record.scores.overall,
            passed=record.passed,
            flags_count=len(record.flags),
            flags=record.flags,
            instruction_following=record.scores.instruction_following,
            grounding=record.scores.grounding,
            structure=record.scores.structure,
            citation_quality=record.scores.citation_quality,
            completeness=record.scores.completeness,
            conciseness=record.scores.conciseness,
        )
        return record
