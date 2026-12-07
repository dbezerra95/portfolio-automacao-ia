# Portfolio: Automation and Applied AI

**English** | [Português](README.pt-BR.md)

Practical projects in automation, systems integration and AI with human oversight.

![CI](https://github.com/dbezerra95/portfolio-automacao-ia/actions/workflows/ci.yml/badge.svg)

## What this repository demonstrates

- Process automation and data collection with verifiable results.
- AI applied to customer service, triage and analysis, with human decisions where needed.
- Engineering with automated tests, systems integration and CI.

## Live demos

Running in public, no sign-up. The last three open an interactive API page in the browser. Each demo has usage limits so it stays free and stable.

| Demo | What you can do | Code |
| --- | --- | --- |
| [Soil management zones](https://demo-agro.dbctech.tech) | Pick a real center pivot or draw a field: get management zones from 3 seasons of satellite imagery, composite soil sampling points and a 2-page field guide (PDF, GeoJSON, KML, shapefile). | [soil-management-zones](soil-management-zones/README.md) |
| [Regulations RAG](https://demo-rag.dbctech.tech) | Through the interactive API page, ask about Brazilian pension fund law: the answer cites the article, or declines when no supporting text exists. | [rag-normativos](rag-normativos/README.md) |
| [Lead qualification](https://demo-lead.dbctech.tech) | Through the interactive API page, send messages as a prospect: the agent asks only for what is missing and never stores the conversation text. | [lead-qualifier-agent](lead-qualifier-agent/README.md) |
| [Legacy reconciliation](https://demo-rpa.dbctech.tech) | Through the interactive API page, run a robot that compares records against a system without an API and flags differences. | [rpa-legacy-reconciliation](rpa-legacy-reconciliation/README.md) |

More public demos from the same work: [AI agents command center](https://agentes.dbctech.tech) (3D replay with synthetic data), [software security assessment](https://picket.dbctech.tech) (real anonymized report) and [AI Radar](https://radar.dbctech.tech) (daily curated AI news).

## Projects

| Project | In one sentence | View |
| --- | --- | --- |
| Instagram auto reply | Replies privately to comments containing a keyword. | [instagram-auto-reply](instagram-auto-reply/README.md) |
| Legacy reconciliation | Compares payroll contributions with a system without an API and highlights differences for review. | [rpa-legacy-reconciliation](rpa-legacy-reconciliation/README.md) |
| Court monitor | Tracks DJEN (Brazil's national electronic court gazette, managed by CNJ, the National Council of Justice) publications and PJe (electronic court proceedings) activity at TJDFT (the Federal District and Territories court) by case number, with idempotent state, failure alerts and auditing, without searching for people. | [judicial-monitor](judicial-monitor/README.md) |
| Auto parts store assistant | Triages messages and pauses the bot when a person takes over. | [whatsapp-ai-agent](whatsapp-ai-agent/README.md) |
| Lead qualification | Extracts initial information from messages and prepares a summary for review by a lawyer. | [lead-qualifier-agent](lead-qualifier-agent/README.md) |
| Classification cascade | Spark ML handles confident classifications and sends only the rest to an LLM, with accuracy and cost measured in the original project. | [spark-ai-cascade](spark-ai-cascade/README.md) |
| LLM router | Tries another provider when a response encounters a temporary failure. | [llm-router](llm-router/README.md) |
| RPA collectors | Collects public data and detects changes without duplicating records. | [rpa-collectors](rpa-collectors/README.md) |
| AI radar | Collects and summarizes unseen news from public sources. | [ai-radar](ai-radar/README.md) |
| Regulations RAG | Answers questions in Portuguese about LC 108/2001 and LC 109/2001, Brazilian complementary laws on pension funds, citing the article and declining when no supporting text is found. | [rag-normativos](rag-normativos/README.md) |
| Management zones | Identifies vegetation differences and suggests soil sampling points. | [soil-management-zones](soil-management-zones/README.md) |


## Court and Public Data Integrations

| Source | What is queried | How | Where |
| --- | --- | --- | --- |
| DataJud (CNJ case metadata) | Case class, subjects, court division and activity by case number (no decision text or parties) | Public API with a key published by CNJ | judicial-monitor |
| DJEN / Comunica (CNJ) | Published communications and notices | Public API | judicial-monitor |
| PJe TJDFT (public search, trial and appellate levels) | Case details and activity | Public REST API, no login | judicial-monitor |
| e-SAJ TJSP (São Paulo state court) | Full case documents in PDF | Public case search endpoint | Validated in a separate personal project, outside this repo |
| STF portal (Brazil's Supreme Federal Court) | Case activity and documents by proceeding | Portal collection (incomplete TLS chain handled without disabling verification) | Validated in a separate personal project, outside this repo |
| TST case law (Brazil's Superior Labor Court) | Decision summaries and full text | Portal text search API | Validated in a separate personal project, outside this repo |
| Câmara and Senado (Brazil's lower house and Senate, open data) | Legislative progress and full bill text | Open data APIs | Validated in a separate personal project, outside this repo |
| CNPJ (Brazilian company register, Receita Federal, the federal revenue service, open data) | Company registration data, 28.4 million records | Bulk download and Spark | spark-ai-cascade (original project results) |
| eproc (TRF4, a federal regional court, and state courts) | Full text | Blocked by a bot challenge (Cloudflare Turnstile); metadata through DataJud and DJEN | Documented limitation: no bypass attempted |

All integrations use public endpoints, without a lawyer's login or digital certificate, and query by case number, never by person.

## AI Governance by Project

| Project | Risk level (low/medium/high, self-assessed) | Human decision point | Data sent to an external LLM | Logging/auditing |
| --- | --- | --- | --- | --- |
| [rpa-legacy-reconciliation](rpa-legacy-reconciliation/README.md) | Medium | Reviewing differences and corrections; the bot only reads | No LLM | JSONL events, report and screenshot on failure |
| [judicial-monitor](judicial-monitor/README.md) | Medium | Monitoring cases and taking action | No LLM | Audit log and idempotent state |
| [whatsapp-ai-agent](whatsapp-ai-agent/README.md) | Medium | A person takes over customer service | Customer message with personal data masked | Decisions in JSONL; state in SQLite |
| [lead-qualifier-agent](lead-qualifier-agent/README.md) | High | Legal decisions by a lawyer | One lead message per call and missing fields; history reprocessed individually | Summary returned to the integrator; API does not persist data |
| [spark-ai-cascade](spark-ai-cascade/README.md) | Medium | Using classification results | In the replica, synthetic data from low-confidence cases | Accuracy and cost metrics in the original project |
| [llm-router](llm-router/README.md) | Medium | Using the response and configuring providers | User-supplied prompt | Provider and latency in the response; no persistent audit log |
| [rpa-collectors](rpa-collectors/README.md) | Low | Using collected data | No LLM | Records and hashes in SQLite; counts per run |
| [ai-radar](ai-radar/README.md) | Low | Reading and using the digest | Public news title and description | Digest, link state and failure alert |
| [rag-normativos](rag-normativos/README.md) | Low | Interpretation and official answers remain with the responsible team | None by default (local LLM); public legal passages if configured | Question, retrieved articles and grounded flag in JSONL |
| [soil-management-zones](soil-management-zones/README.md) | Medium | Choosing and analyzing soil samples | No LLM | Maps, points and summary of scenes used |

Classification is inspired by public policies on AI use (risk, human oversight, inventory); it is a self-assessment, not a certification.

## Requirements

| Requirement | Where to look |
| --- | --- |
| Automation and RPA | [rpa-legacy-reconciliation](rpa-legacy-reconciliation/README.md), [rpa-collectors](rpa-collectors/README.md), [judicial-monitor](judicial-monitor/README.md) |
| APIs and integration | [instagram-auto-reply](instagram-auto-reply/README.md), [judicial-monitor](judicial-monitor/README.md), [whatsapp-ai-agent](whatsapp-ai-agent/README.md), [lead-qualifier-agent](lead-qualifier-agent/README.md) |
| Practical AI | Structured extraction in [lead-qualifier-agent](lead-qualifier-agent/README.md), [spark-ai-cascade](spark-ai-cascade/README.md), [llm-router](llm-router/README.md), [whatsapp-ai-agent](whatsapp-ai-agent/README.md) |
| Architecture and databases | [spark-ai-cascade](spark-ai-cascade/README.md), [rpa-collectors](rpa-collectors/README.md), [whatsapp-ai-agent](whatsapp-ai-agent/README.md) |
| Good practices and avoiding over-engineering | [spark-ai-cascade](spark-ai-cascade/README.md): LLM only where worthwhile; [llm-router](llm-router/README.md) |
| Monitoring and improvement | JSONL auditing in [whatsapp-ai-agent](whatsapp-ai-agent/README.md), [rpa-legacy-reconciliation](rpa-legacy-reconciliation/README.md) and [judicial-monitor](judicial-monitor/README.md); failure alerts in [ai-radar](ai-radar/README.md) and [judicial-monitor](judicial-monitor/README.md) |

## Principles

- Human oversight wherever decisions are involved, with handoff for review.
- Fallback and resilience against provider and delivery failures.
- Idempotent collection, with record identification and change detection.
- Fictitious or public data, with no real personal data.

```mermaid
flowchart LR
    A[Data input] --> B[Automation and bots]
    B --> C[AI with guardrails]
    C --> D[Human]
    D --> E[Systems and delivery]
```

## How to run

In each project, run `uv sync` and `uv run pytest -q`. See its README to run features and configure integrations.

## How to regenerate the images

From the root, run `uv run --with rich --with playwright python scripts/make_screenshots.py`; if needed, install the browser with `uv run --with playwright playwright install chromium`. The Swagger page uses resources loaded from the internet. For the legacy system screen, run `uv run python scripts/make_screenshot.py` inside `rpa-legacy-reconciliation/`, with the `pt_BR.UTF-8` locale installed on the system.

## About

AI Engineer with a data engineering background, focused on process automation. Based in Brazil (UTC-3), available for remote work.

Simplified, rewritten replicas of real projects in production. No client code, data or names were reused.
