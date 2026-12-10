from decimal import Decimal as D

import pytest

from tax_engine import engine


@pytest.mark.parametrize("revenue,expected", [
    (D("10000.00"), D("600.00")),
    (D("10000.14"), D("600.00")),   # per-tribute rounding: a single rounding of the total would give 600.01
    (D("8750.50"), D("525.04")),
])
def test_das_first_bracket_annex_iii(revenue, expected):
    assert engine.das("III", D("120000"), domestic=revenue).total == expected


def test_export_drops_iss_pis_cofins():
    r = engine.das("III", D("120000"), export=D("12408.00"))
    assert r.by_tribute["ISS"] == r.by_tribute["PIS"] == r.by_tribute["COFINS"] == 0
    assert r.total == D("378.94")    # 744.48 x (IRPJ 4% + CSLL 3.5% + CPP 43.4%): 29.78 + 26.06 + 323.10


def test_rbt12_start_of_activity():
    rev = {"2025-07": D("8200"), "2025-08": D("8800")}
    assert engine.rbt12(rev, "2025-07", "2025-07", current=D("8200")) == D("8200") * 12
    assert engine.rbt12(rev, "2025-09", "2025-07") == (D("8200") + D("8800")) / 2 * 12


def test_rbt12_full_year_is_plain_sum():
    rev = {m: D("1000") for m in engine.months_back("2027-01", 12)}
    assert engine.rbt12(rev, "2027-01", "2020-01") == D("12000")


@pytest.mark.parametrize("payroll,annex", [(D("2800"), "III"), (D("1500"), "V"), (D("0"), "V")])
def test_factor_r_picks_annex(payroll, annex):
    months = engine.months_back("2027-01", 12)
    r = engine.factor_r({m: payroll for m in months}, {m: D("10000") for m in months}, "2027-01", "2020-01")
    assert engine.annex_for(r) == annex


def test_factor_r_trailing_plain_sums():
    months = engine.months_back("2027-01", 12)
    rev = {m: D("10000") for m in months}
    pay = {m: D("2800") for m in months}
    pay[months[-1]] = D("1000")      # last month drops
    assert engine.factor_r_trailing(pay, rev, "2027-01") == D("0.265")
    assert engine.factor_r_trailing({}, {}, "2027-01") is None


def test_second_bracket_effective_rate():
    assert engine.effective_rate("III", D("240000")) == D("0.073")


def test_above_ceiling_raises():
    with pytest.raises(engine.TaxError):
        engine.bracket("III", D("5000000"))
