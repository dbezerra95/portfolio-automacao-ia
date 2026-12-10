from decimal import Decimal as D

import pytest

from tax_engine import scenario as sc

REV = {f"2026-{m:02d}": D("10000") for m in range(1, 13)}
PL = {f"2026-{m:02d}": D("2800") for m in range(1, 12)}     # Dec missing on purpose


@pytest.mark.parametrize("raw,kind", [("a:EUR:4500:2027-01:12", "export"), ("b:brl:2000:2027-03:6", "domestic")])
def test_parse_contract(raw, kind):
    assert sc.parse_contract(raw).kind == kind


@pytest.mark.parametrize("raw", ["a:EUR:1:2027-01", "a:EUR:1:2027-13:1", "a:EUR:1:2027-01:1:other"])
def test_parse_contract_rejects(raw):
    with pytest.raises((sc.ScenarioError, ValueError)):
        sc.parse_contract(raw)


def test_annual_billing_is_ten_months_upfront():
    c = sc.parse_contract("a:EUR:100:2027-01:12"); c.annual = True
    assert sc.contract_billing(c) == {"2027-01": D("1000")}


def test_open_month_prolabore_is_assumed_by_rule():
    pl = dict(PL)
    assert list(sc.fill_missing_prolabore(REV, pl, "2026-01", "2027-01", D("1518"))) == ["2026-12"]
    assert sum(pl.values()) / sum(REV.values()) >= D("0.28")


def test_projection_keeps_annex_iii_and_converts_fx():
    rows = sc.project(REV, PL, "2026-01", "2027-01", 3, D("10000"), [sc.parse_contract("a:EUR:500:2027-01:12")],
                      {"EUR": D("6.20")})
    assert all(r.factor_r >= D("0.28") for r in rows) and rows[0].export == D("3100.00")


def test_projection_without_fx_fails():
    with pytest.raises(sc.ScenarioError):
        sc.project(REV, PL, "2026-01", "2027-01", 1, D("0"), [sc.parse_contract("c:EUR:1:2027-01:1")], {})


def test_summary_flags_bracket_crossing():
    rows = sc.project(REV, PL, "2026-01", "2027-01", 6, D("10000"), [sc.parse_contract("big:BRL:30000:2027-01:6")], {})
    assert sc.summary(rows)["first_month_above_bracket_1"] is not None


def test_inss_is_capped_at_the_ceiling():
    rows = sc.project(REV, PL, "2026-01", "2027-01", 1, D("0"), [sc.parse_contract("big:BRL:60000:2027-01:1")], {})
    assert rows[0].inss == sc.INSS_CAP


@pytest.mark.parametrize("gross,inss,expected", [
    (D("3000.00"), D("330.00"), D("0")),
    (D("5000.00"), D("550.00"), D("0")),
    (D("6000.00"), D("660.00"), D("380.02")),
    (D("10000.00"), D("932.31"), D("1584.88")),
    (D("7350.01"), D("808.50"), D("890.19")),
])
def test_irrf_prolabore_2026(gross, inss, expected):
    assert sc.irrf_prolabore(gross, inss) == expected


@pytest.mark.parametrize("amount,expected", [(D("50000"), D("0")), (D("50000.01"), D("5000.00"))])
def test_irrf_dividends_on_total(amount, expected):
    assert sc.irrf_dividends(amount) == expected


def test_net_subtracts_all_taxes():
    r = sc.project(REV, PL, "2026-01", "2027-01", 1, D("10000"), [], {})[0]
    assert r.net == r.revenue - r.das - r.inss - r.irrf - r.irrf_dividends
