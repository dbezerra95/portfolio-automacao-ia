# RAG for Brazilian Pension Regulations

**English** | [Português](README.pt-BR.md)
> Answers questions in Portuguese about Brazilian pension-fund law, LC 108/2001 and LC 109/2001 (complementary laws), citing the source article and declining when no supporting text is found.

**What this project demonstrates**
- Article-level retrieval over official text downloaded from planalto.gov.br, with law and article metadata.
- Verifiable guardrails: declines without calling the LLM when retrieval finds nothing relevant, and rejects answers citing articles that were not retrieved.
- Offline demo mode by default, optional local Ollama, with a FastAPI API and an n8n flow that forwards unsupported questions to the responsible team.

## Demo
Real questions with local Ollama (`qwen2.5:7b` for answers, `bge-m3` for embeddings), on November 17, 2026. Questions and model answer summaries remain in Portuguese:

| Question | Model answer (summary) | Verified citation | `grounded` |
| --- | --- | --- | --- |
| O participante pode levar o dinheiro acumulado para outro plano? | Sim, por portabilidade, que não caracteriza resgate | LC 109/2001, Art. 27 | `true` |
| Em quanto tempo prescreve o direito a receber benefícios não pagos? | Cinco anos, ressalvados menores dependentes, incapazes e ausentes | LC 109/2001, Art. 75 | `true` |
| Qual a capital da França? | Declined without calling the model | none | `false` |

Full CLI output for one question:

```text
$ uv run rag-normativos ask "Em quanto tempo prescreve o direito a receber benefícios não pagos?"
De acordo com o Art. 75 da LC 109/2001, o direito a receber benefícios não pagos
prescreve em cinco anos, ressalvados os direitos dos menores dependentes,
incapazes ou ausentes, conforme regulamentado pelo Código Civil.

- LC 109/2001, Art. 75: Art. 75. Sem prejuízo do benefício, prescreve em cinco
  anos o direito às prestações não pagas nem reclamadas na época própria, ...
grounded: true
```

The same flow through n8n (imported and tested in n8n 2.48.4), via `POST /webhook/pergunta-normativos`:

```json
{"status": "answered",
 "answer": "De acordo com o Art. 75 da LC 109/2001, ...",
 "citations": [{"norma": "LC 109/2001", "artigo": "Art. 75", "trecho": "..."}]}
{"status": "forwarded", "answer": "Sua pergunta foi encaminhada para a área responsável."}
```

When auditing is enabled, each call writes one line to the audit log:

```json
{"question": "Qual a capital da França?", "retrieved": [], "grounded": false}
```

## How it works
```mermaid
flowchart LR
    A[planalto.gov.br] --> B[fetch_corpus.py]
    B --> C[data/ clean text]
    C --> D[Article chunks]
    D --> E[BM25 or embedding index]
    Q[Question] --> E
    E --> F{Best passage above threshold?}
    F -- no --> R[Decline, grounded false]
    F -- yes --> G[Local OpenAI-compatible LLM]
    G --> H{Were cited articles retrieved?}
    H -- no --> R
    H -- yes --> S[Answer and citations, grounded true]
    S --> L[JSONL audit log]
    R --> L
    S --> N[n8n]
    R --> N
    N --> P[Answer or forward to responsible team]
```
- The consolidated text of both laws is downloaded from Planalto (the Brazilian presidency's official website) by `scripts/fetch_corpus.py` and versioned as clean text in `data/` (legal text is in the public domain under Lei 9.610/1998, art. 8º, IV).
- Each article, including paragraphs and clauses, becomes a chunk with `norma` and `artigo`. Vetoed articles are excluded.
- Questions are searched using BM25 (default, no model) or embeddings; only if the best passage meets the threshold is the question sent to the model.
- n8n receives the question through a webhook, calls `POST /ask` and returns the cited answer or a notice that the question was forwarded to the responsible team.

## Design decisions
- A custom BM25 implementation with no dependency: deterministic and testable offline. Scores are normalized by the maximum a passage could achieve for that question, and terms outside the laws' vocabulary count against the score, making the threshold (0.18, adjustable through `MIN_SCORE`) comparable across questions.
- Known lexical retrieval limitation, measured with a real model: paraphrased questions lose score. "Em quanto tempo prescreve o direito a receber benefícios não pagos?" ranked Art. 75 first with 0.179 and was declined at the 0.18 threshold; "capital da França" scored 0.148. The margin is too narrow for real use, so BM25 remains a dependency-free mode for tests and CI.
- Embeddings (`index --embeddings`, OpenAI-compatible `/embeddings` endpoint) with the multilingual `bge-m3`: questions about the laws scored between 0.57 and 0.70, while out-of-scope questions scored between 0.25 and 0.40, hence the default 0.5 threshold. `nomic-embed-text` was rejected: it scored "capital da França" at 0.61, above actual questions about the laws.
- A local model by default (`http://localhost:11434/v1`) keeps everything on the machine. Pointing `LLM_BASE_URL` at an external provider sends public legal passages, never personal data.
- Citations are checked after generation: every `Art. N` in the answer must be among the retrieved passages. Ranges ("Arts. 12 a 17", using "a", "ao", "até" or a hyphen) are expanded and every article in the range must have been retrieved. When the answer names the law ("LC 109/2001", "LC nº 109", "Lei Complementar 109", "Lei 109"), the law and article pair must match a retrieved passage, and only those passages appear in citations. Without a named law, only the number is checked.
- An explicit reference to any other law or legal instrument (Constituição, CF, Decreto, Resolução, Lei or LC with another number, meaning the Constitution, decrees, resolutions or other laws) rejects the answer, because the corpus contains only LC 108/2001 and LC 109/2001. An answer without any citation is also treated as unsupported because it cannot be verified.
- If the model is unavailable, the API returns `grounded: false` instead of an error, allowing the n8n flow to forward the question to a person.
- JSONL auditing records the question, retrieved articles and `grounded`. Interpretation and official answers remain with the responsible team; this tool only locates the text.
- Retrieval evaluation in tests: 8 questions, with the expected article (extracted from text in `data/`) among the top 3 results.

## Run with Docker (demo mode)

```bash
docker compose up -d --build
```

The API listens at `http://127.0.0.1:8101` (loopback only). `GET /healthz` is exempt from limits. The image includes `data/` and builds one BM25 index per process, ignoring saved vectors in demo mode.

`LLM_ENABLED=false` is the default: deterministic answers extract the first retrieved article, with a demo label and verified citations, without LLM or embedding calls. Out-of-corpus questions keep the existing refusal. Responses include `X-Demo-Mode: 1`. Set `LLM_ENABLED=true` and configure the existing provider variables to enable model calls; compose contains no secrets.

**LLM spend cap (llm-budget).** With `LLM_ENABLED=true`, every model call goes through [llm-budget](../llm-budget/README.md): the worst case is reserved before the request and the reported usage is settled after it. The cap is persistent (SQLite on the `llm-budget` volume, monthly cycle in America/Sao_Paulo) and survives restarts. If the cap would be exceeded, or the budget is unavailable (missing price, unreadable DB), the API answers 503 with a clear message and the model is not called. Scope `demo-rag`, default cap US$ 15/month (`LLM_BUDGET_USD`); the two public demos add up to US$ 25 (rag-normativos 15 + lead-qualifier-agent 10), each with its own scope and DB so one demo cannot drain the other. Prices are required: `LLM_PRICE_INPUT_PER_MTOK`, `LLM_PRICE_OUTPUT_PER_MTOK` and `EMBED_PRICE_PER_MTOK` (query and index embeddings are metered too). Alerts at 50% and 80%: `LLM_BUDGET_ALERT_CMD`. The in-memory limits below only cap request volume.

Compose sets `AUDIT_LOG: ""` to disable visitor-question logging and runs one non-root worker with a read-only filesystem. Limits are in memory and reset on restart:

| Variable | Default | Meaning |
| --- | --- | --- |
| `RATE_PER_MIN` | `20` | Requests per IP in a sliding 60-second window (429 with `Retry-After`) |
| `DAILY_CAP` | `500` | Global requests per calendar day in America/Sao_Paulo (503) |
| `MAX_BODY_BYTES` | `8192` | Maximum request body size (413) |
| `REQUEST_TIMEOUT_S` | `20` | Response timeout in seconds (504) |

Questions must contain 3–500 characters (422 otherwise). `TRUSTED_PROXY=1` in compose uses the last `X-Forwarded-For` value appended by the local proxy (Caddy); without this setting, only the socket IP is used. Uvicorn's automatic proxy-header handling is disabled in the image so the app controls this rule.

<details>
<summary>Technical details: stack, setup and tests</summary>

Stack: Python 3.12, FastAPI, Uvicorn, HTTPX, Pydantic v2, pytest and uv.

```bash
uv sync
cp .env.example .env
# Export the desired variables; model calls require LLM_ENABLED=true.
export LLM_ENABLED=true  # optional: use Ollama at localhost:11434
uv run python scripts/fetch_corpus.py   # optional: refreshes data/ from Planalto
uv run rag-normativos index --embeddings   # recommended (bge-m3); without the flag, uses BM25
uv run rag-normativos ask "Qual o mandato dos membros do conselho deliberativo?"
uv run uvicorn rag_normativos.api:app
```

Example request:
```bash
curl -X POST localhost:8000/ask -H 'content-type: application/json' \
  -d '{"question": "Qual o mandato dos membros do conselho deliberativo?"}'
```
The response contains `answer`, `citations` (`norma`, `artigo`, `trecho`) and `grounded`.

The `n8n/workflow.json` flow is an export to import into n8n: a Webhook (POST) calls `/ask`, an IF checks `grounded`, and two Respond to Webhook nodes return the answer or forwarding notice. Adjust the HTTP Request node URL to the API address.

Tests:
```bash
uv run pytest -q
```
Tests use the local corpus, a mock LLM and a simulated HTTP transport, with no network access. Corpus fetching does not run during tests.

Variables in `.env.example`: `LLM_ENABLED`, `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY` (optional with Ollama), `EMBED_MODEL`, `MIN_SCORE`, `AUDIT_LOG` and the llm-budget variables (`LLM_BUDGET_*`, `LLM_PRICE_*`, `LLM_MAX_OUTPUT_TOKENS`, `EMBED_PRICE_PER_MTOK`).
</details>
