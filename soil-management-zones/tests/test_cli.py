import json
import sys

import numpy as np
import pytest
from shapely.geometry import Point, shape

from soil_zones import cli
from soil_zones.data import SceneSet


@pytest.fixture
def field_file(tmp_path):
    ring = [[-47.68, -15.98], [-47.62, -15.98], [-47.62, -15.92], [-47.68, -15.92], [-47.68, -15.98]]
    path = tmp_path / "field.geojson"
    path.write_text(json.dumps({"type": "Feature", "properties": {}, "geometry": {"type": "Polygon", "coordinates": [ring]}}))
    return path


@pytest.mark.parametrize("window", ["13-01/02-28", "12-01", "12-01/02-30", "abc/def"])
def test_invalid_window_exits_with_usage_error(monkeypatch, field_file, tmp_path, window):
    def no_network(*args, **kwargs):
        raise AssertionError("network access before window validation")

    monkeypatch.setattr(cli, "load_scenes", no_network)
    monkeypatch.setattr(sys, "argv", ["soil-zones", "--field", str(field_file), "--window", window, "--out", str(tmp_path / "o")])
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 2


@pytest.mark.parametrize("flag,value", [("--max-scene-cloud", "101"), ("--max-scene-cloud", "-1")])
def test_scene_cloud_range_validated(monkeypatch, field_file, flag, value):
    monkeypatch.setattr(sys, "argv", ["soil-zones", "--field", str(field_file), flag, value])
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 2


def test_uniform_notice():
    assert "uniforme" in cli.uniform_notice(3, 1, 0.05) and "0,05" in cli.uniform_notice(3, 1, 0.05)
    assert cli.uniform_notice(3, 2, 0.05) is None
    assert cli.uniform_notice(1, 1, 0.05) == "Zona única solicitada (--k 1); uniformidade não avaliada."


# ---- end-to-end with a synthetic raster (network boundary mocked) ---------------

def circle_polygon(lon0=-50.0, lat0=-20.0, radius_m=400.0, n=72):
    """Synthetic center-pivot circle; not a real field."""
    angles = np.linspace(0, 2 * np.pi, n, endpoint=False)
    dlon = radius_m / (111320 * np.cos(np.radians(lat0)))
    ring = [[lon0 + dlon * np.cos(a), lat0 + radius_m / 110574 * np.sin(a)] for a in angles]
    return {"type": "Polygon", "coordinates": [ring + [ring[0]]]}


def write_field(path, geometry):
    path.write_text(json.dumps({"type": "FeatureCollection",
                                "features": [{"type": "Feature", "properties": {}, "geometry": geometry}]}))
    return path


@pytest.fixture
def fake_scenes(monkeypatch):
    """Replace the Planetary Computer boundary with synthetic NDVI stacks.

    West third of the grid is persistently low (0.6 vs 0.8); a north-east patch is low only in
    the last season (an isolated bad year).
    """
    calls = {}

    def load_scenes(bbox, shape, seasons, window, max_field_cloud, field, max_scene_cloud, field_geometry):
        calls.update(bbox=bbox, shape=shape, seasons=seasons, window=window)
        rows, cols = shape
        stack = np.full((len(seasons), 2, rows, cols), 0.8, dtype=np.float32)
        stack[:, :, :, : cols // 3] = 0.6
        stack[-1, :, rows // 6: rows // 3, 2 * cols // 3: 5 * cols // 6] = 0.3
        records = [{"ano": s, "janela": "x", "cenas": []} for s in seasons]
        return SceneSet(stack, records, np.zeros((rows, cols, 3), np.uint8), "2026-01-15", "99XXX", 32722)

    monkeypatch.setattr(cli, "load_scenes", load_scenes)
    return calls


def run_cli(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["soil-zones", *map(str, args)])
    cli.main()


def test_end_to_end_outputs(monkeypatch, tmp_path, fake_scenes):
    out = tmp_path / "out"
    field = write_field(tmp_path / "f.geojson", circle_polygon())
    run_cli(monkeypatch, "--field", field, "--seasons", 3, "--out", out, "--subsamples", 6)
    summary = json.loads((out / "resumo.json").read_text(encoding="utf-8"))
    assert len(fake_scenes["seasons"]) == 3
    # Persistent west strip is a zone; the one-season patch is not.
    assert [z["zona"] for z in summary["zonas"]] == [1, 2]
    assert summary["zonas"][0]["ndvi_relativo_medio"] < 0.85 < summary["zonas"][1]["ndvi_relativo_medio"]
    assert summary["persistencia"] == {"safras": 3, "safras_exigidas": 2}
    assert summary["centro_pivo"]["origem"] == "ajuste de círculo"
    assert summary["centro_pivo"]["lon"] == pytest.approx(-50.0, abs=2e-4)
    assert summary["centro_pivo"]["lat"] == pytest.approx(-20.0, abs=2e-4)
    assert summary["area_poligono_ha"] == pytest.approx(np.pi * 400**2 / 1e4, rel=0.01)
    assert summary["pontos_coleta"] == 12 and all(z["subamostras"] == 6 for z in summary["zonas"])
    assert set(summary["zonas"][0]["ndvi_relativo_por_safra"]) == {str(s) for s in fake_scenes["seasons"]}
    assert "aviso" not in summary
    for name in ("zonas.png", "ndvi_relativo.png", "zonas.geojson", "pontos_coleta.geojson", "zonas_pontos.kml",
                 "shapefile.zip"):
        assert (out / name).stat().st_size > 0
    points = json.loads((out / "pontos_coleta.geojson").read_text(encoding="utf-8"))["features"]
    assert len(points) == 12 and all(p["properties"]["dist_borda"] >= 20 for p in points)
    center = Point(-50.0, -20.0)
    zones = {f["properties"]["zona"]: shape(f["geometry"]) for f in
             json.loads((out / "zonas.geojson").read_text(encoding="utf-8"))["features"]}
    for p in points:
        location = shape(p["geometry"])
        assert zones[p["properties"]["zona"]].contains(location)
        # Outside the 40 m pivot-center disk (approximate metric distance).
        dx = (location.x - center.x) * 111320 * np.cos(np.radians(-20.0))
        dy = (location.y - center.y) * 110574
        assert np.hypot(dx, dy) >= 40


def test_pdf_flag_writes_two_page_guide(monkeypatch, tmp_path, fake_scenes):
    from pypdf import PdfReader

    out = tmp_path / "out"
    field = write_field(tmp_path / "f.geojson", circle_polygon())
    run_cli(monkeypatch, "--field", field, "--out", out, "--subsamples", 6, "--pdf",
            "--field-name", "Pivô sintético", "--municipality", "Teste/XX")
    summary = json.loads((out / "resumo.json").read_text(encoding="utf-8"))
    assert summary["parametros"] == {"nuvem_max_talhao": 0.2, "nuvem_max_cena_pct": 60, "borda_talhao_m": 20,
                                     "raio_centro_m": 40}
    assert summary["talhao"] == {"nome": "Pivô sintético", "municipio": "Teste/XX"} and summary["cultura"] == "soja"
    reader = PdfReader(out / "guia-amostragem.pdf")
    text = " ".join(" ".join(page.extract_text().split()) for page in reader.pages)
    assert len(reader.pages) == 2
    assert "2 zonas de manejo" in text.lower() and "Pivô sintético" in text and "P12" in text


def test_no_pdf_without_flag(monkeypatch, tmp_path, fake_scenes):
    out = tmp_path / "out"
    run_cli(monkeypatch, "--field", write_field(tmp_path / "f.geojson", circle_polygon()), "--out", out)
    assert not (out / "guia-amostragem.pdf").exists()


def test_pdf_capacity_error_exits_1(monkeypatch, tmp_path, fake_scenes, capsys):
    field = write_field(tmp_path / "f.geojson", circle_polygon())
    with pytest.raises(SystemExit) as exc:
        run_cli(monkeypatch, "--field", field, "--out", tmp_path / "out", "--subsamples", 40, "--pdf")
    assert exc.value.code == 1 and "até 60 pontos" in capsys.readouterr().err


def test_area_cap_rejects_large_polygon_before_network(monkeypatch, tmp_path, capsys):
    def no_network(*args, **kwargs):
        raise AssertionError("network access before area check")

    monkeypatch.setattr(cli, "load_scenes", no_network)
    field = write_field(tmp_path / "big.geojson", circle_polygon(radius_m=1000))  # ~314 ha
    with pytest.raises(SystemExit) as exc:
        run_cli(monkeypatch, "--field", field)
    assert exc.value.code == 2
    err = capsys.readouterr().err
    assert "314 ha" in err and "200 ha" in err and "--max-area-ha" in err


def test_area_cap_is_configurable(monkeypatch, tmp_path, fake_scenes):
    field = write_field(tmp_path / "big.geojson", circle_polygon(radius_m=1000))
    run_cli(monkeypatch, "--field", field, "--max-area-ha", 400, "--out", tmp_path / "o", "--subsamples", 2)
    assert json.loads((tmp_path / "o" / "resumo.json").read_text())["area_poligono_ha"] > 300


def test_non_pivot_field_gets_notice(monkeypatch, tmp_path, fake_scenes):
    ring = [[-50.004, -20.002], [-49.996, -20.002], [-49.996, -19.998], [-50.004, -19.998], [-50.004, -20.002]]
    field = write_field(tmp_path / "rect.geojson", {"type": "Polygon", "coordinates": [ring]})
    run_cli(monkeypatch, "--field", field, "--out", tmp_path / "o", "--subsamples", 2)
    summary = json.loads((tmp_path / "o" / "resumo.json").read_text())
    assert summary["centro_pivo"] is None and "--pivot-center" in summary["aviso"]


def test_explicit_pivot_center(monkeypatch, tmp_path, fake_scenes):
    field = write_field(tmp_path / "f.geojson", circle_polygon())
    run_cli(monkeypatch, "--field", field, "--out", tmp_path / "o", "--pivot-center=-50.001,-20.0005")
    center = json.loads((tmp_path / "o" / "resumo.json").read_text())["centro_pivo"]
    assert center["origem"] == "informado"
    assert (center["lon"], center["lat"]) == pytest.approx((-50.001, -20.0005), abs=1e-4)


def test_single_season_notice(monkeypatch, tmp_path, fake_scenes):
    field = write_field(tmp_path / "f.geojson", circle_polygon())
    run_cli(monkeypatch, "--field", field, "--out", tmp_path / "o", "--seasons", 1)
    summary = json.loads((tmp_path / "o" / "resumo.json").read_text())
    assert "persistência" in summary["aviso"]


def test_processing_error_exits_1(monkeypatch, tmp_path):
    def failing(*args, **kwargs):
        raise ValueError("catalog down")

    monkeypatch.setattr(cli, "load_scenes", failing)
    field = write_field(tmp_path / "f.geojson", circle_polygon())
    with pytest.raises(SystemExit) as exc:
        run_cli(monkeypatch, "--field", field, "--out", tmp_path / "o")
    assert exc.value.code == 1


@pytest.mark.parametrize("args", [["--pivot-center", "abc"], ["--pivot-center", "200,0"], ["--subsamples", "0"],
                                  ["--max-area-ha", "0"], ["--min-persistence", "0"], ["--min-persistence", "1.5"],
                                  ["--subsample-edge-m", "-1"]])
def test_new_options_validated(monkeypatch, field_file, args):
    with pytest.raises(SystemExit) as exc:
        run_cli(monkeypatch, "--field", field_file, *args)
    assert exc.value.code == 2


def test_multipolygon_rejected(monkeypatch, tmp_path):
    path = tmp_path / "m.geojson"
    path.write_text(json.dumps({"type": "Feature", "geometry": {"type": "MultiPolygon", "coordinates": []}}))
    with pytest.raises(SystemExit) as exc:
        run_cli(monkeypatch, "--field", path)
    assert exc.value.code == 2


@pytest.mark.parametrize("geometry,expected", [
    ({"type": "Polygon", "coordinates": [[[0, 0], [0.01, 0], [0.01, 0.01], [0, 0.01], [0, 0]]]}, 111320 * 110574e-8),
    ({"type": "Polygon", "coordinates": [[[0, 0], [0.01, 0], [0.01, 0.01], [0, 0.01], [0, 0]],
                                         [[0.004, 0.004], [0.006, 0.004], [0.006, 0.006], [0.004, 0.006], [0.004, 0.004]]]},
     111320 * 110574e-8 * 0.96),
])
def test_polygon_area_ha(geometry, expected):
    assert cli.polygon_area_ha(geometry) == pytest.approx(expected, rel=1e-3)
