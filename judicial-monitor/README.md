# Daily Court Monitor

**English** | [Português](README.pt-BR.md)
> Tracks court publications and case activity to help manage deadlines without opening portals every day.

**What this project demonstrates**
- Integration with three public court data sources: DataJud (case metadata) and DJEN (Brazil's national electronic court gazette), both from CNJ (the National Council of Justice), and PJe (electronic court proceedings) at TJDFT (the Federal District and Territories court), by case number, without login or personal data.
- Resilience through retries and failure alerts.
- Auditing and privacy by design.

## Demo
![Run with fictitious data](docs/execucao.en.svg)
A simulated run with fictitious API responses.

## How it works
```mermaid
flowchart LR
    A[Case list] --> B[DataJud, DJEN and PJe TJDFT]
    B --> C[Compare with state]
    C --> D[Console or webhook]
    D --> E[State and audit log]
```
- Queries DJEN notices, PJe activity at both trial and appellate levels, and DataJud case class, subjects, court division and activity for each case number. DataJud does not provide decision text or parties.
- The first run reports all items found; later runs report only new items.
- Failures trigger an alert and return an error to the service.
- The audit log records counts, duration and error type for each source.

## Design decisions
- No search by CPF (Brazilian individual taxpayer ID) or name: only case numbers, a privacy decision aligned with LGPD (Brazil's data protection law).
- Idempotent state stores identifiers after each successful notification, allowing recovery after failures.
- Console or webhook alerts and the OnFailure unit make failures visible; hashing the case number reduces exposure in logs.

<details>
<summary>Technical details: stack, setup and tests</summary>

Python, uv, httpx, Pydantic, PyYAML and Rich. URLs for both court levels can be adjusted in YAML. The sample case number is fictitious; replace it before querying real APIs.

```bash
uv sync
uv run judicial-monitor run --config config.example.yaml --dry-run
uv run pytest -q
```

Set `DATAJUD_API_KEY` to the public key published by CNJ in the [DataJud documentation](https://datajud-wiki.cnj.jus.br/api-publica/acesso/). The mapped DataJud courts are TJDFT and TJSP (the São Paulo state court); others return a configuration error.

Dry-run queries the APIs and writes audit logs, but prints notifications and leaves state unchanged. Without dry-run, `DISCORD_WEBHOOK_URL` sets the webhook; if absent, the console is used. See `.env.example` and export the variable in the shell or configure the `.env` file for the service. State and audit paths are relative to the configuration file. Files in `deploy/` are example systemd user units; adjust paths and enable the timer. Scheduling uses the system time zone. External APIs may change or become unavailable.
</details>
