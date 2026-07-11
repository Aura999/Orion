# Phase 17.3: Publishing Rewrite Pack

## Goal

Phase 17.3 adds a review-first repurposing workflow for long assistant-generated content. Users can turn one generated answer into platform-ready drafts before export or publishing.

This phase does not publish to LinkedIn, X/Twitter, Medium, newsletters, or SEO tools. It generates drafts only. DEV.to publishing remains approval-gated through the existing Publish modal.

## Supported Rewrite Targets

- DEV.to article version with title, description, tags, and Markdown body.
- LinkedIn post with hook, body, CTA, and hashtags.
- X/Twitter thread with numbered tweet-sized chunks.
- Newsletter intro with subject, preview text, body, and CTA.
- SEO package with SEO title, meta description, slug, and keywords.

## Backend

New route:

- `POST /api/rewrites/generate`

The endpoint requires the authenticated current user and accepts:

- `conversation_id`
- `message_id`
- `source_content`
- `targets`
- `tone`
- `preserve_claims`

The backend verifies message ownership when a persisted `message_id` is supplied. It uses the configured OpenAI chat model to return structured JSON and instructs the model to use the source content as the only factual basis.

## Persistence

New migration:

- `supabase/migrations/0003_content_rewrites.sql`

New table:

- `public.content_rewrites`

Records include:

- `user_id`
- `conversation_id`
- `source_message_id`
- `targets`
- `outputs`
- `tone`
- `metadata`

RLS restricts users to their own rows. If the migration has not been applied yet, rewrite generation still returns results and logs a safe persistence skip.

## Frontend

Assistant messages eligible for export/publishing now show:

- `Repurpose: Generate Pack`

The modal supports:

- Target selection.
- Tone selection.
- Generate/loading/error states.
- Result tabs by platform.
- Copy buttons.
- `Use in Publish` for the DEV.to rewrite when publishing is enabled.

`Use in Publish` opens the existing Publish modal prefilled with the DEV.to rewrite. The user must still click `Approve & Publish`; no rewrite operation publishes anything automatically.

## Safety Model

- No auto-publishing.
- No frontend platform API calls.
- No external publishing API keys in frontend code.
- Backend uses `current_user.user_id`; frontend user IDs are ignored.
- Rewrites are drafts and should be reviewed before publishing.
- Prompt instructions prohibit adding new factual claims not present in the source.

## Tests Run

- `cd backend && .\.venv\Scripts\python.exe -m compileall app` passed.
- `cd frontEnd && npm run build` was attempted, but `npm` is not available in the current shell (`CommandNotFoundException`).

## Known Limitations

- LinkedIn, X/Twitter, newsletter, and SEO outputs are drafts only.
- No direct LinkedIn/X/Medium publishing is implemented in this phase.
- Rewrite quality depends on the source content quality.
- Weak citations or unsupported claims in the source can be carried into rewrites.
- Users should review generated drafts before publishing.
