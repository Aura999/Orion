from __future__ import annotations

import operator
import os
import re
import logging
from datetime import date, timedelta
from pathlib import Path
from typing import Annotated, List, Literal, NotRequired, Optional, TypedDict

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send
from pydantic import BaseModel, Field
from app.config.settings import images_dir
from app.services.image_persistence_service import (
    is_enabled as supabase_image_storage_enabled,
    upload_generated_image,
)
from app.utils.text_cleanup import clean_generated_text, polish_markdown
from app.utils.observability import add_trace_outputs, trace_block

load_dotenv()
logger = logging.getLogger(__name__)

# ============================================================
# Blog Writer (Router -> (Research?) -> Orchestrator -> Workers -> ReducerWithImages)
# Patches image capability using your 3-node reducer flow:
#   merge_content -> decide_images -> generate_and_place_images
# ============================================================

BASE_DIR = Path(__file__).resolve().parents[2]
MEMORY_PRIORITY_RULE = (
    "User personalization memory is a default preference. It must never override explicit instructions "
    "in the current user request. If the current request conflicts with memory, follow the current request."
)


# -----------------------------
# 1) Schemas
# -----------------------------
class Task(BaseModel):
    id: int
    title: str
    goal: str = Field(..., description="One sentence describing what the reader should do/understand.")
    bullets: List[str] = Field(..., min_length=3, max_length=6)
    target_words: int = Field(..., description="Target words (120-550).")

    tags: List[str] = Field(default_factory=list)
    requires_research: bool = False
    requires_citations: bool = False
    requires_code: bool = False


class Plan(BaseModel):
    blog_title: str
    audience: str
    tone: str
    blog_kind: Literal["explainer", "tutorial", "news_roundup", "comparison", "system_design"] = "explainer"
    constraints: List[str] = Field(default_factory=list)
    tasks: List[Task]


class EvidenceItem(BaseModel):
    title: str
    url: str
    published_at: Optional[str] = None  # ISO "YYYY-MM-DD" preferred
    snippet: Optional[str] = None
    source: Optional[str] = None


class RouterDecision(BaseModel):
    needs_research: bool
    mode: Literal["closed_book", "hybrid", "open_book"]
    reason: str
    queries: List[str] = Field(default_factory=list)
    max_results_per_query: int = Field(5)


class EvidencePack(BaseModel):
    evidence: List[EvidenceItem] = Field(default_factory=list)


# ---- Image planning schema (ported from your image flow) ----
class ImageSpec(BaseModel):
    placeholder: str = Field(..., description="e.g. [[IMAGE_1]]")
    filename: str = Field(..., description="Save under images/, e.g. qkv_flow.png")
    alt: str
    caption: str
    prompt: str = Field(..., description="Prompt to send to the image model.")
    size: Literal["1024x1024", "1024x1536", "1536x1024"] = "1024x1024"
    quality: Literal["low", "medium", "high"] = "medium"


class GlobalImagePlan(BaseModel):
    md_with_placeholders: str
    images: List[ImageSpec] = Field(default_factory=list)


class State(TypedDict):
    topic: str
    memory_context: str
    request_constraints: str
    user_id: NotRequired[str]
    conversation_id: NotRequired[str]

    # routing / research
    mode: str
    needs_research: bool
    queries: List[str]
    evidence: List[EvidenceItem]
    plan: Optional[Plan]

    # recency
    as_of: str
    recency_days: int

    # workers
    sections: Annotated[List[tuple[int, str]], operator.add]  # (task_id, section_md)

    # reducer/image
    merged_md: str
    md_with_placeholders: str
    image_specs: List[dict]

    final: str
    sources: List[dict]


# -----------------------------
# 2) LLM
# -----------------------------
_llm: ChatOpenAI | None = None


def get_llm() -> ChatOpenAI:
    global _llm
    if _llm is None:
        _llm = ChatOpenAI(model="gpt-4.1-mini")
    return _llm


# -----------------------------
# 3) Router
# -----------------------------
ROUTER_SYSTEM = """You are a routing module for a technical blog planner.

Decide whether web research is needed BEFORE planning.

Modes:
- closed_book (needs_research=false): evergreen concepts.
- hybrid (needs_research=true): evergreen + needs up-to-date examples/tools/models.
- open_book (needs_research=true): volatile weekly/news/"latest"/pricing/policy.

If needs_research=true:
- Output 3-10 high-signal, scoped queries.
- For open_book weekly roundup, include queries reflecting last 7 days.

Current user instructions override personalization memory.
"""


def router_node(state: State) -> dict:
    with trace_block("projectx.blog.router", inputs={"topic_length": len(state["topic"])}, metadata={"as_of": state["as_of"]}) as run:
        decider = get_llm().with_structured_output(RouterDecision)
        decision = decider.invoke(
            [
                SystemMessage(content=ROUTER_SYSTEM),
                HumanMessage(
                    content=(
                        f"Topic: {state['topic']}\n"
                        f"As-of date: {state['as_of']}\n"
                        f"Current request constraints:\n{_request_constraints_text(state['topic'])}"
                    )
                ),
            ]
        )

        if decision.mode == "open_book":
            recency_days = 7
        elif decision.mode == "hybrid":
            recency_days = 45
        else:
            recency_days = 3650

        add_trace_outputs(run, needs_research=decision.needs_research, mode=decision.mode, query_count=len(decision.queries))
        return {
            "needs_research": decision.needs_research,
            "mode": decision.mode,
            "queries": decision.queries,
            "recency_days": recency_days,
        }


def route_next(state: State) -> str:
    return "research" if state["needs_research"] else "orchestrator"


# -----------------------------
# 4) Research (Tavily)
# -----------------------------

def _tavily_search(query: str, max_results: int = 5) -> List[dict]:
    if not os.getenv("TAVILY_API_KEY"):
        return []
    try:
        from langchain_community.tools.tavily_search import TavilySearchResults  # type: ignore

        tool = TavilySearchResults(max_results=max_results)
        results = tool.invoke({"query": query})
        out: List[dict] = []
        for r in results or []:
            out.append(
                {
                    "title": r.get("title") or "",
                    "url": r.get("url") or "",
                    "snippet": r.get("content") or r.get("snippet") or "",
                    "published_at": r.get("published_date") or r.get("published_at"),
                    "source": r.get("source"),
                }
            )
        return out
    except Exception as exc:
        logger.warning("Tavily search failed query_length=%s error=%s", len(query), exc)
        return []


def _iso_to_date(s: Optional[str]) -> Optional[date]:
    if not s:
        return None
    try:
        return date.fromisoformat(s[:10])
    except Exception:
        return None


RESEARCH_SYSTEM = """You are a research synthesizer.

Given raw web search results, produce EvidenceItem objects.

Rules:
- Only include items with a non-empty url.
- Prefer relevant + authoritative sources.
- Normalize published_at to ISO YYYY-MM-DD if reliably inferable; else null (do NOT guess).
- Keep snippets short.
- Deduplicate by URL.
"""


def research_node(state: State) -> dict:
    with trace_block("projectx.blog.research", metadata={"query_count": len((state.get("queries") or [])[:10]), "mode": state.get("mode")}) as run:
        queries = (state.get("queries") or [])[:10]
        raw: List[dict] = []
        for q in queries:
            raw.extend(_tavily_search(q, max_results=6))

        if not raw:
            add_trace_outputs(run, raw_result_count=0, source_count=0)
            return {"evidence": []}

        extractor = get_llm().with_structured_output(EvidencePack)
        pack = extractor.invoke(
            [
                SystemMessage(content=RESEARCH_SYSTEM),
                HumanMessage(
                    content=(
                        f"As-of date: {state['as_of']}\n"
                        f"Recency days: {state['recency_days']}\n\n"
                        f"Raw results:\n{raw}"
                    )
                ),
            ]
        )

        dedup = {}
        for e in pack.evidence:
            if e.url:
                dedup[e.url] = e
        evidence = list(dedup.values())

        if state.get("mode") == "open_book":
            as_of = date.fromisoformat(state["as_of"])
            cutoff = as_of - timedelta(days=int(state["recency_days"]))
            evidence = [e for e in evidence if (d := _iso_to_date(e.published_at)) and d >= cutoff]

        add_trace_outputs(run, raw_result_count=len(raw), source_count=len(evidence))
        return {"evidence": evidence}


# -----------------------------
# 5) Orchestrator (Plan)
# -----------------------------
ORCH_SYSTEM = """You are a senior technical writer and developer advocate.
Produce a highly actionable outline for a technical blog post.

Requirements:
- Default to 5-9 tasks, each with goal + 3-6 bullets + target_words.
- If the current request asks for short, brief, or concise output, create only 2-3 tasks and keep the total output short.
- Tags are flexible; do not force a fixed taxonomy.
- Current user instructions override personalization memory.
- User personalization memory is only a default preference when the current request does not specify length, tone, format, or structure.

Grounding:
- closed_book: evergreen, no evidence dependence.
- hybrid: use evidence for up-to-date examples; mark those tasks requires_research=True and requires_citations=True.
- open_book: weekly/news roundup:
  - Set blog_kind="news_roundup"
  - No tutorial content unless requested
  - If evidence is weak, plan should explicitly reflect that (do not invent events).

Output must match Plan schema.
"""


def _request_constraints_text(topic: str) -> str:
    normalized = " ".join(topic.lower().split())
    constraints: list[str] = []
    if re.search(r"\b(short|brief|concise|quick|compact)\b", normalized):
        constraints.append("Length: short/concise. Keep the final blog compact, around 450-700 words, with 2-3 sections.")
    if re.search(r"\b(detailed|comprehensive|in-depth|long-form|longform|deep dive)\b", normalized):
        constraints.append("Length: detailed. A longer, more comprehensive structure is acceptable.")
    if re.search(r"\bbullet points?\b|\bbullets\b", normalized):
        constraints.append("Format: include bullet points where useful.")
    if re.search(r"\btable\b|\btables\b", normalized):
        constraints.append("Format: include a markdown table where useful.")
    if re.search(r"\bconsulting-style\b|\bconsulting style\b|\bconsultant\b", normalized):
        constraints.append("Tone: consulting-style, structured, executive, and practical.")
    return "\n".join(f"- {constraint}" for constraint in constraints) or "- No explicit length/format constraints detected."


def _request_is_short(topic: str) -> bool:
    return bool(re.search(r"\b(short|brief|concise|quick|compact)\b", topic.lower()))


def orchestrator_node(state: State) -> dict:
    with trace_block("projectx.blog.orchestrator", metadata={"mode": state.get("mode"), "evidence_count": len(state.get("evidence", []))}) as run:
        planner = get_llm().with_structured_output(Plan)
        mode = state.get("mode", "closed_book")
        evidence = state.get("evidence", [])
        memory_context = state.get("memory_context", "")
        request_constraints = state.get("request_constraints") or _request_constraints_text(state["topic"])

        forced_kind = "news_roundup" if mode == "open_book" else None

        plan = planner.invoke(
            [
                SystemMessage(content=ORCH_SYSTEM),
                HumanMessage(
                    content=(
                        f"Topic: {state['topic']}\n"
                        f"Current request constraints, highest priority:\n{request_constraints}\n\n"
                        f"Mode: {mode}\n"
                        f"As-of: {state['as_of']} (recency_days={state['recency_days']})\n"
                        f"{'Force blog_kind=news_roundup' if forced_kind else ''}\n\n"
                        f"{'Personalization context (style/format only, not factual evidence):' if memory_context else ''}\n"
                        f"{MEMORY_PRIORITY_RULE if memory_context else ''}\n"
                        f"{memory_context}\n\n"
                        f"Evidence:\n{[e.model_dump() for e in evidence][:16]}"
                    )
                ),
            ]
        )
        if forced_kind:
            plan.blog_kind = "news_roundup"
        if _request_is_short(state["topic"]):
            plan.tasks = plan.tasks[:3]
            for task in plan.tasks:
                task.target_words = min(task.target_words, 180)
            if "Explicit current request asks for short/concise output; keep the final blog compact." not in plan.constraints:
                plan.constraints.append("Explicit current request asks for short/concise output; keep the final blog compact.")

        add_trace_outputs(run, task_count=len(plan.tasks), blog_kind=plan.blog_kind, audience=plan.audience, short_request=_request_is_short(state["topic"]))
        return {"plan": plan}


# -----------------------------
# 6) Fanout
# -----------------------------

def fanout(state: State):
    assert state["plan"] is not None
    return [
        Send(
            "worker",
            {
                "task": task.model_dump(),
                "topic": state["topic"],
                "mode": state["mode"],
                "as_of": state["as_of"],
                "recency_days": state["recency_days"],
                "plan": state["plan"].model_dump(),
                "evidence": [e.model_dump() for e in state.get("evidence", [])],
                "memory_context": state.get("memory_context", ""),
                "request_constraints": state.get("request_constraints") or _request_constraints_text(state["topic"]),
            },
        )
        for task in state["plan"].tasks
    ]


# -----------------------------
# 7) Worker
# -----------------------------
WORKER_SYSTEM = """You are a senior technical writer and developer advocate.
Write ONE section of a technical blog post in Markdown.

Constraints:
- Cover ALL bullets in order.
- Target words +-15%.
- Output only section markdown starting with "## <Section Title>".
- Current request constraints are higher priority than personalization memory.
- User personalization memory is a default preference only. If memory conflicts with the current request, follow the current request.

Scope guard:
- If blog_kind=="news_roundup", do NOT drift into tutorials (scraping/RSS/how to fetch).
  Focus on events + implications.

Grounding:
- If mode=="open_book": do not introduce any specific event/company/model/funding/policy claim unless supported by provided Evidence URLs.
  For each supported claim, cite the matching evidence label as [Source N].
  If unsupported, write "Not found in provided sources."
- If requires_citations==true (hybrid tasks): cite evidence labels as [Source N] for external claims.
- Never write generic "(Source)", "Source", or "Source." placeholders.
- If no evidence is provided, do not create source placeholders or fake references.

Code:
- If requires_code==true, include at least one minimal snippet.
"""


def worker_node(payload: dict) -> dict:
    task = Task(**payload["task"])
    with trace_block("projectx.blog.worker", metadata={"task_id": task.id, "section_title": task.title}) as run:
        plan = Plan(**payload["plan"])
        evidence = [EvidenceItem(**e) for e in payload.get("evidence", [])]
        memory_context = payload.get("memory_context", "")
        request_constraints = payload.get("request_constraints") or _request_constraints_text(payload["topic"])

        bullets_text = "\n- " + "\n- ".join(task.bullets)
        evidence_text = "\n".join(
            f"[Source {index}] {e.title or 'Untitled source'} | {e.url} | {e.published_at or 'date:unknown'}"
            for index, e in enumerate(evidence[:20], start=1)
        )

        section_md = get_llm().invoke(
            [
                SystemMessage(content=WORKER_SYSTEM),
                HumanMessage(
                    content=(
                        f"Blog title: {plan.blog_title}\n"
                        f"Audience: {plan.audience}\n"
                        f"Tone: {plan.tone}\n"
                        f"Blog kind: {plan.blog_kind}\n"
                        f"Constraints: {plan.constraints}\n"
                        f"Current request constraints, highest priority:\n{request_constraints}\n"
                        f"Topic: {payload['topic']}\n"
                        f"Mode: {payload.get('mode')}\n"
                        f"As-of: {payload.get('as_of')} (recency_days={payload.get('recency_days')})\n\n"
                        f"{'Personalization context (style/format only, not factual evidence):' if memory_context else ''}\n"
                        f"{MEMORY_PRIORITY_RULE if memory_context else ''}\n"
                        f"{memory_context}\n\n"
                        f"Section title: {task.title}\n"
                        f"Goal: {task.goal}\n"
                        f"Target words: {task.target_words}\n"
                        f"Tags: {task.tags}\n"
                        f"requires_research: {task.requires_research}\n"
                        f"requires_citations: {task.requires_citations}\n"
                        f"requires_code: {task.requires_code}\n"
                        f"Bullets:{bullets_text}\n\n"
                        f"Evidence (ONLY cite these URLs):\n{evidence_text}\n"
                    )
                ),
            ]
        ).content.strip()

        cleaned = clean_generated_text(section_md)
        add_trace_outputs(run, output_length=len(cleaned), target_words=task.target_words, requires_research=task.requires_research)
        return {"sections": [(task.id, cleaned)]}


def _evidence_value(item: EvidenceItem | dict, key: str) -> str:
    if isinstance(item, dict):
        return str(item.get(key) or "")
    return str(getattr(item, key, "") or "")


def _reference_items(evidence: list[EvidenceItem | dict]) -> list[tuple[str, str]]:
    items: list[tuple[str, str]] = []
    seen: set[str] = set()
    for item in evidence:
        url = _evidence_value(item, "url").strip()
        if not url or url in seen:
            continue
        seen.add(url)
        title = clean_generated_text(_evidence_value(item, "title") or _evidence_value(item, "source") or "Source").strip() or "Source"
        items.append((title, url))
    return items


def _append_references(md: str, evidence: list[EvidenceItem | dict]) -> str:
    refs = _reference_items(evidence)
    if not refs or re.search(r"(?im)^##\s+references\s*$", md):
        return md
    lines = ["", "## References"]
    lines.extend(f"{index}. {title} - {url}" for index, (title, url) in enumerate(refs, start=1))
    return f"{md.rstrip()}\n\n" + "\n".join(lines)


def _web_reference_sources(evidence: list[EvidenceItem | dict]) -> list[dict]:
    return [
        {
            "type": "web_reference",
            "label": f"Source {index}",
            "title": title,
            "url": url,
            "source_index": index,
        }
        for index, (title, url) in enumerate(_reference_items(evidence), start=1)
    ]


def _final_polish(md: str, evidence: list[EvidenceItem | dict] | None = None) -> str:
    with trace_block("projectx.blog.cleanup_output", metadata={"evidence_count": len(evidence or [])}) as run:
        polished = polish_markdown(md, remove_generic_sources=True)
        if evidence:
            polished = _append_references(polished, evidence)
            polished = polish_markdown(polished, remove_generic_sources=False)
        add_trace_outputs(run, input_length=len(md or ""), output_length=len(polished))
        return polished


# ============================================================
# 8) ReducerWithImages (subgraph)
#    merge_content -> decide_images -> generate_and_place_images
# ============================================================

def merge_content(state: State) -> dict:
    with trace_block("projectx.blog.reducer", metadata={"section_count": len(state.get("sections", []))}) as run:
        plan = state["plan"]
        if plan is None:
            add_trace_outputs(run, error="missing_plan")
            raise ValueError("merge_content called without plan.")
        ordered_sections = [md for _, md in sorted(state["sections"], key=lambda x: x[0])]
        body = "\n\n".join(ordered_sections).strip()
        merged_md = f"# {plan.blog_title}\n\n{body}\n"
        add_trace_outputs(run, section_count=len(ordered_sections), merged_length=len(merged_md))
        return {"merged_md": merged_md}


DECIDE_IMAGES_SYSTEM = """You are an expert technical editor.
Decide if images/diagrams are needed for THIS blog.

Rules:
- Max 3 images total.
- Each image must materially improve understanding (diagram/flow/table-like visual).
- Insert placeholders exactly: [[IMAGE_1]], [[IMAGE_2]], [[IMAGE_3]].
- If no images needed: md_with_placeholders must equal input and images=[].
- Avoid decorative images; prefer technical diagrams with short labels.
- Current user instructions override personalization memory.
Return strictly GlobalImagePlan.
"""


def decide_images(state: State) -> dict:
    with trace_block("projectx.blog.decide_images", metadata={"merged_length": len(state.get("merged_md", ""))}) as run:
        planner = get_llm().with_structured_output(GlobalImagePlan)
        merged_md = state["merged_md"]
        plan = state["plan"]
        assert plan is not None
        memory_context = state.get("memory_context", "")
        request_constraints = state.get("request_constraints") or _request_constraints_text(state["topic"])

        image_plan = planner.invoke(
            [
                SystemMessage(content=DECIDE_IMAGES_SYSTEM),
                HumanMessage(
                    content=(
                        f"Blog kind: {plan.blog_kind}\n"
                        f"Topic: {state['topic']}\n\n"
                        f"Current request constraints, highest priority:\n{request_constraints}\n\n"
                        f"{'Image/style preferences (if relevant):' if memory_context else ''}\n"
                        f"{MEMORY_PRIORITY_RULE if memory_context else ''}\n"
                        f"{memory_context}\n\n"
                        "Insert placeholders + propose image prompts.\n\n"
                        f"{merged_md}"
                    )
                ),
            ]
        )

        add_trace_outputs(
            run,
            image_count_requested=len(image_plan.images),
            placeholders_count=len(re.findall(r"\[\[IMAGE_\d+\]\]", image_plan.md_with_placeholders)),
        )
        return {
            "md_with_placeholders": image_plan.md_with_placeholders,
            "image_specs": [img.model_dump() for img in image_plan.images],
        }


def _gemini_generate_image_bytes(prompt: str) -> bytes:
    """
    Returns raw image bytes generated by Gemini.
    Requires: pip install google-genai
    Env var: GOOGLE_API_KEY
    """
    from google import genai
    from google.genai import types

    api_key = os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        raise RuntimeError("GOOGLE_API_KEY is not set.")

    client = genai.Client(api_key=api_key)

    resp = client.models.generate_content(
        model="gemini-2.5-flash-image",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_modalities=["IMAGE"],
            safety_settings=[
                types.SafetySetting(
                    category="HARM_CATEGORY_DANGEROUS_CONTENT",
                    threshold="BLOCK_ONLY_HIGH",
                )
            ],
        ),
    )

    # Depending on SDK version, parts may hang off resp.candidates[0].content.parts
    parts = getattr(resp, "parts", None)
    if not parts and getattr(resp, "candidates", None):
        try:
            parts = resp.candidates[0].content.parts
        except Exception:
            parts = None

    if not parts:
        raise RuntimeError("No image content returned (safety/quota/SDK change).")

    for part in parts:
        inline = getattr(part, "inline_data", None)
        if inline and getattr(inline, "data", None):
            return inline.data

    raise RuntimeError("No inline image bytes found in response.")


def _safe_slug(title: str) -> str:
    s = title.strip().lower()
    s = re.sub(r"[^a-z0-9 _-]+", "", s)
    s = re.sub(r"\s+", "_", s).strip("_")
    return s or "blog"


def generate_and_place_images(state: State) -> dict:
    with trace_block("projectx.blog.generate_images", metadata={"image_count_requested": len(state.get("image_specs", []) or [])}) as run:
        plan = state["plan"]
        assert plan is not None

        md = state.get("md_with_placeholders") or state["merged_md"]
        image_specs = state.get("image_specs", []) or []

        output_dir = BASE_DIR
        configured_images_dir = images_dir()

        # If no images requested, just write merged markdown
        if not image_specs:
            filename = f"{_safe_slug(plan.blog_title)}.md"
            md = _final_polish(md, state.get("evidence", []))
            (output_dir / filename).write_text(md, encoding="utf-8")
            sources = _web_reference_sources(state.get("evidence", []))
            add_trace_outputs(run, image_count_generated=0, image_failures=0, output_length=len(md), source_count=len(sources))
            return {"final": md, "sources": sources}

        configured_images_dir.mkdir(parents=True, exist_ok=True)
        generated_count = 0
        failure_count = 0

        for spec in image_specs:
            placeholder = spec["placeholder"]
            filename = spec["filename"]
            out_path = configured_images_dir / filename

            # generate only if needed
            if not out_path.exists():
                try:
                    img_bytes = _gemini_generate_image_bytes(spec["prompt"])
                    out_path.write_bytes(img_bytes)
                    generated_count += 1
                except Exception as e:
                    failure_count += 1
                    logger.warning(
                        "Image generation failed placeholder=%s filename=%s error=%s",
                        placeholder,
                        filename,
                        e,
                    )
                    md = md.replace(placeholder, "")
                    continue

            image_url = f"images/{filename}"
            if supabase_image_storage_enabled() and state.get("user_id"):
                try:
                    persisted_image = upload_generated_image(
                        user_id=state["user_id"],
                        local_path=out_path,
                        filename=filename,
                        prompt=spec.get("prompt"),
                        alt_text=spec.get("alt"),
                        conversation_id=state.get("conversation_id"),
                        metadata={
                            "caption": spec.get("caption"),
                            "placeholder": placeholder,
                            "source_route": "blog_generation",
                        },
                    )
                    image_url = persisted_image.get("image_url") or image_url
                except Exception as exc:
                    logger.warning(
                        "Supabase image persistence failed placeholder=%s filename=%s error=%s",
                        placeholder,
                        filename,
                        type(exc).__name__,
                    )

            img_md = f"![{spec['alt']}]({image_url})\n*{spec['caption']}*"
            md = md.replace(placeholder, img_md)

        filename = f"{_safe_slug(plan.blog_title)}.md"
        md = _final_polish(md, state.get("evidence", []))
        (output_dir / filename).write_text(md, encoding="utf-8")
        sources = _web_reference_sources(state.get("evidence", []))
        add_trace_outputs(
            run,
            image_count_generated=generated_count,
            image_failures=failure_count,
            output_length=len(md),
            source_count=len(sources),
        )
        return {"final": md, "sources": sources}


# build reducer subgraph
reducer_graph = StateGraph(State)
reducer_graph.add_node("merge_content", merge_content)
reducer_graph.add_node("decide_images", decide_images)
reducer_graph.add_node("generate_and_place_images", generate_and_place_images)
reducer_graph.add_edge(START, "merge_content")
reducer_graph.add_edge("merge_content", "decide_images")
reducer_graph.add_edge("decide_images", "generate_and_place_images")
reducer_graph.add_edge("generate_and_place_images", END)
reducer_subgraph = reducer_graph.compile()


# -----------------------------
# 9) Build main graph
# -----------------------------

g = StateGraph(State)
g.add_node("router", router_node)
g.add_node("research", research_node)
g.add_node("orchestrator", orchestrator_node)
g.add_node("worker", worker_node)
g.add_node("reducer", reducer_subgraph)

g.add_edge(START, "router")
g.add_conditional_edges("router", route_next, {"research": "research", "orchestrator": "orchestrator"})
g.add_edge("research", "orchestrator")

g.add_conditional_edges("orchestrator", fanout, ["worker"])
g.add_edge("worker", "reducer")
g.add_edge("reducer", END)

app = g.compile()

__all__ = ["app", "State"]
