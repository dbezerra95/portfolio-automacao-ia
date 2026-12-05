import json
import sys

import pytest

from soil_zones import cli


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
