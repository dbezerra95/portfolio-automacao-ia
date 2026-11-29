# Company Classification with Spark and AI

**English** | [Português](README.pt-BR.md)

> A company classification cascade that selectively queries an LLM for lower-confidence cases.

**What this project demonstrates**

- The original project processed 28.4 million companies from open CNPJ (Brazilian company registration) data published by Receita Federal (Brazil's federal revenue service), using Spark on a desktop.
- On the original test set, the Dummy baseline reached 23.8% and C2 (Spark ML) reached 71.7%.
- On the 2,996-case subset compared with an LLM, the zero-shot LLM reached 54.9%, C2 reached 59.8%, and the LLM with context (C2 top 3 + examples) reached 63.9%.
- Routing to the LLM occurs only below 0.8 confidence.

An 80/10/10 split uses a hash of the base CNPJ identifier, with the threshold calibrated on a separate split.

## Demo

![Cascade table on synthetic data](docs/cascata.en.svg)

In this replica, the LLM stage is simulated; the actual LLM improvement was measured in the original project. The simulator returns the first candidate, so it provides no accuracy improvement over C2. Spark in this replica runs locally on synthetic data to demonstrate the pipeline, rather than the original project's scale.

## How it works

```mermaid
flowchart LR
    A[Fictitious names] --> B[C0: keywords]
    B --> C[C1/C2: Spark model]
    C --> D{Confidence below 0.8?}
    D -->|Yes| E[C3: LLM with candidates and examples]
    D -->|No| F[Result and metrics]
    E --> F
```

Spark computes confidence, routing and metrics. Only routed rows are collected for provider queries. C3 accuracy considers only those rows; final cascade accuracy considers the entire test set.

<details>
<summary>Technical details: stack, setup and tests</summary>

- Python, PySpark ML, Rich and pytest. Java 17 must be available on PATH or in `JAVA_HOME`.
- Run `uv run spark-cascade --rows 2000 --threshold 0.8` and `uv run pytest -q`.
- To generate the image: `uv run spark-cascade --rows 2000 --threshold 0.8 --svg docs/cascata.svg`.
- The default provider is simulated. Optionally, set `OPENAI_BASE_URL`, `OPENAI_MODEL` and `OPENAI_API_KEY` as shown in `.env.example` and use `--provider openai`.
- The replica uses two-fold cross-validation on the training set and evaluation on a separate test set, with TF-IDF and multinomial logistic regression.
</details>
