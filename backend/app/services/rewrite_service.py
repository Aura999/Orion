from __future__ import annotations

import json
import logging
import re
from typing import Any
from uuid import UUID, uuid4

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from app.config.settings import database_backend, openai_model
from app.schemas.rewrites import RewriteGenerateRequest
from app.services.supabase_service import get_admin_client, is_configured

logger = logging.getLogger(__name__)


class RewriteError(RuntimeError):
    pass


def _uuid_or_none(value: Any) -> str | None:
    if not value:
        return None
    try:
        return str(UUID(str(value)))
    except (TypeError, ValueError):
        return None


def _row(response: Any) -> dict[str, Any]:
    data = getattr(response, "data", None)
    if isinstance(data, list):
        return data[0] if data else {}
    return data if isinstance(data, dict) else {}


def _supabase_enabled() -> bool:
    return database_backend() == "supabase" and is_configured()


def _client():
    if not _supabase_enabled():
        return None
    return get_admin_client()


def _verify_message_ownership(user_id: str, message_id: str | None) -> dict[str, Any] | None:
    safe_message_id = _uuid_or_none(message_id)
    if not safe_message_id or not _supabase_enabled():
        return None

    response = (
        get_admin_client()
        .table("messages")
        .select("id, conversation_id, content, role")
        .eq("user_id", user_id)
        .eq("id", safe_message_id)
        .limit(1)
        .execute()
    )
    row = _row(response)
    if not row:
        raise RewriteError("Source message was not found for this user.")
    return row


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if not match:
            raise RewriteError("Could not parse rewrite output.") from None
        try:
            parsed = json.loads(match.group(0))
        except json.JSONDecodeError as exc:
            raise RewriteError("Could not parse rewrite output.") from exc
    if not isinstance(parsed, dict):
        raise RewriteError("Rewrite output was not a JSON object.")
    return parsed


def _clean_tag(value: Any) -> str:
    return re.sub(r"[^a-z0-9_-]", "", str(value or "").strip().lower())


def _first_heading_or_line(source_content: str) -> str:
    heading = re.search(r"^#\s+(.+)$", source_content or "", flags=re.MULTILINE)
    if heading:
        return heading.group(1).strip()[:120]
    for line in (source_content or "").splitlines():
        cleaned = re.sub(r"[#*_`\[\]()>]", "", line).strip()
        if cleaned:
            return cleaned[:120]
    return "ProjectX Rewrite"


def _limit_text(value: Any, limit: int) -> str:
    text = str(value or "").strip()
    return text[:limit].rstrip()


def _normalize_outputs(raw: dict[str, Any], targets: list[str], source_content: str) -> dict[str, Any]:
    base_title = _first_heading_or_line(source_content)
    outputs: dict[str, Any] = {}

    if "devto" in targets:
        item = raw.get("devto") if isinstance(raw.get("devto"), dict) else {}
        outputs["devto"] = {
            "title": _limit_text(item.get("title") or base_title, 160),
            "description": _limit_text(item.get("description"), 220),
            "tags": [_clean_tag(tag) for tag in (item.get("tags") or []) if _clean_tag(tag)][:4],
            "content_markdown": str(item.get("content_markdown") or source_content).strip(),
            "canonical_url": item.get("canonical_url") or None,
        }

    if "linkedin" in targets:
        item = raw.get("linkedin") if isinstance(raw.get("linkedin"), dict) else {}
        hashtags = item.get("hashtags") or []
        outputs["linkedin"] = {
            "hook": _limit_text(item.get("hook"), 220),
            "post": str(item.get("post") or "").strip(),
            "cta": _limit_text(item.get("cta"), 220),
            "hashtags": [str(tag).strip() for tag in hashtags if str(tag).strip()][:5],
        }

    if "twitter_thread" in targets:
        item = raw.get("twitter_thread") if isinstance(raw.get("twitter_thread"), dict) else {}
        tweets = item.get("tweets") or []
        outputs["twitter_thread"] = {
            "tweets": [_limit_text(tweet, 280) for tweet in tweets if str(tweet or "").strip()][:10],
        }

    if "newsletter" in targets:
        item = raw.get("newsletter") if isinstance(raw.get("newsletter"), dict) else {}
        outputs["newsletter"] = {
            "subject": _limit_text(item.get("subject"), 120),
            "preview_text": _limit_text(item.get("preview_text"), 180),
            "body": str(item.get("body") or "").strip(),
            "cta": _limit_text(item.get("cta"), 220),
        }

    if "seo" in targets:
        item = raw.get("seo") if isinstance(raw.get("seo"), dict) else {}
        keywords = item.get("keywords") or []
        slug = str(item.get("slug") or base_title).strip().lower()
        slug = re.sub(r"[^a-z0-9]+", "-", slug).strip("-")[:90]
        outputs["seo"] = {
            "seo_title": _limit_text(item.get("seo_title") or base_title, 60),
            "meta_description": _limit_text(item.get("meta_description"), 155),
            "slug": slug,
            "keywords": [str(keyword).strip().lower() for keyword in keywords if str(keyword).strip()][:12],
        }

    return outputs


def _build_prompt(payload: RewriteGenerateRequest) -> list[Any]:
    targets = ", ".join(payload.targets)
    schema = {
        "devto": {
            "title": "string",
            "description": "string",
            "tags": ["max 4 lowercase tags"],
            "content_markdown": "string",
            "canonical_url": None,
        },
        "linkedin": {"hook": "string", "post": "string", "cta": "string", "hashtags": ["max 5 hashtags"]},
        "twitter_thread": {"tweets": ["5-10 numbered tweets, each <= 280 chars"]},
        "newsletter": {"subject": "string", "preview_text": "string", "body": "string", "cta": "string"},
        "seo": {"seo_title": "<=60 chars", "meta_description": "<=155 chars", "slug": "string", "keywords": ["strings"]},
    }
    system = (
        "You create platform-specific rewrite packs from one source article. "
        "Use the source content as the only factual basis. Do not add new statistics, citations, names, dates, "
        "case studies, or claims unless they are already present in the source. Preserve nuance and uncertainty. "
        "Return strict JSON only. Do not include markdown fences, commentary, chain-of-thought, or hidden notes."
    )
    human = (
        f"Targets: {targets}\n"
        f"Tone: {payload.tone}\n"
        f"Preserve claims exactly: {payload.preserve_claims}\n\n"
        "Return a JSON object using only the requested target keys. Target schema:\n"
        f"{json.dumps(schema, indent=2)}\n\n"
        "Formatting rules:\n"
        "- DEV.to should be publish-ready Markdown with a clear title, description, and up to 4 tags.\n"
        "- LinkedIn should be concise, hook-driven, and professional.\n"
        "- X/Twitter thread must be split into complete tweet-sized chunks with numbering.\n"
        "- Newsletter should include subject, preview text, an intro/body, and CTA.\n"
        "- SEO fields should be clean and not keyword-stuffed.\n\n"
        "Source content:\n"
        f"{payload.source_content}"
    )
    return [SystemMessage(content=system), HumanMessage(content=human)]


def _save_rewrite_record(
    user_id: str,
    conversation_id: str | None,
    source_message_id: str | None,
    targets: list[str],
    tone: str,
    outputs: dict[str, Any],
) -> str | None:
    client = _client()
    if client is None:
        return None
    try:
        response = (
            client.table("content_rewrites")
            .insert(
                {
                    "user_id": user_id,
                    "conversation_id": _uuid_or_none(conversation_id),
                    "source_message_id": _uuid_or_none(source_message_id),
                    "targets": targets,
                    "outputs": outputs,
                    "tone": tone,
                    "metadata": {"source": "rewrite_pack", "model": openai_model()},
                }
            )
            .execute()
        )
        row = _row(response)
        return row.get("id") if row else None
    except Exception as exc:
        message = str(exc).lower()
        if "content_rewrites" in message or "schema cache" in message or "does not exist" in message:
            logger.info("content_rewrites table is not available; returning rewrite pack without persistence")
            return None
        logger.info("Could not persist rewrite pack user_id=%s error=%s", user_id, type(exc).__name__)
        return None


def generate_rewrite_pack(user_id: str, payload: RewriteGenerateRequest) -> dict[str, Any]:
    message = _verify_message_ownership(user_id, payload.message_id)
    conversation_id = _uuid_or_none(payload.conversation_id) or (message or {}).get("conversation_id")
    source_message_id = _uuid_or_none(payload.message_id)
    source_content = payload.source_content.strip()

    if len(source_content) < 200:
        raise RewriteError("Generate a longer answer before creating a rewrite pack.")

    llm = ChatOpenAI(model=openai_model(), temperature=0.2)
    response = llm.invoke(_build_prompt(payload))
    raw_text = response.content if isinstance(response.content, str) else str(response.content)
    parsed = _extract_json(raw_text)
    outputs = _normalize_outputs(parsed, [str(target) for target in payload.targets], source_content)
    if not outputs:
        raise RewriteError("No rewrite outputs were generated.")

    persisted_id = _save_rewrite_record(
        user_id=user_id,
        conversation_id=conversation_id,
        source_message_id=source_message_id,
        targets=[str(target) for target in payload.targets],
        tone=payload.tone,
        outputs=outputs,
    )
    rewrite_id = persisted_id or str(uuid4())
    return {
        "rewrite_id": rewrite_id,
        "conversation_id": conversation_id,
        "source_message_id": source_message_id,
        "outputs": outputs,
    }
