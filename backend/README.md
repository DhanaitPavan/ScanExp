# ScanExp Backend

FastAPI foundation for ScanExp — universal evidence-first ingredient intelligence.

## Scope

This foundation provides:
- FastAPI application factory with CORS, security headers, request IDs, and RFC 7807 `ProblemDetail` error handling.
- Structured logging with PII/secret key redaction.
- Environment-based configuration via `pydantic-settings` (strictly separated from frontend `NEXT_PUBLIC_*` vars).
- Async SQLAlchemy 2.0 + PostgreSQL models and Alembic migrations.
- Full `/v1` API contracts matching `lib/api/types.ts` for image uploads, scan status & SSE events, extracted text, ingredient analysis, reports, follow-up questions, scan history, stats, profile, data export, and deletion.
- Strict upload validation (extension, MIME type, size limit, SHA-256 format, magic-byte inspection).
- Health checks: `/health`, `/health/live`, `/health/ready`.

OCR and LLM reasoning pipelines are intentionally **not** implemented in this foundation step.

## Local Development

```bash
cd backend
cp .env.example .env
python -m pip install -r requirements.txt
# Optional: start PostgreSQL (pgvector) & Redis via Docker
docker compose up -d postgres redis
alembic upgrade head
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

## Security Notes

- Never commit `.env` or hardcode API keys/secrets.
- In production (`APP_ENV=production`), `SECRET_KEY` must be a strong random value (32+ chars), `SESSION_COOKIE_SECURE=true`, and `CORS_ALLOWED_ORIGINS` must list only trusted HTTPS origins.
- Backend secrets (`DATABASE_URL`, `SECRET_KEY`, `S3_*`, `LLM_API_KEY`, etc.) must never be copied into frontend `NEXT_PUBLIC_*` environment variables.
