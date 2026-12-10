"""Revenue scenarios: project the next months with new contracts and see taxes, factor R and net.

Usage:
  python -m tax_engine.scenario --start 2027-01 --months 12 \
      --contract "client_pt:EUR:4500:2027-01:12" --contract "acme:BRL:2000:2027-03:6:domestic" \
      [--base 9500] [--fx EUR=6.18] [--annual client_pt] [--json]

Contract = client:currency:amount_per_month:first_month:n_months[:domestic|export]
(foreign currency defaults to export, BRL to domestic). --annual <client> bills 10 months upfront
in the first month and covers 12 (contract clause 5.3: 2 months bonus).
History (revenue, pro-labore) comes from the ledger (default: data/sample_ledger.json, synthetic). Assumptions, stated in every output:
- the recurring base (current clients) repeats every month;
- pro-labore follows the contabilidade rule: each month it is set so that the plain 12-month sums
  (ending in that month) give 28% (never below the minimum wage floor given by --prolabore-min);
- annex III while that holds; INSS on pro-labore = 11% up to the ceiling; IRRF 2026 table on pro-labore;
- all profit after DAS and pro-labore distributed in the month (10% IRRF on the total above R$ 50k).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import urllib.request
from dataclasses import asdict, dataclass
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal as D
from pathlib import Path

from . import engine as e

ROOT = Path(__file__).resolve().parents[1]
CENT = D("0.01")
INSS_RATE = D("0.11")
INSS_CAP = D("932.31")

# Monthly IRRF table 2026 (Receita, in force since 01/01/2026; checked 10/12/2026 at
# calculadoracontabil.com.br/blog/tabela-irpf-2026-isencao-5-mil-calculo and gov.br/fazenda news of 07/01/2026)
IRRF_TABLE = [(D("2428.80"), D("0"), D("0")), (D("2826.65"), D("0.075"), D("182.16")),
              (D("3751.05"), D("0.15"), D("394.16")), (D("4664.68"), D("0.225"), D("675.49")),
              (None, D("0.275"), D("908.73"))]
IRRF_SIMPLIFIED = D("607.20")          # simplified monthly discount, used when larger than INSS
IRRF_EXEMPT_UP_TO = D("5000.00")       # Lei 15.270/2025: tax zeroed up to R$ 5,000
IRRF_REDUCER_UP_TO = D("7350.00")      # reduction = 978.62 - 0.133145 x income, between 5,000.01 and 7,350
# Dividends (Lei 15.270/2025): over R$ 50,000 from one company to one person in a month,
# 10% withheld on the TOTAL amount, not just the excess.
DIVIDEND_LIMIT = D("50000")
DIVIDEND_RATE = D("0.10")


def irrf_prolabore(gross: D, inss: D) -> D:
    """Monthly income tax withheld on pro-labore (2026 rules)."""
    if gross <= IRRF_EXEMPT_UP_TO:
        return D(0)
    base = gross - max(inss, IRRF_SIMPLIFIED)
    tax = D(0)
    for limit, rate, deduct in IRRF_TABLE:
        if limit is None or base <= limit:
            tax = base * rate - deduct
            break
    if gross <= IRRF_REDUCER_UP_TO:
        tax -= D("978.62") - D("0.133145") * gross
    return max(tax, D(0)).quantize(CENT, ROUND_HALF_UP)


def irrf_dividends(amount: D) -> D:
    return (amount * DIVIDEND_RATE).quantize(CENT, ROUND_HALF_UP) if amount > DIVIDEND_LIMIT else D(0)  # 11% capped at the INSS ceiling (accounting firm pro-labore screen, 2026)
LIMIT_FIRST_BRACKET = D("180000")


class ScenarioError(ValueError):
    pass


@dataclass
class Contract:
    client: str
    currency: str
    amount: D
    start: str
    months: int
    kind: str  # domestic | export
    annual: bool = False


def parse_contract(raw: str) -> Contract:
    parts = raw.split(":")
    if len(parts) not in (5, 6):
        raise ScenarioError(f"contrato no formato cliente:moeda:valor:AAAA-MM:meses[:domestic|export]: {raw!r}")
    client, cur, amount, start, months = parts[:5]
    cur = cur.upper()
    kind = parts[5] if len(parts) == 6 else ("domestic" if cur == "BRL" else "export")
    if kind not in ("domestic", "export"):
        raise ScenarioError(f"tipo invalido: {kind}")
    dt.date.fromisoformat(start + "-01")
    return Contract(client, cur, D(amount), start, int(months), kind)


def add_months(month: str, n: int) -> str:
    y, m = map(int, month.split("-"))
    m += n
    y += (m - 1) // 12
    m = (m - 1) % 12 + 1
    return f"{y:04d}-{m:02d}"


def contract_billing(c: Contract) -> dict[str, D]:
    """Amount billed per month, in the contract currency."""
    if c.annual:
        out = {}
        for k in range(0, c.months, 12):
            out[add_months(c.start, k)] = c.amount * 10   # 12 months for the price of 10
        return out
    return {add_months(c.start, k): c.amount for k in range(c.months)}


@dataclass
class MonthResult:
    month: str
    domestic: D
    export: D
    rbt12: D
    bracket: int
    rate: D
    das: D
    prolabore: D
    inss: D
    factor_r: D | None
    net: D                 # after DAS, INSS, IRRF on pro-labore and on dividends
    irrf: D = D(0)         # on pro-labore
    dividends: D = D(0)    # profit left after DAS and pro-labore, assumed distributed in the month
    irrf_dividends: D = D(0)

    @property
    def revenue(self) -> D:
        return self.domestic + self.export


def rule_prolabore(rev: dict[str, D], pl: dict[str, D], month: str, floor: D) -> D:
    """Pro-labore contabilidade would set for `month`: plain 12-month sums ending in `month` hit 28%.
    Rounded UP to the cent so the ratio never lands a hair below the threshold."""
    window = [add_months(month, -i) for i in range(12)]
    needed = e.FACTOR_R_THRESHOLD * sum((rev.get(x, D(0)) for x in window), D(0)) \
        - sum((pl.get(x, D(0)) for x in window if x != month), D(0))
    return max(needed, floor).quantize(CENT, ROUND_CEILING)


def fill_missing_prolabore(rev: dict[str, D], pl: dict[str, D], opening: str, until: str, floor: D) -> dict[str, D]:
    """History months with revenue but no pro-labore yet (e.g. the open month) get the rule value."""
    assumed = {}
    for m in sorted(k for k in rev if opening <= k < until and k not in pl):
        pl[m] = assumed[m] = rule_prolabore(rev, pl, m, floor)
    return assumed


def project(history_rev: dict[str, D], history_pl: dict[str, D], opening: str, start: str, n: int,
            base_domestic: D, contracts: list[Contract], fx: dict[str, D],
            prolabore_min: D = D("1621.00")) -> list[MonthResult]:
    rev = dict(history_rev)
    pl = dict(history_pl)
    fill_missing_prolabore(rev, pl, opening, start, prolabore_min)
    extra: dict[str, list[tuple[D, str]]] = {}
    for c in contracts:
        rate = D(1) if c.currency == "BRL" else fx.get(c.currency)
        if rate is None:
            raise ScenarioError(f"sem cambio para {c.currency} (use --fx {c.currency}=valor)")
        for m, amount in contract_billing(c).items():
            extra.setdefault(m, []).append(((amount * rate).quantize(CENT, ROUND_HALF_UP), c.kind))
    out = []
    for k in range(n):
        m = add_months(start, k)
        dom = base_domestic + sum((a for a, kind in extra.get(m, []) if kind == "domestic"), D(0))
        exp = sum((a for a, kind in extra.get(m, []) if kind == "export"), D(0))
        base = e.rbt12(rev, m, opening, current=dom + exp)
        r = e.factor_r_trailing(pl, rev, m)
        annex = "III" if r is None or r >= e.FACTOR_R_THRESHOLD else "V"
        das = e.das(annex, base, domestic=dom, export=exp)
        rev[m] = dom + exp
        pro = pl[m] = rule_prolabore(rev, pl, m, prolabore_min)
        inss = min((pro * INSS_RATE).quantize(CENT, ROUND_HALF_UP), INSS_CAP)
        ir = irrf_prolabore(pro, inss)
        div = max(dom + exp - das.total - pro, D(0))
        ir_div = irrf_dividends(div)
        out.append(MonthResult(m, dom, exp, base, e.bracket(annex, base) + 1, das.rate, das.total, pro, inss, r,
                               dom + exp - das.total - inss - ir - ir_div, ir, div, ir_div))
    return out


def summary(rows: list[MonthResult]) -> dict:
    total = sum((r.revenue for r in rows), D(0))
    das = sum((r.das for r in rows), D(0))
    inss = sum((r.inss for r in rows), D(0))
    irrf = sum((r.irrf for r in rows), D(0))
    irrf_div = sum((r.irrf_dividends for r in rows), D(0))
    cross = next((r.month for r in rows if r.rbt12 > LIMIT_FIRST_BRACKET), None)
    low_r = [r.month for r in rows if r.factor_r is not None and r.factor_r < e.FACTOR_R_THRESHOLD]
    taxes = das + inss + irrf + irrf_div
    return {"revenue": total, "das": das, "inss": inss, "irrf_prolabore": irrf, "irrf_dividends": irrf_div,
            "net": total - taxes, "effective_tax": taxes / total if total else D(0),
            "months_dividends_over_50k": [r.month for r in rows if r.irrf_dividends],
            "first_month_above_bracket_1": cross, "months_factor_r_below_28": low_r}


def fetch_fx(currencies: set[str]) -> dict[str, D]:
    pairs = ",".join(f"{c}-BRL" for c in sorted(currencies) if c != "BRL")
    if not pairs:
        return {}
    with urllib.request.urlopen(f"https://economia.awesomeapi.com.br/last/{pairs}", timeout=10) as r:
        data = json.load(r)
    return {k[:3]: D(v["bid"]) for k, v in data.items()}


def _brl(v: D) -> str:
    s = f"{v.quantize(CENT, ROUND_HALF_UP):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="tax_engine.scenario")
    ap.add_argument("--start", required=True); ap.add_argument("--months", type=int, default=12)
    ap.add_argument("--contract", action="append", default=[])
    ap.add_argument("--annual", action="append", default=[], help="cliente com pagamento anual (10x adiantado)")
    ap.add_argument("--base", help="faturamento nacional recorrente por mes (padrao: ultimo mes nacional do ledger)")
    ap.add_argument("--fx", action="append", default=[], help="MOEDA=cotacao (padrao: cotacao do dia)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--ledger", default=str(ROOT / "data" / "sample_ledger.json"))
    a = ap.parse_args(argv)
    try:
        ledger = json.loads(Path(a.ledger).read_text())
        months = ledger["months"]
        rev = {k: D(str(v["domestic"])) + D(str(v.get("export", 0))) for k, v in months.items()}
        pl = {k: D(str(v["prolabore"])) for k, v in months.items() if v.get("prolabore") is not None}
        pl.update({k: D(str(v)) for k, v in ledger.get("payroll_before_opening", {}).items()})
        base = D(a.base) if a.base else D(str(months[max(months)]["domestic"]))
        contracts = [parse_contract(x) for x in a.contract]
        for c in contracts:
            c.annual = c.client in a.annual
        fx = {k.upper(): D(v) for k, v in (x.split("=") for x in a.fx)}
        missing = {c.currency for c in contracts} - set(fx) - {"BRL"}
        if missing:
            fx.update(fetch_fx(missing))
        assumed = fill_missing_prolabore(rev, pl, ledger["opening"], a.start, D("1621.00"))
        rows = project(rev, pl, ledger["opening"], a.start, a.months, base, contracts, fx)
    except (ScenarioError, e.TaxError, KeyError) as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 2
    s = summary(rows)
    if a.json:
        print(json.dumps({"assumptions": {"base_domestic": str(base),
                                          "assumed_prolabore": {k: str(v) for k, v in assumed.items()}, "fx": {k: str(v) for k, v in fx.items()},
                                          "contracts": [{**asdict(c), "amount": str(c.amount)} for c in contracts]},
                          "months": [{**{k: str(v) if isinstance(v, D) else v for k, v in asdict(r).items()}} for r in rows],
                          "summary": {k: (str(v) if isinstance(v, D) else v) for k, v in s.items()}},
                         ensure_ascii=False, indent=1))
        return 0
    print(f"Base nacional recorrente: {_brl(base)}/mes · cambio: " + ", ".join(f"{k} {v}" for k, v in fx.items()))
    for m, v in assumed.items():
        print(f"Suposto: pro-labore de {m} = {_brl(v)} (regra dos 28%, ainda nao lancado)")
    print(f"{'mes':8} {'faturamento':>13} {'export':>11} {'RBT12':>12} {'fx':>2} {'aliq':>6} {'DAS':>10} "
          f"{'pro-labore':>11} {'FatorR':>7} {'liquido':>12}")
    for r in rows:
        fr = f"{r.factor_r * 100:.1f}%" if r.factor_r is not None else "  -  "
        print(f"{r.month:8} {_brl(r.revenue):>13} {_brl(r.export):>11} {_brl(r.rbt12):>12} {r.bracket:>2} "
              f"{r.rate * 100:5.2f}% {_brl(r.das):>10} {_brl(r.prolabore):>11} {fr:>7} {_brl(r.net):>12}")
    print(f"\nTotal: faturamento {_brl(s['revenue'])} · DAS {_brl(s['das'])} · INSS {_brl(s['inss'])} · "
          f"IR pro-labore {_brl(s['irrf_prolabore'])} · IR dividendos {_brl(s['irrf_dividends'])} · "
          f"liquido {_brl(s['net'])} · carga {s['effective_tax'] * 100:.2f}%")
    if s["months_dividends_over_50k"]:
        print("Lucro acima de R$ 50 mil no mes (10% sobre o total): " + ", ".join(s["months_dividends_over_50k"])
              + ". Distribuir em meses diferentes pode evitar.")
    print("Nao incluido: imposto minimo anual (IRPFM) para renda acima de R$ 600 mil/ano e despesas da empresa.")
    if s["first_month_above_bracket_1"]:
        print(f"Sai da faixa 1 em {s['first_month_above_bracket_1']} (RBT12 > R$ 180 mil).")
    if s["months_factor_r_below_28"]:
        print("Fator R abaixo de 28% em: " + ", ".join(s["months_factor_r_below_28"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
