import json
import zipfile
from xml.etree import ElementTree as ET

import numpy as np
import pytest
import shapefile
from rasterio.transform import from_bounds
from shapely.geometry import shape

from soil_zones import export
from soil_zones.processing import SamplePoint

KML = {"k": export.KML_NS}
# Synthetic 10x10 grid of 0.001 degree pixels; not a real field.
TRANSFORM = from_bounds(-50.01, -20.01, -50.0, -20.0, 10, 10)


@pytest.fixture
def layers():
    zones = np.zeros((10, 10), np.int16)
    zones[1:9, 1:5] = 1
    zones[1:9, 5:9] = 2
    zones[4:6, 7] = 1  # second, detached patch of zone 1 inside zone 2 (makes a hole)
    attributes = {1: {"area_ha": 4.0, "ndvi_rel": 0.91}, 2: {"area_ha": 3.0, "ndvi_rel": 1.08}}
    points = [SamplePoint(1, 1, 3, 2, 2.0), SamplePoint(1, 2, 7, 3, 1.0), SamplePoint(2, 1, 2, 6, 1.0)]
    return (zones, export.zone_features(zones, TRANSFORM, attributes),
            export.point_features(points, TRANSFORM, pixel_size=10))


def test_zone_features_match_raster(layers):
    zones, zone_features, _ = layers
    assert [f["properties"]["zona"] for f in zone_features] == [1, 2]
    geometries = {f["properties"]["zona"]: shape(f["geometry"]) for f in zone_features}
    pixel_area = 0.001 ** 2
    for zone, geometry in geometries.items():
        assert geometry.is_valid and geometry.geom_type == "MultiPolygon"
        assert geometry.area == pytest.approx((zones == zone).sum() * pixel_area)
    assert len(geometries[1].geoms) == 2
    assert len(geometries[2].geoms[0].interiors) == 1
    assert zone_features[1]["properties"] == {"zona": 2, "area_ha": 3.0, "ndvi_rel": 1.08}


def test_point_features_at_pixel_centers(layers):
    _, _, points = layers
    assert points[0]["geometry"]["coordinates"] == pytest.approx([-50.01 + 0.0025, -20.0 - 0.0035])
    assert points[0]["properties"] == {"zona": 1, "subamostra": 1, "dist_borda": 20.0}


def test_geojson_roundtrip(tmp_path, layers):
    _, zones, points = layers
    paths = export.export_all(tmp_path, zones, points)
    assert [p.name for p in paths] == ["zonas.geojson", "pontos_coleta.geojson", "zonas_pontos.kml", "shapefile.zip"]
    loaded = json.loads((tmp_path / "zonas.geojson").read_text(encoding="utf-8"))
    assert loaded["type"] == "FeatureCollection"
    for original, read in zip(zones, loaded["features"]):
        assert shape(read["geometry"]).equals(shape(original["geometry"]))
        assert read["properties"] == original["properties"]
    loaded = json.loads((tmp_path / "pontos_coleta.geojson").read_text(encoding="utf-8"))
    assert [f["properties"]["subamostra"] for f in loaded["features"]] == [1, 2, 1]


def _kml_polygon(element):
    outer = element.find("k:outerBoundaryIs/k:LinearRing/k:coordinates", KML).text
    inner = [e.text for e in element.findall("k:innerBoundaryIs/k:LinearRing/k:coordinates", KML)]
    parse = lambda text: [tuple(map(float, c.split(","))) for c in text.split()]
    return parse(outer), [parse(t) for t in inner]


def test_kml_roundtrip(tmp_path, layers):
    from shapely.geometry import MultiPolygon, Polygon

    _, zones, points = layers
    path = export.write_kml(tmp_path / "out.kml", zones, points)
    root = ET.parse(path).getroot()
    zone_folder, point_folder = root.findall("k:Document/k:Folder", KML)
    placemarks = zone_folder.findall("k:Placemark", KML)
    assert [p.find("k:name", KML).text for p in placemarks] == ["Z1", "Z2"]
    for original, placemark in zip(zones, placemarks):
        polygons = [Polygon(*_kml_polygon(e)) for e in placemark.findall("k:MultiGeometry/k:Polygon", KML)]
        # KML coordinates are written with 7 decimals (~1 cm).
        assert MultiPolygon(polygons).symmetric_difference(shape(original["geometry"])).area < 1e-12
        data = {d.get("name"): d.find("k:value", KML).text for d in placemark.findall("k:ExtendedData/k:Data", KML)}
        assert data == {k: str(v) for k, v in original["properties"].items()}
    marks = point_folder.findall("k:Placemark", KML)
    assert [m.find("k:name", KML).text for m in marks] == ["Z1-1", "Z1-2", "Z2-1"]
    lon, lat = map(float, marks[2].find("k:Point/k:coordinates", KML).text.split(","))
    assert (lon, lat) == pytest.approx(points[2]["geometry"]["coordinates"], abs=1e-7)


def test_shapefile_zip_roundtrip(tmp_path, layers):
    _, zones, points = layers
    path = export.write_shapefile_zip(tmp_path / "shp.zip", zones, points)
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        assert names == {f"{layer}.{ext}" for layer in ("zonas", "pontos_coleta") for ext in ("shp", "shx", "dbf", "prj")}
        archive.extractall(tmp_path / "x")
    assert "WGS_1984" in (tmp_path / "x" / "zonas.prj").read_text()
    with shapefile.Reader(str(tmp_path / "x" / "zonas.shp")) as reader:
        assert reader.shapeType == shapefile.POLYGON
        for original, record in zip(zones, reader.iterShapeRecords()):
            assert shape(record.shape.__geo_interface__).equals(shape(original["geometry"]))
            assert record.record.as_dict() == pytest.approx(original["properties"])
    with shapefile.Reader(str(tmp_path / "x" / "pontos_coleta.shp")) as reader:
        assert reader.shapeType == shapefile.POINT
        assert len(reader) == 3
        for original, record in zip(points, reader.iterShapeRecords()):
            assert list(record.shape.points[0]) == pytest.approx(original["geometry"]["coordinates"])
            assert record.record.as_dict() == pytest.approx(original["properties"])


def test_empty_layers_still_export(tmp_path):
    paths = export.export_all(tmp_path, [], [])
    assert all(p.exists() for p in paths)
    assert json.loads(paths[0].read_text())["features"] == []
