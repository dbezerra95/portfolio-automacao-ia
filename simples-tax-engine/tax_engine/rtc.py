"""Offline queries on the Receita Federal tax-reform tables (calculadora-rtc, MIT license).

Builds a local SQLite from the official Flyway scripts and answers: what a cClassTrib means and its
legal basis, what an NBS code is, and searches NBS by text. Source repo:
github.com/ReceitaFederal/calculadora-rtc-regime-regular (clone into vendor/ or set RTC_UPSTREAM).

Usage:
  python -m tax_engine.rtc build                 # (re)build data/rtc.db from the upstream SQL
  python -m tax_engine.rtc cclass 410004         # classification + legal basis
  python -m tax_engine.rtc nbs 115023000         # NBS description
  python -m tax_engine.rtc search "páginas eletrônicas"
"""
from __future__ import annotations

import argparse
import os
import glob
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "rtc.db"
# git clone https://github.com/ReceitaFederal/calculadora-rtc-regime-regular vendor/calculadora-rtc-regime-regular
UPSTREAM = Path(os.environ.get("RTC_UPSTREAM", ROOT / "vendor" / "calculadora-rtc-regime-regular"))


class RtcError(RuntimeError):
    pass


def build(upstream: Path = UPSTREAM, db: Path = DB) -> str:
    sql = upstream / "flyway" / "sql"
    files = [sql / "criacao" / "B0001__sistema_tributario_completo.sql"] + \
        [Path(p) for p in sorted(glob.glob(str(sql / "manutencao" / "V*.sql")))]
    if not files[0].exists():
        raise RtcError(f"upstream nao encontrado em {upstream}")
    db.parent.mkdir(parents=True, exist_ok=True)
    tmp = db.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(tmp)
    # The upstream baseline is known to violate FKs until later migrations (stated in its header).
    for f in files:
        con.executescript("PRAGMA foreign_keys=OFF;\n" + f.read_text(encoding="utf-8"))
    con.commit()
    con.close()
    tmp.replace(db)
    rev = subprocess.run(["git", "-C", str(upstream), "log", "-1", "--format=%h %cs"],
                         capture_output=True, text=True).stdout.strip()
    return f"{len(files)} scripts, upstream {rev}"


def connect(db: Path = DB) -> sqlite3.Connection:
    if not db.exists():
        raise RtcError(f"{db} nao existe: rode `python -m tax_engine.rtc build`")
    return sqlite3.connect(db)


def cclass(con: sqlite3.Connection, code: str) -> dict | None:
    row = con.execute("SELECT CLTR_ID, CLTR_CD, CLTR_DESCRICAO, CLTR_INICIO_VIGENCIA FROM CLASSIFICACAO_TRIBUTARIA "
                      "WHERE CLTR_CD = ? ORDER BY CLTR_INICIO_VIGENCIA DESC LIMIT 1", (code,)).fetchone()
    if not row:
        return None
    basis = con.execute(
        "SELECT FDLG_TEXTO_CURTO, FDLG_REFERENCIA_NORMATIVA FROM FUNDAMENTACAO_CLASSIFICACAO "
        "JOIN FUNDAMENTACAO_LEGAL ON FDLG_ID = FDCL_FDLG_ID WHERE FDCL_CLTR_ID = ?", (row[0],)).fetchall()
    return {"code": row[1], "description": row[2], "since": row[3],
            "legal_basis": [{"text": t, "reference": r} for t, r in basis]}


def nbs(con: sqlite3.Connection, code: str) -> dict | None:
    row = con.execute("SELECT NBS_CD, NBS_DESCRICAO, NBS_LC_116 FROM NBS WHERE NBS_CD = ?",
                      (code.replace(".", ""),)).fetchone()
    return {"code": row[0], "description": row[1], "lc116_item": row[2]} if row else None


def search_nbs(con: sqlite3.Connection, text: str, limit: int = 10) -> list[tuple[str, str]]:
    return con.execute("SELECT NBS_CD, NBS_DESCRICAO FROM NBS WHERE NBS_DESCRICAO LIKE ? LIMIT ?",
                       (f"%{text}%", limit)).fetchall()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="tax_engine.rtc")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    for name in ("cclass", "nbs", "search"):
        sub.add_parser(name).add_argument("value")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "build":
            print("ok:", build())
            return 0
        con = connect()
        if a.cmd == "cclass":
            r = cclass(con, a.value)
            if not r:
                print("cClassTrib nao encontrado"); return 1
            print(f"{r['code']} · {r['description']} (vigente desde {r['since']})")
            for b in r["legal_basis"]:
                ref = (b["reference"] or "").replace("\\n", "\n").split("\n")
                where = " › ".join(x.strip() for x in ref if x.strip())[-160:]
                print(f"  base legal: LC 214/2025 · {where}" + (f" · {b['text']}" if b["text"] else ""))
        elif a.cmd == "nbs":
            r = nbs(con, a.value)
            if not r:
                print("NBS nao encontrado"); return 1
            print(f"{r['code']} · {r['description']}" + (f" · LC 116 item {r['lc116_item']}" if r["lc116_item"] else ""))
        else:
            for c, d in search_nbs(con, a.value):
                print(f"{c} · {d}")
    except RtcError as e:
        print(f"ERRO: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
