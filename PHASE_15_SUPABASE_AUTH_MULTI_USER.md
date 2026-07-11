# Phase 15: Supabase Auth and Multi-User Foundation

## Goal

Phase 15 adds Supabase Auth with Google OAuth on the frontend and JWT verification on the FastAPI backend. It turns ProjectX from a local single-user app into a user-aware app while preserving local development and Docker workflows.

This phase does not migrate runtime storage to a production database. Full multi-user storage isolation is planned for Phase 16.

## What Was Implemented

- Supabase frontend client.
- Zustand auth store with session persistence.
- Google OAuth login screen.
- Logout/current-user UI in the sidebar.
- Authorization headers for REST requests and fetch-based SSE streaming.
- Backend current-user dependency.
- Supabase JWT verification using `SUPABASE_JWKS_URL` for new JWKS/ECC signing keys, with legacy `SUPABASE_JWT_SECRET` HS256 fallback.
- Protected chat, document, export, and feedback APIs.
- User ID passed into chat/memory/evaluation flows.
- User ID stored on new document metadata, feedback records, evaluation records, and export records where safe.
- Auth-disabled local/dev mode.

## Frontend Auth Flow

Frontend auth files:

- `frontEnd/src/services/supabaseClient.js`
- `frontEnd/src/store/authStore.js`
- `frontEnd/src/components/Auth/LoginPage.jsx`

When `VITE_AUTH_ENABLED=true`:

1. App initializes Supabase session.
2. Unauthenticated users see the login screen.
3. `Continue with Google` starts Supabase Google OAuth.
4. After redirect, Supabase restores the session.
5. API calls include `Authorization: Bearer <access_token>`.
6. Logout clears the Supabase session.

When `VITE_AUTH_ENABLED` is missing or `false`, the frontend opens directly for local development.

## Backend Verification

Backend auth file:

- `backend/app/services/auth_service.py`

Behavior:

- `AUTH_ENABLED=false`: return a default local user.
- `AUTH_ENABLED=true` and `DEV_AUTH_BYPASS=true` in development: return a default dev user.
- `AUTH_ENABLED=true`: require a Bearer token.
- If `SUPABASE_JWKS_URL` is configured, token verification uses Supabase JWKS signing keys. This supports new ECC P-256 / ES256 Supabase JWT Signing Keys.
- If `SUPABASE_JWKS_URL` is not configured and `SUPABASE_JWT_SECRET` is configured, token verification falls back to legacy HS256 verification.
- Token verification checks signature, expiration, audience, issuer when available, and subject.
- `sub` becomes `current_user.user_id`.
- `email` is extracted when present.

Health remains public:

```text
GET /api/health
```

Protected APIs include chat, streaming chat, document upload/chunk routes, exports, and feedback.

## Environment Variables

Frontend:

```env
VITE_AUTH_ENABLED=true
VITE_SUPABASE_URL=
VITE_SUPABASE_ANON_KEY=
VITE_API_BASE_URL=http://localhost:8000
```

Backend:

```env
AUTH_ENABLED=true
SUPABASE_URL=
SUPABASE_JWKS_URL=
SUPABASE_JWT_SECRET=
SUPABASE_AUDIENCE=authenticated
DEV_AUTH_BYPASS=false
DEFAULT_DEV_USER_ID=local-dev-user
```

For new Supabase projects using JWT Signing Keys, set `SUPABASE_JWKS_URL` to the project JWKS endpoint, usually:

```text
https://<project-ref>.supabase.co/auth/v1/.well-known/jwks.json
```

`SUPABASE_JWT_SECRET` is only needed for legacy HS256 projects. The frontend must only use the Supabase anon key. Never expose the service role key or JWT secret to the frontend.

## Supabase Setup

1. Create a Supabase project.
2. Enable Google OAuth in Supabase Auth providers.
3. Configure redirect URLs:
   - `http://localhost:5173`
   - deployed frontend URL later
4. Copy Supabase project URL and anon key into `frontEnd/.env`.
5. Copy the backend JWKS URL into `backend/.env`. For new ECC signing-key projects, `SUPABASE_JWT_SECRET` can stay blank.
6. Set `AUTH_ENABLED=true` and `VITE_AUTH_ENABLED=true`.

No custom OTP, magic-link-only flow, backend email sending, Resend, SendGrid, or SMTP integration is implemented.

## Local Auth-Disabled Mode

For local development without Supabase:

Frontend:

```env
VITE_AUTH_ENABLED=false
```

Backend:

```env
AUTH_ENABLED=false
```

Docker Compose is configured for auth-disabled local mode by default.

## User-Scoped Context

Implemented now:

- Semantic memory uses authenticated `user_id`.
- New uploaded document metadata stores `user_id`.
- New evaluations store `user_id`.
- New feedback records store `user_id`.
- New export records store `user_id`.

Not fully implemented yet:

- Physical document/chunk/FAISS isolation per user.
- Database-backed metadata.
- Object storage for user-scoped files.
- Production-grade multi-user storage policies.

Legacy local records without `user_id` remain valid as local/default-user data.

## Security Notes

- Backend verifies JWTs; it does not trust frontend user IDs.
- JWKS verification is preferred for new Supabase signing-key projects.
- JWT secret stays backend-only when using legacy HS256 verification.
- Supabase anon key is safe for frontend use.
- Service role key must not be exposed to the frontend.
- Protected route errors return safe `401` messages.

## Files Changed

- `backend/app/config/settings.py`
- `backend/app/services/auth_service.py`
- `backend/app/api/routes/chat.py`
- `backend/app/api/documents.py`
- `backend/app/api/exports.py`
- `backend/app/api/feedback.py`
- `backend/app/services/document_store.py`
- `backend/app/services/evaluation_service.py`
- `backend/app/services/export_service.py`
- `backend/app/services/feedback_service.py`
- `backend/.env.example`
- `frontEnd/package.json`
- `frontEnd/src/services/supabaseClient.js`
- `frontEnd/src/store/authStore.js`
- `frontEnd/src/components/Auth/LoginPage.jsx`
- `frontEnd/src/services/api.js`
- `frontEnd/src/App.jsx`
- `frontEnd/src/components/Sidebar/SidebarFooter.jsx`
- `frontEnd/.env.example`
- `docker-compose.yml`

## Manual Test Checklist

- Auth disabled: `AUTH_ENABLED=false`, `VITE_AUTH_ENABLED=false`; verify app opens and chat works.
- Auth enabled without frontend Supabase env: verify login screen shows clear configuration error.
- Auth enabled without token: direct protected backend calls return `401`.
- Google OAuth: verify login redirects through Supabase and returns to the app.
- After login: chat, streaming, PDF upload/RAG, source drawer, export, feedback, evaluation badge, and auto-revision still work.
- Logout: session clears and login screen returns.
- Docker auth-disabled mode: `docker compose up --build` still opens the app without Supabase.

## Known Limitations

- Phase 15 adds auth and user context, not full production storage isolation.
- Local filesystem data is still physically shared until Phase 16.
- Existing legacy documents/memories/evaluations may not have `user_id`.
- Google OAuth depends on Supabase provider setup.
- Email OTP/magic-link auth is intentionally not the primary path.
- No backend email provider is used.

## Status

Phase 15 establishes the Supabase Auth and user-aware backend foundation. ProjectX is ready for Phase 16: production storage migration.
