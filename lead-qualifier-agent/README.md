# Lead Qualification

**English** | [Português](README.pt-BR.md)
> Collects initial information for a fictitious law firm and provides a summary for legal review.

**What this project demonstrates**
- Extracts information from free-form messages and completes intake with fixed questions.
- Filters inappropriate response patterns and offers a safe handoff.
- Provides structured data for review by a lawyer.

## Demo
![Qualification conversation](docs/conversa.png)

The intake extracts multiple fields from one message and flags a legal question.

![Structured summary for a lawyer](docs/handoff.en.svg)

The summary brings together the collected information for human review.

## How it works
```mermaid
flowchart LR
    A[Form or message] --> B[Illustrative n8n flow]
    B --> C[Qualification API]
    C --> D[LLM provider]
    D --> E[Validation and fixed question]
    E --> F[Summary for lawyer]
    F --> G[Helpdesk and notification]
```
- The API reconstructs the conversation from the history supplied by the integrator.
- The model extracts fields as JSON; the displayed question is fixed, and legal questions receive a safe handoff.
- Once all fields are complete, the API returns a summary; the n8n flow is illustrative.

## Design decisions
- Required fields and the summary are validated with Pydantic; the debt amount must be numeric and nonnegative.
- The phrase filter is a partial defense, not a semantic guarantee. Fixed questions prevent exposure of arbitrary model text; legal decisions remain with the lawyer.
- History is supplied by the integrator; the API does not persist personal data. Each extraction sends the model only one lead message and the names of missing fields, without the rest of the history.

<details>
<summary>Technical details: stack, setup and tests</summary>

Stack: Python 3.12, FastAPI, Pydantic v2, HTTPX, pytest and uv.

```bash
uv sync
cp .env.example .env
# Export the configured variables in the environment before starting.
uv run uvicorn qualifier.api:app --reload
```
Send `POST /qualify` with `{"history": [], "message": "Ana"}`. On each subsequent turn, preserve the user message and assistant response in history, including `field` set to the received `next_field`. The final summary is returned in `handoff`; `needs_handoff` flags legal questions or inappropriate model output. The n8n example requires changes to addresses, authentication and history persistence before use.

Tests:
```bash
uv run pytest -q
```
Tests use a mock provider and do not access the network.

Variables in `.env.example`: `LLM_API_KEY`, `LLM_BASE_URL` and `LLM_MODEL`.
</details>

## Run with Docker (demo mode)

```bash
docker compose up -d --build
```

The API is available at `http://127.0.0.1:8102`; check `GET /healthz` for status.
`LLM_ENABLED` defaults to `false`: no LLM or embedding requests are made, no key is
required, and responses include `X-Demo-Mode: 1`. The deterministic demo extracts
only the first missing field per message (name, company, Brazilian debt amount,
situation, contact channel). Send one answer per turn and preserve history.
Only `LLM_ENABLED=true` selects the OpenAI-compatible provider, which requires
`LLM_API_KEY` and optionally `LLM_BASE_URL` / `LLM_MODEL` in the environment.

Limits are configured in `compose.yaml`: `RATE_PER_MIN=20` per IP over 60 seconds,
`DAILY_CAP=500` globally per calendar day in America/Sao_Paulo,
`MAX_BODY_BYTES=32768`, and `REQUEST_TIMEOUT_S=20`. Messages accept 1–1000 characters;
history accepts at most 20 messages, each with content up to 1000 characters.
`GET /healthz` is exempt. Counters are in memory, reset on restart, and require
one worker. The timeout returns 504; an already running synchronous operation
can continue in its thread until it finishes.

The container runs as a non-root user with a read-only filesystem. The port binds
only to loopback; place Caddy in front for public access. Compose sets
`TRUSTED_PROXY=1` to use the last `X-Forwarded-For` value appended by the local
proxy. Without this flag, the app uses the socket IP; Uvicorn automatic proxy
header processing is disabled in the container.
