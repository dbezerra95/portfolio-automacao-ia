"""Simples Nacional tables, LC 123/2006 Annexes III and V (wording in force since 2018).

Source checked 2026-12-10: calculadoracontabil.com.br/tabelas/simples-nacional/anexo-iii and anexo-v,
1st bracket of Annex III cross-checked with a second source. Percentages are of the effective rate.
"""
from decimal import Decimal as D

TRIBUTES = ("IRPJ", "CSLL", "COFINS", "PIS", "CPP", "ISS")
# Tributes that do not apply to export revenue (LC 123, art. 18, par. 14 and 4-A)
EXPORT_EXEMPT = ("COFINS", "PIS", "ISS")

# (upper limit of RBT12, nominal rate, amount to deduct)
BRACKETS = {
    "III": [
        (D("180000.00"), D("0.0600"), D("0")),
        (D("360000.00"), D("0.1120"), D("9360.00")),
        (D("720000.00"), D("0.1350"), D("17640.00")),
        (D("1800000.00"), D("0.1600"), D("35640.00")),
        (D("3600000.00"), D("0.2100"), D("125640.00")),
        (D("4800000.00"), D("0.3300"), D("648000.00")),
    ],
    "V": [
        (D("180000.00"), D("0.1550"), D("0")),
        (D("360000.00"), D("0.1800"), D("4500.00")),
        (D("720000.00"), D("0.1950"), D("9900.00")),
        (D("1800000.00"), D("0.2050"), D("17100.00")),
        (D("3600000.00"), D("0.2300"), D("62100.00")),
        (D("4800000.00"), D("0.3050"), D("540000.00")),
    ],
}


def _split(*pcts):
    return dict(zip(TRIBUTES, (D(p) / 100 for p in pcts)))


# Share of each tribute in the effective rate, per bracket (IRPJ, CSLL, COFINS, PIS, CPP, ISS)
SHARES = {
    "III": [
        _split("4.00", "3.50", "12.82", "2.78", "43.40", "33.50"),
        _split("4.00", "3.50", "14.05", "3.05", "43.40", "32.00"),
        _split("4.00", "3.50", "13.64", "2.96", "43.40", "32.50"),
        _split("4.00", "3.50", "13.64", "2.96", "43.40", "32.50"),
        _split("4.00", "3.50", "12.82", "2.78", "43.40", "33.50"),
        _split("35.00", "15.00", "16.03", "3.47", "30.50", "0.00"),
    ],
    "V": [
        _split("25.00", "15.00", "14.10", "3.05", "28.85", "14.00"),
        _split("23.00", "15.00", "14.10", "3.05", "27.85", "17.00"),
        _split("24.00", "15.00", "14.92", "3.23", "23.85", "19.00"),
        _split("21.00", "15.00", "15.74", "3.41", "23.85", "21.00"),
        _split("23.00", "12.50", "14.10", "3.05", "23.85", "23.50"),
        _split("35.00", "15.50", "16.44", "3.56", "29.50", "0.00"),
    ],
}

FACTOR_R_THRESHOLD = D("0.28")
FACTOR_R_NO_PAYROLL = D("0.01")  # CGSN 140/2018, art. 26, par. 7, IV
