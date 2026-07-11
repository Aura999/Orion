# Phase 14: Auto-Revision from Evaluator

## Goal

Phase 14 adds an optional one-pass quality-improvement loop for eligible low-scoring outputs.

Flow:

generated answer -> initial evaluation -> optional one-pass revision -> final evaluation -> final answer/evaluation metadata

Auto-revision is disabled by default and must be enabled through environment configuration.

## Configuration

Backend environment variables:

```env
ENABLE_AUTO_REVISION=false
AUTO_REVISION_MIN_OVERALL=7
AUTO_REVISION_ON_FLAGS=true
AUTO_REVISION_MAX_PASSES=1
AUTO_REVISION_MODEL=gpt-4.1-mini
```

Defaults are safe:

- auto-revision is off unless explicitly enabled
- max passes is capped at 1
- missing config does not break app startup

## Eligible Routes

Auto-revision can run for:

- blog/research generation
- PDF RAG answers
- refinement outputs

It does not run for:

- greetings and casual chat
- memory commands
- upload/status messages
- errors
- very short or evaluator-skipped responses

## Trigger Logic

Revision can trigger when all are true:

- `ENABLE_AUTO_REVISION=true`
- the route is eligible
- evaluation completed successfully
- revision has not already run

And at least one quality condition is true:

- overall score is below `AUTO_REVISION_MIN_OVERALL`
- evaluator marked output as not passed
- evaluator flags exist and `AUTO_REVISION_ON_FLAGS=true`
- instruction following, completeness, RAG grounding, or citation quality is low

Evaluator failure flags do not trigger revision.

## Revision Strategy

The revision service uses:

- original user request
- original answer
- evaluator scores
- evaluator flags
- evaluator summary and recommendations
- route type
- safe source metadata summaries
- memory context only as non-factual personalization

Rules enforced in the revision prompt:

- revise the answer directly
- do not expose reasoning
- do not mention evaluator use
- preserve factual grounding and citations
- do not invent sources
- for RAG, use only existing PDF/source context
- for blog/research, preserve valid references/citations
- for refinement, preserve original intent

## Streaming Behavior

Normal streaming remains unchanged for the original generation.

When a revision is produced:

- backend sends a `replace` SSE event with the revised final answer
- frontend replaces the assistant message content
- final `done` event contains final evaluation metadata

The UI does not show two assistant answers.

## Evaluation Metadata

Final evaluation metadata can include:

```json
{
  "revision": {
    "auto_revised": true,
    "attempted": true,
    "revision_passes": 1,
    "initial_evaluation_id": "...",
    "initial_overall": 5,
    "final_evaluation_id": "...",
    "final_overall": 8,
    "reason": "overall_below_threshold",
    "revision_summary": "Revised once using evaluator feedback."
  }
}
```

The final evaluation record is patched in local evaluation storage with revision metadata.

## Frontend UI

The existing evaluation badge now shows revision metadata when present:

- collapsed badge shows `Revised`
- expanded details show initial overall, final overall, reason, and revision passes

Export and feedback controls continue to operate on the final assistant message.

## Files Changed

- `backend/.env.example`
- `backend/app/api/routes/chat.py`
- `backend/app/services/evaluation_service.py`
- `backend/app/services/revision_service.py`
- `frontEnd/src/store/chatStore.js`
- `frontEnd/src/components/Chat/EvaluationBadge.jsx`
- `frontEnd/src/components/Chat/MessageBubble.jsx`
- `README.md`
- `NEXT_PHASES.md`

## Manual Test Checklist

- Run with `ENABLE_AUTO_REVISION=false` and verify normal generation/evaluation behavior.
- Run with `ENABLE_AUTO_REVISION=true` and a normal threshold; verify high-scoring outputs do not revise.
- Force revision with `AUTO_REVISION_MIN_OVERALL=11`; verify one revision pass runs.
- Confirm revised content replaces the original assistant message instead of creating a second answer.
- Confirm evaluation badge shows revision metadata.
- Confirm PDF RAG source chips and source drawer still work.
- Confirm export downloads the final revised answer.
- Confirm feedback attaches to the final evaluation.
- Confirm evaluations and feedback persist after Docker restart.

## Validation Performed

- Backend compile check passed with `python -m compileall app`.
- Auto-revision trigger helper returned `False disabled` with default config.
- Auto-revision trigger helper returned `True overall_below_threshold` when `ENABLE_AUTO_REVISION=true` and a low-score evaluation was provided.
- Host `npm` was unavailable in this shell, so frontend build was validated through `docker build -f frontEnd/Dockerfile.prod ...`; Vite build passed with the existing large bundle warning.
- `docker compose up -d --build` rebuilt and started backend and frontend containers.
- `GET /api/health` returned `status: ok`.
- A normal `POST /api/chat` greeting succeeded with auto-revision disabled/default behavior.

## Known Limitations

- Auto-revision is one-pass only.
- It depends on evaluator quality and is not a correctness guarantee.
- It can add latency and model cost.
- It is disabled by default.
- It does not use human feedback automatically yet.
- It is not reinforcement learning or fine-tuning.
- RAG revision is constrained by available source metadata and must not add unsupported claims.

## Status

Phase 14 is implemented as an optional, environment-gated, one-pass evaluator-driven revision loop.
