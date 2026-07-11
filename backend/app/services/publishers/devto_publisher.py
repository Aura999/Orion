from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.config.settings import devto_api_key

logger = logging.getLogger(__name__)

DEVTO_ARTICLES_URL = "https://dev.to/api/articles"
TIMEOUT_SECONDS = 30


class DevtoPublishingError(RuntimeError):
    pass


@dataclass
class DevtoPublishResult:
    external_post_id: str | None
    external_url: str | None
    response_payload: dict[str, Any]


def publish_article(
    *,
    title: str,
    content_markdown: str,
    tags: list[str] | None = None,
    publish_mode: str = "draft",
    canonical_url: str | None = None,
    cover_image_url: str | None = None,
) -> DevtoPublishResult:
    api_key = devto_api_key()
    if not api_key:
        raise DevtoPublishingError("DEV.to publishing is not configured.")

    article: dict[str, Any] = {
        "title": title,
        "body_markdown": content_markdown,
        "published": publish_mode == "published",
        "tags": tags or [],
    }
    if canonical_url:
        article["canonical_url"] = canonical_url
    if cover_image_url:
        article["main_image"] = cover_image_url

    payload = json.dumps({"article": article}).encode("utf-8")
    request = Request(
        DEVTO_ARTICLES_URL,
        data=payload,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "api-key": api_key,
            "User-Agent": "ProjectX-AI-Studio/1.0",
        },
    )
    try:
        with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            raw = response.read().decode("utf-8")
    except HTTPError as exc:
        logger.warning("DEV.to publish failed status=%s", exc.code)
        raise DevtoPublishingError("DEV.to rejected the publish request.") from exc
    except URLError as exc:
        logger.warning("DEV.to publish network failure: %s", type(exc).__name__)
        raise DevtoPublishingError("Could not reach DEV.to. Please try again.") from exc
    except Exception as exc:
        logger.warning("DEV.to publish failed: %s", type(exc).__name__)
        raise DevtoPublishingError("DEV.to publishing failed.") from exc

    try:
        response_payload = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        response_payload = {}

    return DevtoPublishResult(
        external_post_id=str(response_payload.get("id")) if response_payload.get("id") is not None else None,
        external_url=response_payload.get("url") or response_payload.get("canonical_url"),
        response_payload=response_payload if isinstance(response_payload, dict) else {},
    )
