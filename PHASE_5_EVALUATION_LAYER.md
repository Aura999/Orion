# Phase 5 Evaluation Layer

## 1. What Was Implemented

ProjectX now has an optional backend quality evaluation layer.

The evaluator scores eligible assistant outputs after generation, saves evaluation records locally, and adds LangSmith trace metadata. It does not block responses, reject answers, or auto-regenerate content.

Implemented service:

- `backend/app/services/evaluation_service.py`

Integrated paths:

- blog/content generation
- PDF RAG answers
- refinement/editing outputs

Skipped paths:

- casual chat
- greetings
- identity/capability answers
- memory command confirmations
- very short utility responses

## 2. Environment Variables

Add to `backend/.env` to enable evaluation:

```env
ENABLE_EVALUATION=true
EVALUATOR_MODEL=gpt-4.1-mini
EVALUATION_STORE_PATH=storage/evaluations/evaluations.json
```

Defaults:

- `ENABLE_EVALUATION` defaults to disabled.
- `EVALUATOR_MODEL` defaults to `gpt-4.1-mini`.
- `EVALUATION_STORE_PATH` defaults to `backend/storage/evaluations/evaluations.json`.

The app runs normally if evaluation is disabled or if evaluation fails.

## 3. Evaluation Schema

Each record contains:

```json
{
  "evaluation_id": "eval_...",
  "request_id": "req_...",
  "route_type": "blog | rag | refinement",
  "intent": "generate_content",
  "created_at": "...",
  "model": "gpt-4.1-mini",
  "scores": {
    "instruction_following": 0,
    "grounding": 0,
    "structure": 0,
    "citation_quality": 0,
    "completeness": 0,
    "conciseness": 0,
    "overall": 0
  },
  "flags": [],
  "summary": "...",
  "recommendations": [],
  "passed": true
}
```

Supported flags:

- `possible_hallucination`
- `weak_citations`
- `too_long`
- `too_short`
- `memory_override_risk`
- `poor_structure`
- `missing_sources`
- `evaluation_parse_failed`
- `evaluation_failed`

## 4. Scoring Dimensions

Blog generation:

- instruction following
- structure
- research grounding
- citation quality
- completeness
- conciseness
- output polish

PDF RAG:

- grounding in selected PDF/source metadata
- source usage
- faithfulness
- completeness
- conciseness
- insufficient-context handling

Refinement:

- meaning preservation
- requested tone/format
- clarity improvement
- unsupported-claim avoidance
- user constraint following

## 5. Storage Layout

Evaluations are saved locally:

```text
backend/storage/evaluations/evaluations.json
```

Behavior:

- directory is created if missing
- records are appended to a readable JSON file
- writes use a temp file and replace
- corrupt files are moved aside with a `.corrupt-<timestamp>.json` suffix when detected

No database was added.

## 6. LangSmith Trace Names

Evaluation spans:

- `projectx.evaluate.output`
- `projectx.evaluate.blog_quality`
- `projectx.evaluate.rag_grounding`
- `projectx.evaluate.refinement_quality`
- `projectx.evaluate.save`

Metadata includes:

- `request_id`
- `route_type`
- `intent`
- `overall_score`
- `passed`
- `flags`
- `flags_count`
- score fields
- assistant output length
- source count

## 7. Privacy And Safety

Evaluation metadata avoids:

- full uploaded PDF text
- full source chunks
- full semantic memory text
- API keys
- raw provider stack traces

The evaluator prompt receives only bounded output text and safe source metadata/snippets.

## 8. Failure Behavior

Evaluation never blocks user responses.

If evaluator LLM fails:

- backend logs a warning
- LangSmith trace records failure metadata when enabled
- fallback evaluation is saved with `passed=false`
- flags include `evaluation_failed` or `evaluation_parse_failed`

If evaluation storage fails:

- backend logs a warning
- assistant response is unchanged

## 9. Manual Test Checklist

Setup:

- Set `ENABLE_EVALUATION=true`.
- Set `EVALUATOR_MODEL=gpt-4.1-mini`.
- Start backend.

Casual chat skip:

- Send `hi`.
- Verify no evaluation record is created.

Blog evaluation:

- Ask: `Write a short consulting-style blog about AI in rural India.`
- Verify an evaluation record is saved.
- Verify LangSmith evaluation trace appears when LangSmith is enabled.
- Verify scores include `instruction_following`, `structure`, `citation_quality`, and `overall`.

RAG evaluation:

- Upload or use a PDF.
- Ask: `Summarize this PDF in 5 bullet points.`
- Verify an evaluation record is saved.
- Verify grounding/source-related scores appear.
- Verify PDF source chips still work.

Refinement evaluation:

- Ask the app to rewrite/refine an existing generated section.
- Verify an evaluation record is saved.

Failure safety:

- Temporarily disable evaluator model/API key if easy.
- Verify answer still returns and fallback evaluation is logged/saved.

Memory priority:

- Save memory: `I prefer detailed consulting-style blogs.`
- Ask: `Write a short consulting-style blog about AI in healthcare.`
- Verify evaluator does not flag major `memory_override_risk` if output stays short.
- If output is too long, evaluator should flag `too_long` or `memory_override_risk`.

## 10. Known Limitations

- LLM evaluator is heuristic and not a mathematical guarantee.
- Evaluation adds latency and cost when enabled.
- Evaluator does not auto-regenerate bad outputs yet.
- Evaluation is local JSON storage, not an analytics dashboard.
- Grounding score is based on available metadata/snippets, not full formal proof.
- Frontend does not display evaluation scores prominently.

## 11. Future Phase 5.1 Ideas

- Auto-revision when score falls below a threshold.
- UI quality badge.
- Evaluation dashboard.
- Dataset creation from evaluation records.
- LangSmith dataset experiments.
- Stronger RAG faithfulness evaluator with citation verification.
- Human feedback thumbs up/down.
- Regression test suite for prompts.
