# Legacy System Contribution Reconciliation

**English** | [Português](README.pt-BR.md)
> Compares payroll contributions with a supplementary pension system that has no API and highlights differences for review.

**What this project demonstrates**
- Automated navigation and export from a system without an API.
- Retries, failure evidence and execution auditing.
- Reconciliation of amounts and missing records in a spreadsheet.

## Demo
![Fictitious legacy system screen](docs/sistema.png)
A paginated contributions screen with masked names and fictitious data.

![Fictitious reconciliation summary](docs/conciliacao.en.svg)
Sample results and differences requiring review.

## How it works
```mermaid
flowchart LR
    A[Log in to system] --> B[Query contribution month]
    B --> C[Export CSV]
    C --> D[Compare with payroll]
    D --> E[Review report]
```
- The bot opens the screen and downloads all contributions for the month as CSV.
- Comparison uses participant and contribution month, with configurable tolerance for amounts.
- The XLSX report shows matched, missing and mismatched records; the terminal displays a summary.
- All included information is fictitious.

## Design decisions
- A person reviews differences before deciding on any correction.
- The bot only reads and exports data; it does not modify the legacy system.
- Credentials come from the environment to keep them out of code and audit logs.

## Public demo
```bash
docker compose up -d --build
```
The API listens at `http://127.0.0.1:8103` (loopback only, meant to sit behind a reverse proxy). No LLM is involved and all data is fictitious.
- `GET /healthz` returns `{"status":"ok"}` and is exempt from limits.
- `POST /reconcile` takes `{"competencia": "2026-10"}` and optionally `"folha"`: up to 50 items `{"participant_id": "P001", "valor": "100.00"}` (value from 0 to 1,000,000, two decimals). Without `folha` it uses `data/folha.xlsx`. It runs the real Playwright robot against the fictitious system (served on 127.0.0.1 inside the container) and returns the summary, rows, robot steps and duration. Nothing is stored.
- One robot job runs at a time inside a child process killed after `JOB_TIMEOUT_S` (504); up to `QUEUE_MAX` requests wait and the rest get 503 with `Retry-After`.

| Variable | Default | Meaning |
| --- | --- | --- |
| `RATE_PER_MIN` | `5` | Requests per IP per minute (429 with `Retry-After`) |
| `DAILY_CAP` | `100` | Requests per day in America/Sao_Paulo (503) |
| `MAX_BODY_BYTES` | `8192` | Maximum body size (413) |
| `REQUEST_TIMEOUT_S` | `150` | Total request timeout (504); must exceed (1 + `QUEUE_MAX`) x `JOB_TIMEOUT_S`; the app refuses to start otherwise |
| `JOB_TIMEOUT_S` | `45` | Robot job timeout (504) |
| `QUEUE_MAX` | `2` | Requests waiting for the running job |
| `TRUSTED_PROXY` | unset | `1` uses the last `X-Forwarded-For` entry as client IP |

<details>
<summary>Technical details: stack, setup and tests</summary>

- Python, FastAPI, synchronous Playwright, openpyxl and uv.
- Run from this project directory: `cp .env.example .env`, `uv sync` and `uv run playwright install chromium`.
- Run `uv run rpa-conciliar --competencia 2026-10`. By default, it starts the local fictitious system and uses `data/folha.xlsx`.
- Use `--url` for a compatible system already running, `--folha` for another spreadsheet and `--saida` for another output directory. The payroll spreadsheet must have the columns `participant_id`, `competencia` and `valor`.
- Output includes `sistema.csv`, `conciliacao.xlsx` and `audit.jsonl`; navigation failures also produce `falha.png`. The screenshot may contain screen data and must be protected.
- Set `LEGACY_USER`, `LEGACY_PASSWORD`, `LEGACY_SECRET`, `LEGACY_DELAY_SECONDS` and `RPA_TOLERANCE` in `.env`. The simulated delay is in seconds and the tolerance is in Brazilian reais.
- Tests: `uv run pytest -q`. Browser tests are marked `e2e` and skipped when Chromium is not installed.
</details>
