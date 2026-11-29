# LLM Router

**English** | [Português](README.pt-BR.md)
> Keeps responses available by trying another provider when the first has a temporary failure.

**What this project demonstrates**
- Queries providers in sequence until a valid response is received.
- Reports which provider responded and how long it took.
- Distinguishes temporary failures from configuration errors.

## Demo
![Fallback between providers](docs/fallback.en.svg)

The router tries three providers before receiving a valid response.

## How it works
```mermaid
flowchart LR
    A[CLI] --> B[Router]
    B --> C[Provider 1]
    C -->|temporary failure| D[Provider 2]
    B --> E[Response and latency]
```
- The request goes to the providers configured for the task.
- Temporary failures or empty responses trigger the next attempt.
- The response includes the provider and its latency.

## Design decisions
- Timeouts, HTTP 429, HTTP 5xx and empty content trigger fallback.
- HTTP configuration errors, such as invalid authentication, are propagated.
- Unknown tasks and missing keys raise a configuration error before any request.
- Keys stay in environment variables, outside the TOML file.

<details>
<summary>Technical details: stack, setup and tests</summary>

Stack: Python 3.12, HTTPX, Pydantic and TOML.

Edit `providers.toml` with real URLs and models and export the variables listed in `.env.example`.
```bash
uv sync
uv run llm-router "Explique automação"
```
Use `--config arquivo.toml` for a different configuration and `--task code` to select a list configured in `tasks.code`.

Tests:
```bash
uv run pytest -q
```

Variables in `.env.example`: `PROVIDER_ONE_API_KEY` and `PROVIDER_TWO_API_KEY`.
</details>
