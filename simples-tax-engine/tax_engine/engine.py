"""Simples Nacional calculation: RBT12, factor R, annex, effective rate and DAS per tribute.

Rules (Resolution CGSN 140/2018):
- RBT12 = gross revenue of the 12 months before the assessment month (art. 22). With fewer than 12
  months of activity: first month = own revenue x 12; afterwards = average of prior months x 12.
- Factor R = payroll of the same 12 months / RBT12 (art. 26). >= 28% -> Annex III, else Annex V.
- Effective rate = (RBT12 x nominal - deduction) / RBT12; 1st bracket = nominal.
- DAS = revenue x effective rate, split per tribute; each tribute rounded to cents (matches the
  real guides paid in 2026). Export revenue drops COFINS, PIS and ISS.
Brackets 5 and 6 have extra ISS rules (5% cap, ISS outside the DAS) that are not implemented.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal as D

from .tables import BRACKETS, EXPORT_EXEMPT, FACTOR_R_NO_PAYROLL, FACTOR_R_THRESHOLD, SHARES, TRIBUTES

CENT = D("0.01")


class TaxError(ValueError):
    pass


def money(x) -> D:
    return D(str(x))


def months_back(month: str, n: int) -> list[str]:
    """The n months before 'YYYY-MM', oldest first."""
    y, m = map(int, month.split("-"))
    out = []
    for _ in range(n):
        m -= 1
        if m == 0:
            y, m = y - 1, 12
        out.append(f"{y:04d}-{m:02d}")
    return out[::-1]


def rbt12(revenue: dict[str, D], month: str, opening: str, current: D | None = None) -> D:
    """RBT12 for the assessment month, applying the start-of-activity rule."""
    prior = [m for m in months_back(month, 12) if m >= opening]
    if not prior:  # first month of activity
        if current is None:
            raise TaxError("first month of activity needs the month's own revenue")
        return money(current) * 12
    total = sum((money(revenue.get(m, 0)) for m in prior), D(0))
    if len(prior) < 12:
        return total / len(prior) * 12
    return total


def factor_r(payroll: dict[str, D], revenue: dict[str, D], month: str, opening: str,
             current: D | None = None) -> D:
    base = rbt12(revenue, month, opening, current)
    prior = [m for m in months_back(month, 12) if m >= opening]
    pay = sum((money(payroll.get(m, 0)) for m in prior), D(0))
    if prior and len(prior) < 12:
        pay = pay / len(prior) * 12
    if base == 0:
        return D(0)
    if pay == 0:
        return FACTOR_R_NO_PAYROLL
    return pay / base


def factor_r_trailing(payroll: dict[str, D], revenue: dict[str, D], month: str) -> D | None:
    """Factor R as the accounting firm applies it (reverse-engineered 2026-12-10 from 9 guides at exactly 28.00%):
    plain sums of the 12 months before `month`, pro-labore only, no start-of-activity scaling,
    pro-labore paid before the first revenue month included."""
    window = months_back(month, 12)
    rev = sum((money(revenue.get(m, 0)) for m in window), D(0))
    if rev == 0:
        return None
    return sum((money(payroll.get(m, 0)) for m in window), D(0)) / rev


def annex_for(r: D) -> str:
    return "III" if r >= FACTOR_R_THRESHOLD else "V"


def bracket(annex: str, base: D) -> int:
    for i, (limit, _, _) in enumerate(BRACKETS[annex]):
        if base <= limit:
            return i
    raise TaxError(f"RBT12 {base} above the Simples Nacional ceiling")


def effective_rate(annex: str, base: D) -> D:
    i = bracket(annex, base)
    if i >= 4:
        raise TaxError("brackets 5 and 6 (ISS cap / ISS outside DAS) not implemented")
    _, nominal, deduct = BRACKETS[annex][i]
    if i == 0:
        return nominal
    return (base * nominal - deduct) / base


@dataclass
class DAS:
    annex: str
    rbt12: D
    rate: D
    by_tribute: dict[str, D] = field(default_factory=dict)

    @property
    def total(self) -> D:
        return sum(self.by_tribute.values(), D(0))


def das(annex: str, base_rbt12: D, domestic: D = D(0), export: D = D(0)) -> DAS:
    rate = effective_rate(annex, money(base_rbt12))
    shares = SHARES[annex][bracket(annex, money(base_rbt12))]
    out = DAS(annex, money(base_rbt12), rate)
    for t in TRIBUTES:
        amount = D(0)
        for rev, is_export in ((money(domestic), False), (money(export), True)):
            if rev and not (is_export and t in EXPORT_EXEMPT):
                amount += (rev * rate * shares[t]).quantize(CENT, ROUND_HALF_UP)
        out.by_tribute[t] = amount
    return out
