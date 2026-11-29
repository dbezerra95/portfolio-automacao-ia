# Auto Parts Store Assistant

**English** | [Português](README.pt-BR.md)
> Automates message triage and allows people to take over customer service.

**What this project demonstrates**
- Responds to customers with support from a language model.
- Pauses the bot when a person takes over a conversation.
- Identifies suppliers and spam, protects personal data and logs decisions for auditing.

## Demo
![Conversation with human takeover and supplier triage](docs/conversa.png)

The conversation demonstrates pausing after human intervention and supplier triage.

## How it works
```mermaid
flowchart LR
    A[Webhook] --> B[Classification and pause]
    B -->|customer| C[LLM provider]
    B -->|human| D[(SQLite)]
    B -->|supplier or spam| E[Triage]
```
- The webhook checks whether the conversation is paused.
- Customer messages go to the model; suppliers and spam are flagged.
- The response is returned through the webhook, without actually sending it to WhatsApp.

## Design decisions
- Human takeover pauses the conversation for 12 hours by default, configurable through `HUMAN_PAUSE_HOURS`.
- Suppliers are flagged and spam is silenced, without an automatic response.
- Personal data is masked before being sent to the model; the audit log records decisions without message content or plaintext phone numbers.
- The simulator uses a mock provider and requires no credentials.

<details>
<summary>Technical details: stack, setup and tests</summary>

Stack: Python 3.12, FastAPI, Pydantic, HTTPX and SQLite.

```bash
uv sync
uv run python simulate.py
```
To use the real API, set the variables from `.env.example` in the environment and run `uv run uvicorn app:app`. The base URL must point to an OpenAI-compatible API, including `/v1` when needed.

Tests:
```bash
uv run pytest -q
```

Variables in `.env.example`: `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, `DATABASE_PATH`, `HUMAN_PAUSE_HOURS` and `AUDIT_LOG_PATH` (default: `audit.jsonl`).
</details>
