# Simples Tax Engine

**English** | [Português](README.pt-BR.md)
> Gives a small Brazilian company its own view of the taxes it pays: recomputes every monthly guide to the cent, explains the factor R that decides the tax bracket, and projects the year with new contracts.

**What this project demonstrates**
- Reproduces the monthly Simples Nacional tax guide (DAS) to the cent, including the per-tribute rounding the official calculation uses.
- Reverse-engineers how an accounting firm calibrates the owner's salary (pro-labore) to keep the factor R at exactly 28%, and flags months that fall below it.
- Projects revenue scenarios (monthly or annual contracts, foreign currency, export exemptions) down to the owner's net income after company and personal taxes.
- Queries the Brazilian tax authority's open tax-reform tables offline (tax classification codes, service codes and their legal basis).

## Demo
![Tax dashboard with synthetic data](docs/dashboard.png)

Synthetic data for a fictional company (`make_sample.py`). The factor R card warns that the last two months fall below 28%, which would move the company from Annex III (6%) to Annex V (15.5%); the panel shows both outcomes side by side.

```text
$ uv run python -m tax_engine.scenario --start 2027-01 --months 12 --contract "client_pt:EUR:4500:2027-01:12" --fx EUR=6.20
...
Total: faturamento R$ 459.004,80 · DAS R$ 22.919,89 · INSS R$ 11.187,72 · IR pro-labore R$ 21.362,03 · liquido R$ 403.535,16 · carga 12.08%
Sai da faixa 1 em 2027-03 (RBT12 > R$ 180 mil).
```

## How it works
```mermaid
flowchart LR
    A[Ledger: revenue, pro-labore, paid guides] --> B[Engine: RBT12, factor R, bracket, DAS per tribute]
    B --> C[Dashboard: calculated vs paid, alerts]
    B --> D[Scenarios: contracts, FX, taxes, net]
    E[Receita Federal reform tables] --> F[Offline queries: classification and legal basis]
```
- **RBT12** (revenue of the previous 12 months) picks the bracket; the start-of-activity rule annualizes the first months.
- **Factor R** (payroll over revenue, 12 months) picks Annex III (>= 28%) or Annex V. The engine has both the legal formula and the accounting firm's trailing-sum rule, recovered from nine guides that landed on exactly 28.00%.
- **DAS** is split per tribute (IRPJ, CSLL, COFINS, PIS, CPP, ISS) and each part is rounded before summing; export revenue drops ISS, PIS and COFINS.
- **Scenarios** set the pro-labore each month by the 28% rule and add personal taxes: 2026 income-tax table with the R$ 5,000 exemption and reducer, INSS ceiling, and the 10% withholding on dividends above R$ 50,000/month (Law 15,270/2025).

## Design decisions
- The paid guide is the source of truth: when the engine disagrees with a real guide, the fix comes with a regression test, never with a tweaked number.
- `Decimal` everywhere; no floats in money.
- Rules not yet confirmed in the primary source are labelled as such instead of being stated.
- Private data stays out of the repository; this replica ships only synthetic data. The original runs on real guides and invoices.
- Anything fiscal that acts on the world (issuing an invoice, paying a guide) stays with a person; the tool only calculates and checks.

<details>
<summary>Technical details: stack, setup and tests</summary>

Stack: Python 3.12 standard library only (Decimal, sqlite3, string.Template); pytest.

```bash
uv sync
uv run python make_sample.py                     # synthetic ledger in data/
uv run python -m tax_engine.dashboard --open     # HTML dashboard in out/
uv run python -m tax_engine.scenario --start 2027-01 --months 12 --contract "client:EUR:4500:2027-01:12" --fx EUR=6.20
uv run pytest -q
```

Optional, the Receita Federal reform tables (MIT):
```bash
git clone https://github.com/ReceitaFederal/calculadora-rtc-regime-regular vendor/calculadora-rtc-regime-regular
uv run python -m tax_engine.rtc build
uv run python -m tax_engine.rtc cclass 410004    # Exportações de bens e serviços · LC 214/2025, art. 8
```

Not covered: brackets 5 and 6 (ISS cap), the annual minimum income tax above R$ 600,000/year, company expenses.
</details>
