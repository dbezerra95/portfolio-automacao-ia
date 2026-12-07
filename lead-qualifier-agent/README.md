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
- Every response carries `notice`, a short text for the visitor: AI demo, fictitious data, the text is not stored.
- Prompt injection: the lead text is untrusted. Obvious attempts (ignore/override instructions, role or `SYSTEM:` markers, prompt disclosure, delimiter tags) never reach the model and get `input_rejected: true` plus the fixed question. Other text goes inside `<lead_message>` markers (markers in the text are removed), the system prompt states it cannot change the instructions, and the model output must be a JSON object whose keys are only the missing fields; anything else is discarded whole, values are length-capped, checked for instruction text and channels are limited to WhatsApp, E-mail or Telephone.
- No lead text is persisted: no logs, DB or files. The llm-budget store records amounts and a fixed label only; `GET /metrics` exposes in-memory aggregate counters (requests, qualified, handoffs, rejected inputs, budget refusals, provider errors). A test runs a conversation and scans every written file and log for the text.
- History is supplied by the integrator; the API does not persist personal data. Each extraction sends the model only one lead message and the names of missing fields, without the rest of the history.

## Agro profile

A second lead schema for agribusiness funnels (resellers, agronomic consultants, cooperatives). Select it per request with `"profile": "agro"` in `POST /qualify`, or for the whole service with `LEAD_PROFILE=agro`; the default stays `legal`, unchanged.

| Field | Values |
|---|---|
| `name` | person name |
| `crop` | `soybean`, `corn`, `coffee`, `cotton`, `livestock`, `other` |
| `area_ha` | hectares, greater than 0 and at most 1,000,000 (`1.200`, `2 mil ha`) |
| `location` | `Município/UF` with a valid Brazilian state (`Sorriso/MT`) |
| `client_type` | `producer`, `agronomic_consultant`, `cooperative`, `reseller` |
| `need` | `soil_sampling`, `satellite_monitoring`, `rural_credit`, `other` |
| `rural_credit` | `has`, `none`, `planning` (status only: no amounts, banks or account data are asked for or stored) |
| `urgency` | `immediate`, `this_season`, `next_season`, `no_deadline` |
| `channel` | WhatsApp, E-mail or Telephone |

Every value is normalized to a closed set or a bounded number, so the lead record never carries free text. The same defenses apply: injection attempts never reach the model, the output must be a JSON object with only the missing fields, and questions about prices, interest rates, credit approval or input dosages get a safe handoff to a consultant. The visitor-facing questions are in Portuguese, the audience of the demo.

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

Variables in `.env.example`: `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`, `LLM_ENABLED`, `LEAD_PROFILE` (`legal` or `agro`) and the llm-budget variables (`LLM_BUDGET_*`, `LLM_PRICE_*`, `LLM_MAX_OUTPUT_TOKENS`).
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

**LLM spend cap (llm-budget).** With `LLM_ENABLED=true`, every model call goes through [llm-budget](../llm-budget/README.md): the worst case is reserved before the request and the reported usage is settled after it. The cap is persistent (SQLite on the `llm-budget` volume, monthly cycle in America/Sao_Paulo) and survives restarts. If the cap would be exceeded, or the budget is unavailable (missing price, unreadable DB), the API answers 503 with a clear message and the model is not called. Scope `demo-lead`, default cap US$ 10/month (`LLM_BUDGET_USD`); the two public demos add up to US$ 25 (rag-normativos 15 + lead-qualifier-agent 10), each with its own scope and DB so one demo cannot drain the other. Prices are required: `LLM_PRICE_INPUT_PER_MTOK`, `LLM_PRICE_OUTPUT_PER_MTOK`. Alerts at 50% and 80%: `LLM_BUDGET_ALERT_CMD`. The in-memory limits below only cap request volume.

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
