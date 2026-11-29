# AI Radar

**English** | [Português](README.pt-BR.md)
> Reduces the work of following AI news by summarizing items not seen before.

**What this project demonstrates**
- Collects news from public sources by category.
- Avoids repeating links already recorded within the retention period.
- Delivers a Markdown digest to Discord or the console.

## Demo
![AI radar digest](docs/digest.en.svg)

The digest groups fixture items by category, with summaries from a mock provider.

## How it works
```mermaid
flowchart LR
    A[systemd timer] --> B[CLI]
    C[RSS and Atom feeds] --> B
    D[JSON state] <--> B
    B --> E[OpenAI-compatible LLM]
    E --> F[Markdown digest]
    F --> G[Discord or console]
    B --> H[Failure alert]
```
- Each run checks feeds and identifies unseen links.
- A model summarizes the items, grouped into a digest by category.
- The digest is saved and sent to Discord or printed; failures trigger an alert.

## Design decisions
- URLs are identified by SHA-256 and retained in state for 30 days.
- State is saved only after delivery; a failure triggers an alert and may cause redelivery on the next run.
- The service sends alerts and the systemd example also uses `OnFailure`; failures may trigger two alerts.

<details>
<summary>Technical details: stack, setup and tests</summary>

Stack: Python 3.12, HTTPX, feedparser, Pydantic v2, PyYAML, pytest and uv.

```bash
uv sync
cp .env.example .env
# Export LLM_API_KEY and any other desired variables in the environment.
uv run ai-radar run --dry-run
uv run ai-radar run
```
Run from the project directory. Set `LLM_BASE_URL` and `LLM_MODEL` if needed; the default uses the OpenAI API. Set `DISCORD_WEBHOOK_URL` to send to Discord. Dry-run mode still queries feeds and the LLM, saves the digest and prints it, but does not send it or update state. Files in `deploy/` are examples: adjust paths, user and environment before installing the timer.

Tests:
```bash
uv run pytest -q
```
Tests use local XML, a mock LLM and a simulated HTTP transport, with no network access.

Variables in `.env.example`: `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` and `DISCORD_WEBHOOK_URL`.
</details>
