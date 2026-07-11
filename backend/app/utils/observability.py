from __future__ import annotations

import logging
import os
from contextlib import contextmanager, nullcontext
from typing import Any, Iterator

logger = logging.getLogger(__name__)


def langsmith_enabled() -> bool:
    tracing = os.getenv("LANGCHAIN_TRACING_V2", "").strip().lower()
    return tracing in {"1", "true", "yes", "on"} and bool(os.getenv("LANGCHAIN_API_KEY"))


def langsmith_project() -> str:
    return os.getenv("LANGCHAIN_PROJECT", "projectx-ai-content-studio")


def observability_status() -> dict[str, Any]:
    return {
        "langsmith_enabled": langsmith_enabled(),
        "project": langsmith_project(),
        "endpoint": os.getenv("LANGCHAIN_ENDPOINT", "https://api.smith.langchain.com"),
    }


def safe_metadata(**metadata: Any) -> dict[str, Any]:
    return {key: value for key, value in metadata.items() if value is not None}


@contextmanager
def trace_block(
    name: str,
    *,
    run_type: str = "chain",
    inputs: dict[str, Any] | None = None,
    metadata: dict[str, Any] | None = None,
    tags: list[str] | None = None,
) -> Iterator[Any]:
    if not langsmith_enabled():
        with nullcontext() as run:
            yield run
        return

    try:
        from langsmith.run_helpers import trace
    except Exception as exc:
        logger.warning("LangSmith tracing unavailable for %s: %s", name, exc)
        with nullcontext() as run:
            yield run
        return

    try:
        trace_context = trace(
            name,
            run_type=run_type,  # type: ignore[arg-type]
            inputs=inputs or {},
            metadata=safe_metadata(**(metadata or {})),
            tags=tags or ["projectx"],
            project_name=langsmith_project(),
        )
    except Exception as exc:
        logger.warning("LangSmith trace setup failed for %s: %s", name, exc)
        trace_context = nullcontext()

    try:
        run = trace_context.__enter__()
    except Exception as exc:
        logger.warning("LangSmith trace entry failed for %s: %s", name, exc)
        trace_context = nullcontext()
        run = trace_context.__enter__()

    exc_info = (None, None, None)
    try:
        yield run
    except BaseException as exc:
        exc_info = (type(exc), exc, exc.__traceback__)
        suppress = trace_context.__exit__(*exc_info)
        if not suppress:
            raise
    else:
        trace_context.__exit__(None, None, None)


def add_trace_outputs(run: Any, **outputs: Any) -> None:
    if run is None:
        return
    try:
        run.add_outputs(safe_metadata(**outputs))
    except Exception:
        try:
            run.outputs = {**getattr(run, "outputs", {}), **safe_metadata(**outputs)}
        except Exception:
            logger.debug("Could not attach LangSmith trace outputs.", exc_info=True)
