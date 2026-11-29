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
