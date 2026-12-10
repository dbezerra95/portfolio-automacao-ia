"""Generate data/sample_ledger.json: a fictional company (Acme Consultoria) with synthetic numbers.

The pro-labore follows the 28% rule until the last two months, when it drops on purpose so the
dashboard shows the factor R alert. Guides are computed by the engine itself (no real data).
"""
import json
from decimal import Decimal as D
from pathlib import Path

from tax_engine import engine as e
from tax_engine import scenario as sc

OPENING = "2025-07"
MONTHS = [sc.add_months(OPENING, i) for i in range(18)]          # 2025-07 .. 2026-12
DOMESTIC = [D("8200.00"), D("8750.50"), D("9120.00"), D("9480.25"), D("9480.25"), D("9800.00")] + [D("10350.40")] * 12
EXPORT = {"2026-12": (D("2000"), D("6.2040"))}                   # EUR 2,000 at a sample PTAX


def build() -> dict:
    rev: dict[str, D] = {}
    pl: dict[str, D] = {}
    months = {}
    for i, m in enumerate(MONTHS):
        exp = EXPORT.get(m, (D(0), D(0)))
        exp_brl = (exp[0] * exp[1]).quantize(D("0.01"))
        dom = DOMESTIC[i]
        base = e.rbt12(rev, m, OPENING, current=dom + exp_brl)
        das = e.das("III", base, domestic=dom, export=exp_brl).total
        rev[m] = dom + exp_brl
        if m >= "2026-10":                                          # on purpose: pro-labore drops
            pro = D("1750.00")
        else:
            pro = sc.rule_prolabore(rev, pl, m, D("1518.00"))
        pl[m] = pro
        months[m] = {"domestic": float(dom), "export": float(exp_brl), "prolabore": float(pro) if m < "2026-12" else None,
                     "das_paid": float(das) if m < "2026-11" else None}
    return {"company": "Acme Consultoria LTDA (fictional)", "opening": OPENING, "annex_paid": "III",
            "months": months, "das_due": {"2026-11": "2026-12-18"},
            "foreign": [{"nfse": "7", "client": "Client PT", "currency": "EUR", "amount": 2000, "ptax": 6.2040,
                         "month": "2026-12", "converted": False}],
            "source": "dados sintéticos gerados por make_sample.py (empresa fictícia)"}


if __name__ == "__main__":
    out = Path(__file__).parent / "data" / "sample_ledger.json"
    out.write_text(json.dumps(build(), indent=1, ensure_ascii=False))
    print(out)
