"""Tax dashboard : metrics from data/ledger.json + engine, rendered to HTML.

Usage:
  python -m tax_engine.dashboard [--month YYYY-MM] [--open] [--offline]

data/sample_ledger.json (synthetic company, see make_sample.py):
  {"opening": "2025-12", "annex_paid": "III",
   "months": {"2026-01": {"domestic": 12647.91, "export": 0, "prolabore": null, "das_paid": 758.87}, ...},
   "das_due": {"2026-11": "2026-12-18"},
   "foreign": [{"nfse": "7", "client": "Client PT", "currency": "EUR", "amount": 2000, "ptax": 6.20,
                "month": "2026-12", "converted": false}]}
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import html
import json
import subprocess
import sys
import urllib.request
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal as D
from pathlib import Path
from string import Template

from . import engine as e

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
TEMPLATE = Path(__file__).with_name("templates") / "dashboard.html"
LIMIT_FIRST_BRACKET = D("180000")
ALERT_PCT = D("0.80")
MONTH_ABBR = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
CENT = D("0.01")


def brl(v: D, cents: bool = True) -> str:
    q = v.quantize(CENT if cents else D(1), ROUND_HALF_UP)
    s = f"{abs(q):,.2f}" if cents else f"{abs(q):,.0f}"
    s = s.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{'− ' if q < 0 else ''}R$ {s}"


def pct(v: D, digits: int = 1) -> str:
    return f"{(v * 100):.{digits}f}%".replace(".", ",")


def next_month(month: str) -> str:
    y, m = map(int, month.split("-"))
    return f"{y + (m == 12):04d}-{(m % 12) + 1:02d}"


def label(month: str) -> str:
    y, m = month.split("-")
    return MONTH_ABBR[int(m) - 1] + ("" if y == "2026" else f"/{y[2:]}")


# ---------- metrics (pure, tested) ----------

@dataclass
class Row:
    month: str
    revenue: D
    calc: D
    paid: D | None
    status: str  # ok | diverge | due | forecast | inferred


@dataclass
class Metrics:
    month: str
    domestic: D
    export: D
    das_forecast: D
    das_other_annex: D
    annex: str
    other_annex: str
    rbt12: D
    rbt12_next: D
    factor_r_12m: D | None          # accounting-firm rule (trailing plain sums)
    factor_r_missing: list[str]
    annex_by_rule: str | None       # annex the factor R implies; differs from `annex` = waiting for a guide
    prolabore_for_28: D
    monthly_r: list[tuple[str, D | None]]   # trailing 12-month factor R per month
    rows: list[Row]
    revenue_series: list[tuple[str, D, D, D]] = field(default_factory=list)  # month, domestic, export, das

    @property
    def revenue(self) -> D:
        return self.domestic + self.export


def _d(x) -> D:
    return D(str(x)) if x is not None else D(0)


def build_metrics(ledger: dict, month: str) -> Metrics:
    opening = ledger["opening"]
    months = ledger["months"]
    revenue = {k: _d(v["domestic"]) + _d(v.get("export")) for k, v in months.items()}
    payroll = {k: _d(v["prolabore"]) for k, v in months.items() if v.get("prolabore") is not None}
    payroll.update({k: _d(v) for k, v in ledger.get("payroll_before_opening", {}).items()})
    cur = months.get(month)
    if cur is None:
        raise e.TaxError(f"mes {month} nao esta no ledger")
    dom, exp = _d(cur["domestic"]), _d(cur.get("export"))
    base = e.rbt12(revenue, month, opening, current=dom + exp)
    prior = [m for m in e.months_back(month, 12) if m >= opening]
    missing = [m for m in prior if m not in payroll]
    r12 = None if missing else e.factor_r_trailing(payroll, revenue, month)
    by_rule = e.annex_for(r12) if r12 is not None else None
    annex = ledger.get("annex_paid", "III")
    other = "V" if annex == "III" else "III"
    forecast = e.das(annex, base, domestic=dom, export=exp).total
    alt = e.das(other, base, domestic=dom, export=exp).total
    nxt = e.rbt12(revenue, next_month(month), opening)

    rows: list[Row] = []
    series = []
    for m in sorted(k for k in months if opening <= k <= month):
        v = months[m]
        b = e.rbt12(revenue, m, opening, current=revenue[m])
        calc = e.das(ledger.get("annex_paid", "III"), b, domestic=_d(v["domestic"]), export=_d(v.get("export"))).total
        paid = D(str(v["das_paid"])) if v.get("das_paid") is not None else None
        if m == month:
            status = "forecast"
        elif v.get("inferred"):
            status = "inferred"
        elif paid is None:
            status = "due"
        else:
            status = "ok" if paid == calc else "diverge"
        rows.append(Row(m, revenue[m], calc, paid, status))
        series.append((m, _d(v["domestic"]), _d(v.get("export")), paid if paid is not None else calc))
    monthly_r = [(m, e.factor_r_trailing(payroll, revenue, m) if m > opening else None)
                 for m in sorted(k for k in months if opening <= k <= month)]
    return Metrics(month, dom, exp, forecast, alt, annex, other, base, nxt, r12, missing, by_rule,
                   ((dom + exp) * e.FACTOR_R_THRESHOLD).quantize(CENT, ROUND_HALF_UP),
                   monthly_r, rows, series)


# ---------- rendering (dark theme, approved mockup) ----------

ICONS = {
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "alert": '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
    "clock": '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
    "trend": '<path d="M16 7h6v6"/><path d="m22 7-8.5 8.5-5-5L2 17"/>',
    "globe": '<circle cx="12" cy="12" r="10"/><path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20"/><path d="M2 12h20"/>',
    "info": '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>',
    "eye": '<path d="M2.06 12.35a1 1 0 0 1 0-.7 10.75 10.75 0 0 1 19.88 0 1 1 0 0 1 0 .7 10.75 10.75 0 0 1-19.88 0"/><circle cx="12" cy="12" r="3"/>',
    "x": '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
}


def icon(name: str) -> str:
    return (f'<svg class="i" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
            f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{ICONS[name]}</svg>')


def pill(kind: str, name: str, text: str) -> str:
    return f'<span class="pill {kind}">{icon(name)}{html.escape(text)}</span>'


def _bars_revenue(series) -> str:
    W, H, pad, bw = 780, 210, 8, 34
    n = len(series)
    gap = (W - 2 * pad - n * bw) / max(n - 1, 1)
    top = max((d + x for _, d, x, _ in series), default=D(1)) * D("1.12")
    max_das = max((s[3] for s in series), default=D(1)) * D("1.2")
    out = [f'<line x1="0" x2="{W}" y1="{H + 10 - f * H:.0f}" y2="{H + 10 - f * H:.0f}" stroke="rgba(247,247,241,.06)"/>'
           for f in (0.25, 0.5, 0.75, 1.0)]
    pts = []
    for i, (m, dom, exp, das) in enumerate(series):
        x0 = pad + i * (bw + gap)
        hd, hx = float(dom / top) * H, float(exp / top) * H
        y = H + 10 - hd
        last = i == n - 1
        out.append(f'<rect x="{x0:.1f}" y="{y:.1f}" width="{bw}" height="{hd:.1f}" rx="8" '
                   f'fill="{"rgba(47,192,210,.35)" if last else "#2fc0d2"}"/>')
        if exp:
            out.append(f'<rect x="{x0:.1f}" y="{y - hx - 3:.1f}" width="{bw}" height="{hx:.1f}" rx="8" fill="#30d158"/>')
        out.append(f'<text x="{x0 + bw / 2:.1f}" y="{H + 32}" text-anchor="middle" class="ax">{label(m)}</text>')
        if last or i == 0:
            out.append(f'<text x="{x0 + bw / 2:.1f}" y="{y - hx - 10:.1f}" text-anchor="middle" class="vl">'
                       f'{float(dom + exp) / 1000:.1f}k</text>')
        pts.append((x0 + bw / 2, H + 10 - float(das / max_das) * H * 0.42))
    if len(pts) > 1:
        path = " ".join(f"{'M' if i == 0 else 'L'}{x:.1f},{y:.1f}" for i, (x, y) in enumerate(pts))
        out.append(f'<path d="{path}" fill="none" stroke="#ffb340" stroke-width="2" stroke-linejoin="round"/>')
    return f'<svg viewBox="0 0 {W} {H + 40}" width="100%" role="img" aria-label="Faturamento e DAS por mês">{"".join(out)}</svg>'


def _line_factor_r(series) -> str:
    pts_in = [(m, r) for m, r in series if r is not None]
    if len(pts_in) < 2:
        return '<div class="fn">dados insuficientes</div>'
    W, H, lo, hi = 380, 170, 0.24, 0.34
    sx = (W - 40) / (len(pts_in) - 1)

    def Y(v: float) -> float:
        return 10 + (hi - min(max(v, lo), hi)) / (hi - lo) * H

    out = [f'<line x1="20" x2="{W - 20}" y1="{Y(t):.0f}" y2="{Y(t):.0f}" stroke="rgba(247,247,241,.06)"/>' for t in (0.26, 0.30, 0.32)]
    out.append(f'<rect x="20" y="{Y(0.28):.1f}" width="{W - 40}" height="{Y(lo) - Y(0.28):.1f}" fill="rgba(255,122,114,.07)"/>')
    out.append(f'<line x1="20" x2="{W - 20}" y1="{Y(0.28):.1f}" y2="{Y(0.28):.1f}" stroke="#ffb340" stroke-dasharray="5 5" stroke-width="1.5"/>')
    out.append(f'<text x="28" y="{Y(0.28) + 18:.1f}" text-anchor="start" class="vl">28% · abaixo daqui = Anexo V</text>')
    P = [(20 + i * sx, Y(float(r))) for i, (_, r) in enumerate(pts_in)]
    out.append('<path d="' + " ".join(f"{'M' if i == 0 else 'L'}{x:.1f},{y:.1f}" for i, (x, y) in enumerate(P))
               + '" fill="none" stroke="#2fc0d2" stroke-width="2.5" stroke-linejoin="round"/>')
    below = []
    for i, ((x, y), (m, r)) in enumerate(zip(P, pts_in)):
        low = r < D("0.2799")
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{4.5 if low else 3}" fill="{"#ff7a72" if low else "#2fc0d2"}"/>')
        out.append(f'<text x="{x:.1f}" y="{H + 30}" text-anchor="middle" class="ax">{label(m)[0]}</text>')
        if low:
            below.append((x, y, r))
    for j, (x, y, r) in enumerate(below[-2:]):
        dx = -8 if j == 0 and len(below) > 1 else 0
        out.append(f'<text x="{x + dx:.1f}" y="{y + 22:.1f}" text-anchor="end" class="vl low">{pct(r)}</text>')
    return f'<svg viewBox="0 0 {W} {H + 40}" width="100%" role="img" aria-label="Fator R 12 meses">{"".join(out)}</svg>'


PILL = {"ok": ("ok", "check", "bate"), "diverge": ("error", "x", "diverge"), "due": ("info", "clock", "a pagar"),
        "forecast": ("accent", "eye", "previsão"), "inferred": ("warn", "info", "inferido")}


def _table(rows: list[Row], due: dict) -> str:
    out, run = [], []

    def flush():
        if len(run) > 1:
            out.append(f'<tr class="gap"><td colspan="5">{label(run[0].month).lower()} a {label(run[-1].month).lower()} · '
                       f'{len(run)} meses iguais, todos conferidos</td></tr>')
        elif run:
            out.append(_row(run[0], due))
        run.clear()

    for i, r in enumerate(rows):
        collapsible = (r.status == "ok" and 0 < i < len(rows) - 3 and rows[i - 1].status == "ok"
                       and rows[i + 1].status == "ok" and r.revenue == rows[i - 1].revenue == rows[i + 1].revenue)
        if collapsible:
            run.append(r)
            continue
        flush()
        out.append(_row(r, due))
    flush()
    return "".join(out)


def _row(r: Row, due: dict) -> str:
    kind, name, txt = PILL[r.status]
    if r.paid is not None:
        paid = brl(r.paid)
    elif r.status == "due" and r.month in due:
        paid = "vence " + dt.date.fromisoformat(due[r.month]).strftime("%d/%m")
    else:
        paid = "—"
    return (f'<tr><td>{label(r.month)}</td><td class="n">{brl(r.revenue)}</td><td class="n">{brl(r.calc)}</td>'
            f'<td class="n">{paid}</td><td class="n">{pill(kind, name, txt)}</td></tr>')


def _foreign(foreign: list[dict], today_rates: dict) -> str:
    out = []
    for f in foreign:
        if f.get("converted"):
            continue
        amount, ptax = D(str(f["amount"])), D(str(f["ptax"]))
        rate = today_rates.get(f["currency"])
        if rate is None:
            var, hoje = pill("info", "info", "sem cotação"), "—"
        else:
            delta = (amount * (rate - ptax)).quantize(CENT, ROUND_HALF_UP)
            var = pill("ok" if delta >= 0 else "error", "trend", ("+ " if delta >= 0 else "") + brl(delta))
            hoje = f"{rate:.4f}".replace(".", ",")
        sym = {"EUR": "€", "USD": "US$"}.get(f["currency"], f["currency"])
        val = f"{amount:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        out.append(f'<tr><td>NFS-e {html.escape(str(f["nfse"]))} · {html.escape(f["client"])}</td><td class="n">{sym} {val}</td>'
                   f'<td class="n">{f"{ptax:.4f}".replace(".", ",")}</td><td class="n">{hoje}</td><td class="n">{var}</td></tr>')
    return "".join(out) or '<tr class="gap"><td colspan="5">nenhum recebimento a converter</td></tr>'


def fetch_rates() -> dict:
    with urllib.request.urlopen("https://economia.awesomeapi.com.br/last/USD-BRL,EUR-BRL", timeout=10) as r:
        data = json.load(r)
    return {k[:3]: D(v["bid"]) for k, v in data.items()}


def _asset(name: str) -> str:
    return (TEMPLATE.parent / name).read_text()


def render(mt: Metrics, ledger: dict, rates: dict) -> str:
    y, mnum = mt.month.split("-")
    nm = next_month(mt.month)
    pct_now = mt.rbt12 / LIMIT_FIRST_BRACKET
    pct_next = mt.rbt12_next / LIMIT_FIRST_BRACKET
    alert = ""
    if pct_next >= ALERT_PCT:
        alert = (f'<div class="banner">{pill("warn", "trend", "Atenção")}<div class="fn"><b>{label(nm)} chega a '
                 f'{pct(pct_next, 0)} do limite da faixa 1.</b> O RBT12 vai a {brl(mt.rbt12_next, False)}. Acima de R$ 180 mil '
                 f'a alíquota sobe aos poucos (7,3% com R$ 240 mil).</div></div>')
    waiting = mt.annex_by_rule is not None and mt.annex_by_rule != mt.annex
    if mt.factor_r_12m is None:
        miss = ", ".join(label(m) for m in mt.factor_r_missing[:6])
        fr_kpi = '<div class="kpi" style="color:var(--dbc-text-3)">pendente</div>'
        fr_fn = f'<div class="fn">falta pró-labore de: {miss}</div>'
    else:
        ok = mt.factor_r_12m >= e.FACTOR_R_THRESHOLD
        fr_kpi = f'<div class="kpi" style="color:var({"--dbc-ok" if ok else "--dbc-warn"})">{pct(mt.factor_r_12m, 2)}</div>'
        if ok:
            fr_fn = f'<div class="fn" style="margin-bottom:10px">acima dos 28%: Anexo III</div>{pill("ok", "check", "Anexo III garantido")}'
        else:
            fr_fn = (f'<div class="fn" style="margin-bottom:10px">abaixo dos 28% pela regra da contabilidade</div>'
                     + pill("warn", "alert", "à espera da próxima guia" if waiting else "Anexo V"))
    das_note = (f"Anexo {mt.annex}" + (f", se a próxima guia confirmar · no Anexo {mt.other_annex} seria "
                                         f"<b>{brl(mt.das_other_annex)}</b>" if waiting else
                                         f" · no Anexo {mt.other_annex} seria <b>{brl(mt.das_other_annex)}</b>"))
    rev = mt.revenue or D(1)
    values = dict(
        tokens=_asset("tokens.css"),
        competencia=f"{MONTH_ABBR[int(mnum) - 1].lower()}/{y}",
        generated=dt.datetime.now().strftime("%d/%m %H:%M"),
        clock=icon("clock"), globe=icon("globe"),
        das=brl(mt.das_forecast), das_note=das_note, due=f"20/{int(mnum) % 12 + 1:02d}",
        revenue=brl(mt.revenue), domestic=brl(mt.domestic),
        export_line=(f'<br><span style="color:var(--dbc-ok)">{brl(mt.export)} exportação</span>' if mt.export else ""),
        fr_kpi=fr_kpi, fr_fn=fr_fn,
        rbt12=brl(mt.rbt12, False), rbt12_pct=pct(pct_now, 0), rbt12_bar=f"{min(float(pct_now), 1) * 100:.0f}",
        alert=alert, svg_rev=_bars_revenue(mt.revenue_series), svg_fr=_line_factor_r(mt.monthly_r),
        table=_table(mt.rows, ledger.get("das_due", {})),
        annex=mt.annex, other_annex=mt.other_annex,
        das_a=brl(mt.das_forecast), das_b=brl(mt.das_other_annex),
        das_a_pct=pct(mt.das_forecast / rev), das_b_pct=pct(mt.das_other_annex / rev),
        das_diff=brl(abs(mt.das_other_annex - mt.das_forecast)),
        foreign=_foreign(ledger.get("foreign", []), rates),
        source=html.escape(ledger.get("source", "")),
    )
    return Template(TEMPLATE.read_text()).safe_substitute(values)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="tax_engine.dashboard")
    ap.add_argument("--month"); ap.add_argument("--open", action="store_true")
    ap.add_argument("--ledger", default=str(DATA / "sample_ledger.json"))
    ap.add_argument("--out", default=str(ROOT / "out" / "dashboard.html"))
    ap.add_argument("--offline", action="store_true", help="nao busca cotacao do dia")
    a = ap.parse_args(argv)
    ledger = json.loads(Path(a.ledger).read_text())
    month = a.month or max(ledger["months"])
    rates = {}
    if not a.offline:
        try:
            rates = fetch_rates()
        except Exception as exc:  # network optional
            print(f"(cotacao indisponivel: {exc})", file=sys.stderr)
    out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(build_metrics(ledger, month), ledger, rates))
    print(out)
    if a.open:
        subprocess.Popen(["xdg-open", str(out)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return 0


if __name__ == "__main__":
    sys.exit(main())
