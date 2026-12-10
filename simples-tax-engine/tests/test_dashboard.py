from decimal import Decimal as D

import pytest

import make_sample
from tax_engine import dashboard as db
from tax_engine import engine


@pytest.fixture
def ledger():
    return make_sample.build()


def test_sample_guides_match_engine(ledger):
    mt = db.build_metrics(ledger, "2026-12")
    paid = [r for r in mt.rows if r.paid is not None]
    assert paid and all(r.status == "ok" for r in paid)


def test_sample_flags_factor_r_and_keeps_paid_annex(ledger):
    mt = db.build_metrics(ledger, "2026-12")
    assert mt.factor_r_12m < D("0.28") and mt.annex_by_rule == "V" and mt.annex == "III"
    assert mt.export > 0 and mt.das_forecast < mt.das_other_annex


def test_unknown_month_raises(ledger):
    with pytest.raises(engine.TaxError):
        db.build_metrics(ledger, "2030-01")


@pytest.mark.parametrize("v,cents,expected", [(D("123654.4"), False, "R$ 123.654"), (D("-9.6"), True, "− R$ 9,60")])
def test_brl(v, cents, expected):
    assert db.brl(v, cents) == expected


def test_render_fills_every_placeholder(ledger):
    out = db.render(db.build_metrics(ledger, "2026-12"), ledger, {"EUR": D("6.10")})
    assert "$" + "table" not in out and "--dbc-accent" in out and "Acme" in out
