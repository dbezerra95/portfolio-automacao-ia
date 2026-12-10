# Applied AI and Automation Portfolio

**English** | [Português](README.pt-BR.md)

![CI](https://github.com/dbezerra95/portfolio-automacao-ia/actions/workflows/ci.yml/badge.svg)

Production-style automation and AI systems, rebuilt as tested replicas of real projects. Each one solves a concrete operational problem, keeps a human in charge of decisions and runs with guardrails on cost, data and failure.

## At a glance

- **12 packages**, each with its own test suite, run on every change by CI.
- **4 public demos** you can try now, no sign-up.
- **AI only where it pays off:** one pipeline sends just the low-confidence cases to an LLM; four projects use no LLM at all.
- **Hard cost control:** model calls in the public demos go through a monthly USD cap that fails closed.
- **No client code, data or names:** synthetic or public data only.

## Try it in two minutes

| Demo | What you can do | Code |
| --- | --- | --- |
| [Soil management zones](https://demo-agro.dbctech.tech) | Pick a real center pivot or draw a field: get management zones from 3 seasons of satellite imagery, composite soil sampling points and a 2-page field guide (PDF, GeoJSON, KML, shapefile). | [soil-management-zones](soil-management-zones/README.md) |
| [Regulations RAG](https://demo-rag.dbctech.tech) | Through the interactive API page, ask about Brazilian pension fund law: the answer cites the article, or declines when no supporting text exists. | [rag-normativos](rag-normativos/README.md) |
| [Lead qualification](https://demo-lead.dbctech.tech) | Through the interactive API page, send messages as a prospect: the agent asks only for what is missing and never stores the conversation text. | [lead-qualifier-agent](lead-qualifier-agent/README.md) |
| [Legacy reconciliation](https://demo-rpa.dbctech.tech) | Through the interactive API page, run a robot that compares records against a system without an API and flags differences. | [rpa-legacy-reconciliation](rpa-legacy-reconciliation/README.md) |

Related showcases from the same work: [AI agents command center](https://agentes.dbctech.tech) (3D replay with synthetic data), [software security assessment](https://picket.dbctech.tech) (real anonymized report) and [AI Radar](https://radar.dbctech.tech) (daily curated AI news).

## Highlights

**Classification at scale, LLM only where needed** ([spark-ai-cascade](spark-ai-cascade/README.md))
The original project classified 28.4 million company records with Spark on a desktop. A Spark ML model resolves the confident cases and only the rest goes to an LLM. Measured on the original test set: baseline 23.8%, Spark ML 71.7%; on the subset compared with an LLM, zero-shot LLM 54.9%, Spark ML 59.8%, LLM with Spark context 63.9%.

**Satellite-based soil sampling with an honest method** ([soil-management-zones](soil-management-zones/README.md))
Zones must persist across seasons, uniform fields get a single composite sample instead of an artificial split, and every run produces an auditable summary of the scenes used. Live with three real pivots.

**Agents that cannot overspend or leak** ([lead-qualifier-agent](lead-qualifier-agent/README.md), [llm-budget](llm-budget/README.md))
Prompt-injection defense, schema-validated output, no persistence of conversation text, and a monthly USD cap enforced before each call.

**Automation without an API** ([rpa-legacy-reconciliation](rpa-legacy-reconciliation/README.md), [judicial-monitor](judicial-monitor/README.md))
Reads legacy screens and public court systems by case number, with idempotent state, failure alerts and an audit trail. The bot only reads; people decide.

## Project catalog

| Project | In one sentence | Code |
| --- | --- | --- |
| Instagram auto reply | Replies privately to comments containing a keyword. | [instagram-auto-reply](instagram-auto-reply/README.md) |
| Legacy reconciliation | Compares payroll contributions with a system without an API and highlights differences for review. | [rpa-legacy-reconciliation](rpa-legacy-reconciliation/README.md) |
| Court monitor | Tracks DJEN (Brazil's national electronic court gazette, managed by CNJ, the National Council of Justice) publications and PJe (electronic court proceedings) activity at TJDFT (the Federal District and Territories court) by case number, with idempotent state, failure alerts and auditing, without searching for people. | [judicial-monitor](judicial-monitor/README.md) |
| Auto parts store assistant | Triages messages and pauses the bot when a person takes over. | [whatsapp-ai-agent](whatsapp-ai-agent/README.md) |
| Lead qualification | Extracts initial information from messages and prepares a summary for review by a lawyer. | [lead-qualifier-agent](lead-qualifier-agent/README.md) |
| Classification cascade | Spark ML handles confident classifications and sends only the rest to an LLM, with accuracy and cost measured in the original project. | [spark-ai-cascade](spark-ai-cascade/README.md) |
| LLM router | Tries another provider when a response encounters a temporary failure. | [llm-router](llm-router/README.md) |
| Tax engine | Recomputes a small company's monthly tax guide to the cent, flags the factor R and projects the year with new contracts. | [simples-tax-engine](simples-tax-engine/README.md) |
| RPA collectors | Collects public data and detects changes without duplicating records. | [rpa-collectors](rpa-collectors/README.md) |
| AI radar | Collects and summarizes unseen news from public sources. | [ai-radar](ai-radar/README.md) |
| Regulations RAG | Answers questions in Portuguese about LC 108/2001 and LC 109/2001, Brazilian complementary laws on pension funds, citing the article and declining when no supporting text is found. | [rag-normativos](rag-normativos/README.md) |
| Management zones | Identifies vegetation differences and suggests soil sampling points. | [soil-management-zones](soil-management-zones/README.md) |
| LLM budget guard | Reserves the worst-case cost before each model call and settles the real cost after, with a hard monthly cap in USD that survives restarts. | [llm-budget](llm-budget/README.md) |

## Engineering standards

- **Tests and CI** on every package; fixes ship with a regression test.
- **Human oversight** at every decision point, with handoff for review.
- **Resilience:** provider fallback, timeouts, queues and rate limits on public demos.
- **Idempotent data collection** with change detection, no duplicates.
- **Data protection:** only the minimum reaches a model; personal data is masked in customer service flows and conversation text is never stored in lead qualification.

<details>
<summary><b>Public data and court integrations</b></summary>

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

</details>

<details>
<summary><b>AI governance by project</b> (risk, human decision point, data sent to a model, auditing)</summary>

| Project | Risk level (low/medium/high, self-assessed) | Human decision point | Data sent to an external LLM | Logging/auditing |
| --- | --- | --- | --- | --- |
| [rpa-legacy-reconciliation](rpa-legacy-reconciliation/README.md) | Medium | Reviewing differences and corrections; the bot only reads | No LLM | JSONL events, report and screenshot on failure |
| [judicial-monitor](judicial-monitor/README.md) | Medium | Monitoring cases and taking action | No LLM | Audit log and idempotent state |
| [whatsapp-ai-agent](whatsapp-ai-agent/README.md) | Medium | A person takes over customer service | Customer message with personal data masked | Decisions in JSONL; state in SQLite |
| [lead-qualifier-agent](lead-qualifier-agent/README.md) | High | Legal decisions by a lawyer | One lead message per call and missing fields; history reprocessed individually | Summary returned to the integrator; API does not persist data |
| [spark-ai-cascade](spark-ai-cascade/README.md) | Medium | Using classification results | In the replica, synthetic data from low-confidence cases | Accuracy and cost metrics in the original project |
| [llm-router](llm-router/README.md) | Medium | Using the response and configuring providers | User-supplied prompt | Provider and latency in the response; no persistent audit log |
| [simples-tax-engine](simples-tax-engine/README.md) | Low | Paying guides and issuing invoices stay with a person; the tool only calculates | No LLM | Calculated vs paid per month in the dashboard |
| [rpa-collectors](rpa-collectors/README.md) | Low | Using collected data | No LLM | Records and hashes in SQLite; counts per run |
| [ai-radar](ai-radar/README.md) | Low | Reading and using the digest | Public news title and description | Digest, link state and failure alert |
| [rag-normativos](rag-normativos/README.md) | Low | Interpretation and official answers remain with the responsible team | None by default (local LLM); public legal passages if configured | Question, retrieved articles and grounded flag in JSONL |
| [soil-management-zones](soil-management-zones/README.md) | Medium | Choosing and analyzing soil samples | No LLM | Maps, points and summary of scenes used |

Classification is inspired by public policies on AI use (risk, human oversight, inventory); it is a self-assessment, not a certification.

</details>

## Run locally

In any package: `uv sync` then `uv run pytest -q`. Each package README explains its features and configuration. To regenerate the screenshots, see `scripts/make_screenshots.py`.

## About

Built by [Daniel Bezerra](https://github.com/dbezerra95), AI engineer with a data engineering backbone, focused on process automation. Based in Brazil (UTC-3), working remotely. Case studies at [portfolio.dbctech.com.br](https://portfolio.dbctech.com.br).
