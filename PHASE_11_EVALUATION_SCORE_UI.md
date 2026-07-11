# Phase 11: Evaluation Score Badge / Quality UI

## Goal

Expose the existing backend evaluator results in the chat UI as a subtle quality badge under eligible assistant responses.

The goal is to show that ProjectX AI Studio not only generates content, but also checks important outputs for quality, grounding, structure, citations, and instruction-following.

## Backend Evaluation Metadata Handling

The evaluator already scores eligible outputs and saves records locally under `backend/storage/evaluations/evaluations.json`.

Phase 11 adds a compact frontend-safe evaluation payload to streaming `done` events when evaluation is available:

```json
{
  "type": "done",
  "evaluation": {
    "evaluation_id": "eval_...",
    "passed": true,
    "scores": {
      "overall": 7,
      "instruction_following": 8,
      "grounding": 8,
      "structure": 7,
      "citation_quality": 7,
      "completeness": 8,
      "conciseness": 7
    },
    "flags": [],
    "summary": "...",
    "recommendations": [],
    "model": "gpt-4.1-mini",
    "created_at": "..."
  }
}
```

Evaluation still happens after the full answer is generated. Token streaming remains unchanged; the final `done` event waits for evaluation only on eligible RAG, blog, and refinement responses.

## Frontend Badge Behavior

Assistant messages can now store `message.evaluation`.

When evaluation metadata exists, `EvaluationBadge` renders under the assistant message controls:

- collapsed pill: `Evaluated · Overall X/10 · Passed` or `Needs review`
- compact secondary metrics for grounding/citations
- expandable details panel with score rows, flags, summary, and recommendations

The badge is hidden when evaluation is missing, disabled, skipped, or malformed.

## Outputs That Show Badges

Badges can appear for:

- blog generation
- PDF RAG answers
- refinement outputs

## Outputs That Are Skipped

Badges do not appear for:

- casual chat
- greetings
- memory command confirmations
- upload success cards
- error messages
- older persisted frontend messages without evaluation metadata

## Files Changed

- `backend/app/api/routes/chat.py`
- `frontEnd/src/store/chatStore.js`
- `frontEnd/src/components/Chat/EvaluationBadge.jsx`
- `frontEnd/src/components/Chat/MessageBubble.jsx`
- `README.md`
- `NEXT_PHASES.md`

## Tests Run

- `cd backend && .\.venv\Scripts\python.exe -m compileall app`
- Frontend build validation through Docker production build because host `npm` is not available in this shell.
- `docker compose build`
- `docker compose up -d`
- Backend health check
- Frontend HTTP check

## Manual Test Checklist

- Ask `hi`; confirm normal reply and no evaluation badge.
- Ask `What do you remember about me?`; confirm memory works and no badge.
- Ask `Write a short consulting-style blog about AI in rural India.`; confirm badge appears and expands.
- Export the generated blog; confirm export still works.
- Ask an uploaded PDF question; confirm source chips/source drawer still work and badge appears when evaluation is enabled.
- Ask for a refinement; confirm badge appears on the refined output.
- Set `ENABLE_EVALUATION=false`; confirm app still works and no badge appears.

## Known Limitations

- Evaluation is LLM-based and heuristic, not a formal correctness guarantee.
- The badge appears only when the backend evaluator returns metadata.
- Evaluation can add latency to the final `done` event for eligible streaming responses.
- Existing older messages in local frontend storage do not have evaluation metadata.
- There is no full evaluation dashboard yet.

## Phase Status

Phase 11 is complete as a per-message quality signal UI. Phase 12 remains Export Polish / Branded Templates.
