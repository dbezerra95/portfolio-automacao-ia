import sqlite3
from pathlib import Path

import pytest

from tax_engine import rtc


@pytest.fixture
def con():
    c = sqlite3.connect(":memory:")
    c.executescript("""
    CREATE TABLE CLASSIFICACAO_TRIBUTARIA (CLTR_ID INT, CLTR_CD TEXT, CLTR_DESCRICAO TEXT, CLTR_INICIO_VIGENCIA TEXT);
    CREATE TABLE FUNDAMENTACAO_LEGAL (FDLG_ID INT, FDLG_TEXTO_CURTO TEXT, FDLG_REFERENCIA_NORMATIVA TEXT);
    CREATE TABLE FUNDAMENTACAO_CLASSIFICACAO (FDCL_CLTR_ID INT, FDCL_FDLG_ID INT);
    CREATE TABLE NBS (NBS_CD TEXT, NBS_DESCRICAO TEXT, NBS_LC_116 TEXT);
    INSERT INTO CLASSIFICACAO_TRIBUTARIA VALUES (1, '410004', 'Exportações de bens e serviços', '2026-01-01');
    INSERT INTO FUNDAMENTACAO_LEGAL VALUES (9, 'Exportação', 'LC 214/2025, art. 8º');
    INSERT INTO FUNDAMENTACAO_CLASSIFICACAO VALUES (1, 9);
    INSERT INTO NBS VALUES ('115023000', 'Serviços de projeto e desenvolvimento de páginas eletrônicas', '1.08');
    """)
    return c


def test_cclass_with_legal_basis(con):
    r = rtc.cclass(con, "410004")
    assert r["description"].startswith("Exportações") and r["legal_basis"][0]["reference"] == "LC 214/2025, art. 8º"


def test_unknown_cclass_is_none(con):
    assert rtc.cclass(con, "999999") is None


@pytest.mark.parametrize("code", ["115023000", "1.1502.30.00"])
def test_nbs_accepts_dotted_code(con, code):
    assert rtc.nbs(con, code)["lc116_item"] == "1.08"


def test_search_nbs(con):
    assert rtc.search_nbs(con, "páginas")[0][0] == "115023000"


def test_connect_without_db_raises(tmp_path):
    with pytest.raises(rtc.RtcError):
        rtc.connect(tmp_path / "missing.db")
