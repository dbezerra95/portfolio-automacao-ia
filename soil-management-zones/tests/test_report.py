"""PDF sampling guide built from synthetic run outputs (no network, no real field)."""
import json
import sys

import pytest
from PIL import Image
from pypdf import PdfReader

from soil_zones import report

LON0, LAT0 = -50.0, -20.0  # synthetic location, not a real field


def make_run(out, n_zones: int, subsamples: int, aviso: str | None = None, with_zone_geojson: bool = True):
    """Write resumo.json, the two PNGs and the GeoJSON files a CLI run would leave in `out`."""
    out.mkdir(parents=True, exist_ok=True)
    for name in ("zonas.png", "ndvi_relativo.png"):
        Image.new("RGB", (200, 200), (120, 160, 90)).save(out / name)
    width = 0.008 / n_zones
    zones_fc, points = [], []
    for z in range(1, n_zones + 1):
        x0 = LON0 + (z - 1) * width
        ring = [[x0, LAT0], [x0 + width, LAT0], [x0 + width, LAT0 + 0.008], [x0, LAT0 + 0.008], [x0, LAT0]]
        zones_fc.append({"type": "Feature", "geometry": {"type": "MultiPolygon", "coordinates": [[ring]]},
                         "properties": {"zona": z}})
        for s in range(1, subsamples + 1):
            points.append({"type": "Feature",
                           "geometry": {"type": "Point", "coordinates": [x0 + width / 2, LAT0 + 0.0007 * s]},
                           "properties": {"zona": z, "subamostra": s, "dist_borda": 25.0}})
    area = 60.0
    summary = {
        "fonte": "Sentinel-2 L2A / Microsoft Planetary Computer", "janela_safra": "soja: 12-01 a 02-28",
        "cultura": "soja", "diferenca_minima_zonas": 0.05, "persistencia": {"safras": 3, "safras_exigidas": 2},
        "centro_pivo": {"lon": LON0 + 0.004, "lat": LAT0 + 0.004, "origem": "ajuste de círculo"},
        "safras": [{"ano": y, "janela": "x", "cenas": [{"id": f"s{y}{i}", "data": f"{y}-01-0{i}", "nuvem_cena_pct": 1.0}
                                                      for i in range(1, 5)]} for y in (2024, 2025, 2026)],
        "data_cor_real": "2026-02-17", "resolucao_m": 9.97, "area_poligono_ha": 70.1, "area_talhao_ha": 70.4,
        "area_mapeada_ha": area,
        "zonas": [{"zona": z, "area_ha": round(area / n_zones, 2), "percentual_area_mapeada": round(100 / n_zones, 2),
                   "ndvi_relativo_medio": 0.9 + 0.08 * (z - 1),
                   "ndvi_relativo_por_safra": {"2024": 0.91 + 0.08 * (z - 1), "2025": None, "2026": 0.93},
                   "subamostras": subsamples} for z in range(1, n_zones + 1)],
        "amostragem": {"subamostras_por_zona": subsamples, "distancia_borda_m": 20},
        "parametros": {"nuvem_max_talhao": 0.2, "nuvem_max_cena_pct": 60, "borda_talhao_m": 20, "raio_centro_m": 40},
        "talhao": {"nome": "Talhão sintético", "municipio": "Teste/XX"},
        "pontos_coleta": len(points),
    }
    if aviso:
        summary["aviso"] = aviso
    (out / "resumo.json").write_text(json.dumps(summary, ensure_ascii=False), encoding="utf-8")
    (out / "pontos_coleta.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": points}))
    if with_zone_geojson:
        (out / "zonas.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": zones_fc}))
    return out


UNIFORM = "Talhão uniforme: nenhuma diferença de NDVI relativo acima de 0,05 entre zonas; recomenda-se 1 amostra composta."


def pdf_pages(path):
    reader = PdfReader(path)
    return [" ".join(page.extract_text().split()) for page in reader.pages]


def test_uniform_field_two_pages(tmp_path):
    path = report.write_guide(make_run(tmp_path / "run", 1, 10, UNIFORM))
    assert path.name == "guia-amostragem.pdf"
    p1, p2 = pdf_pages(path)
    assert "Guia de Amostragem de Solo por Zonas de Manejo" in p1
    assert "TALHÃO UNIFORME" in p1.upper() and UNIFORM in p1
    assert "Página 1 de 2" in p1 and "Página 2 de 2" in p2
    assert "Gerado por DBC Tech" in p2 and "CREA" in p2
    assert "-19.99930" in p2 and "P10" in p2
    assert "20% de nuvem sobre o talhão" in p2 and "pixels de nuvem e sombra descartados" in p2
    assert "não substitui análise de laboratório" in p2 and "sem validação agronômica" in p2
    assert "laudo" not in (p1 + p2).lower()


def test_three_zones_two_pages(tmp_path):
    path = report.write_guide(make_run(tmp_path / "run", 3, 10))
    p1, p2 = pdf_pages(path)
    assert "3 ZONAS DE MANEJO" in p1.upper()
    assert "recomenda-se coletar 3 amostras compostas" in p1
    assert "Safra 2025" in p1 and "n/d" in p1  # missing season mean is shown, not invented
    assert "P30" in p2 and "30 pontos" in p2 and "Z3" in p2
    assert "TALHÃO UNIFORME" not in p1.upper()
    assert "laudo" not in (p1 + p2).lower()


def test_max_points_still_two_pages(tmp_path):
    path = report.write_guide(make_run(tmp_path / "run", 5, 12))
    pages = pdf_pages(path)
    assert len(pages) == 2 and "P60" in pages[1] and "Gerado por DBC Tech" in pages[1]


def test_too_many_points_raises_clear_error(tmp_path):
    with pytest.raises(report.GuideCapacityError, match="até 60 pontos"):
        report.write_guide(make_run(tmp_path / "run", 4, 16))


def test_overflow_safety_net_detects_third_page(tmp_path, monkeypatch):
    """If the point cap were too generous, the renderer must refuse instead of clipping the page."""
    monkeypatch.setattr(report, "MAX_POINTS", 200)
    with pytest.raises(report.GuideCapacityError, match="3 páginas"):
        report.write_guide(make_run(tmp_path / "run", 4, 20))


@pytest.mark.parametrize("n,layout", [(1, "single"), (12, "single"), (13, "dense"), (40, "dense"), (60, "xdense")])
def test_points_layout(n, layout):
    assert report.points_layout(n) == layout


def test_missing_parameters_do_not_invent_numbers(tmp_path):
    run = make_run(tmp_path / "run", 1, 10, UNIFORM, with_zone_geojson=False)
    summary = json.loads((run / "resumo.json").read_text(encoding="utf-8"))
    del summary["parametros"], summary["talhao"], summary["cultura"]
    p1, p2 = pdf_pages(report.write_guide(run, summary))
    assert "no máximo" not in p2 and "filtradas pela nuvem sobre o talhão" in p2
    assert "Não informado" in p1 and "Soja" in p1  # crop parsed from the window label


def test_formatters():
    assert report.fmt(1234.5) == "1.234,50" and report.fmt(None) == "n/d"
    assert report.fmt_date("2026-02-17") == "17/02/2026"


def test_standalone_cli(tmp_path, monkeypatch, capsys):
    run = make_run(tmp_path / "run", 2, 10)
    monkeypatch.setattr(sys, "argv", ["soil-zones-guide", str(run)])
    report.main()
    assert (run / "guia-amostragem.pdf").exists()
    assert "guia-amostragem.pdf" in capsys.readouterr().out
