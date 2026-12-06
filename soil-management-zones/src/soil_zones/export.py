"""Export zones and sampling points as GeoJSON, KML and zipped shapefile (WGS84 lon/lat)."""
import io
import json
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
import shapefile
from rasterio.features import shapes
from rasterio.transform import Affine, xy
from shapely.geometry import MultiPolygon, mapping, shape
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

from .processing import SamplePoint

# ESRI WKT for WGS84, the CRS of every exported geometry.
WGS84_PRJ = ('GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",SPHEROID["WGS_1984",6378137.0,298.257223563]],'
             'PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]]')
KML_NS = "http://www.opengis.net/kml/2.2"
# KML colors are aabbggrr; same palette as the PNG map.
ZONE_COLORS = ["2d3cd2", "37b5eb", "50912d", "c3784a", "b450aa"]


def zone_features(zones: np.ndarray, transform: Affine, attributes: dict[int, dict]) -> list[dict]:
    """One GeoJSON MultiPolygon feature per zone, with `attributes[zone]` as extra properties."""
    parts: dict[int, list] = {}
    for geometry, value in shapes(zones.astype(np.int16), mask=zones > 0, transform=transform, connectivity=4):
        parts.setdefault(int(value), []).append(shape(geometry))
    features = []
    for zone in sorted(parts):
        merged = unary_union(parts[zone])
        polygons = list(merged.geoms) if hasattr(merged, "geoms") else [merged]
        geometry = MultiPolygon([orient(p) for p in polygons])
        features.append({"type": "Feature", "geometry": mapping(geometry),
                         "properties": {"zona": zone, **attributes.get(zone, {})}})
    return features


def point_features(points: list[SamplePoint], transform: Affine, pixel_size: float) -> list[dict]:
    """GeoJSON Point features at the pixel centers of the subsample locations."""
    features = []
    for point in points:
        lon, lat = xy(transform, point.row, point.col)
        features.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [float(lon), float(lat)]},
                         "properties": {"zona": point.zone, "subamostra": point.subsample,
                                        "dist_borda": round(point.edge_distance * pixel_size, 1)}})
    return features


def write_geojson(path: Path, features: list[dict]) -> Path:
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False, indent=2),
                    encoding="utf-8")
    return path


def _coords(ring) -> str:
    return " ".join(f"{x:.7f},{y:.7f}" for x, y in ring)


def _extended_data(placemark: ET.Element, properties: dict) -> None:
    extended = ET.SubElement(placemark, "ExtendedData")
    for key, value in properties.items():
        data = ET.SubElement(extended, "Data", name=key)
        ET.SubElement(data, "value").text = str(value)


def write_kml(path: Path, zones: list[dict], points: list[dict]) -> Path:
    """Single KML document with a folder of zone polygons and a folder of subsample points."""
    ET.register_namespace("", KML_NS)
    kml = ET.Element("kml", xmlns=KML_NS)
    document = ET.SubElement(kml, "Document")
    ET.SubElement(document, "name").text = "Zonas de manejo"
    for i, color in enumerate(ZONE_COLORS, start=1):
        style = ET.SubElement(document, "Style", id=f"zona{i}")
        ET.SubElement(ET.SubElement(style, "LineStyle"), "color").text = f"ff{color}"
        ET.SubElement(ET.SubElement(style, "PolyStyle"), "color").text = f"80{color}"
    folder = ET.SubElement(document, "Folder")
    ET.SubElement(folder, "name").text = "Zonas"
    for feature in zones:
        zone = feature["properties"]["zona"]
        placemark = ET.SubElement(folder, "Placemark")
        ET.SubElement(placemark, "name").text = f"Z{zone}"
        ET.SubElement(placemark, "styleUrl").text = f"#zona{(zone - 1) % len(ZONE_COLORS) + 1}"
        _extended_data(placemark, feature["properties"])
        multi = ET.SubElement(placemark, "MultiGeometry")
        for polygon in feature["geometry"]["coordinates"]:
            element = ET.SubElement(multi, "Polygon")
            for i, ring in enumerate(polygon):
                boundary = ET.SubElement(element, "outerBoundaryIs" if i == 0 else "innerBoundaryIs")
                ET.SubElement(ET.SubElement(boundary, "LinearRing"), "coordinates").text = _coords(ring)
    folder = ET.SubElement(document, "Folder")
    ET.SubElement(folder, "name").text = "Pontos de coleta"
    for feature in points:
        props = feature["properties"]
        placemark = ET.SubElement(folder, "Placemark")
        ET.SubElement(placemark, "name").text = f"Z{props['zona']}-{props['subamostra']}"
        _extended_data(placemark, props)
        ET.SubElement(ET.SubElement(placemark, "Point"), "coordinates").text = _coords([feature["geometry"]["coordinates"]])
    ET.indent(kml)
    ET.ElementTree(kml).write(path, encoding="utf-8", xml_declaration=True)
    return path


def _shapefile_bytes(shape_type: int, fields: list[tuple], features: list[dict], add_geometry) -> dict[str, bytes]:
    shp, shx, dbf = io.BytesIO(), io.BytesIO(), io.BytesIO()
    with shapefile.Writer(shp=shp, shx=shx, dbf=dbf, shapeType=shape_type) as writer:
        for field in fields:
            writer.field(*field)
        for feature in features:
            add_geometry(writer, feature["geometry"])
            writer.record(*(feature["properties"][f[0]] for f in fields))
    return {"shp": shp.getvalue(), "shx": shx.getvalue(), "dbf": dbf.getvalue(), "prj": WGS84_PRJ.encode()}


def _add_polygon(writer: shapefile.Writer, geometry: dict) -> None:
    # Shapefile rings: exterior clockwise, holes counterclockwise (opposite of GeoJSON).
    rings = []
    for polygon in shape(geometry).geoms:
        oriented = orient(polygon, sign=-1.0)
        rings.append(list(oriented.exterior.coords))
        rings.extend(list(interior.coords) for interior in oriented.interiors)
    writer.poly(rings)


def write_shapefile_zip(path: Path, zones: list[dict], points: list[dict]) -> Path:
    """Zip with zonas.{shp,shx,dbf,prj} and pontos_coleta.{shp,shx,dbf,prj}."""
    layers = {
        "zonas": _shapefile_bytes(shapefile.POLYGON, [("zona", "N", 4, 0), ("area_ha", "N", 12, 2), ("ndvi_rel", "N", 8, 4)],
                                  zones, _add_polygon),
        "pontos_coleta": _shapefile_bytes(shapefile.POINT, [("zona", "N", 4, 0), ("subamostra", "N", 4, 0),
                                                             ("dist_borda", "N", 8, 1)],
                                          points, lambda w, g: w.point(*g["coordinates"])),
    }
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, files in layers.items():
            for extension, content in files.items():
                archive.writestr(f"{name}.{extension}", content)
    return path


def export_all(out: Path, zones: list[dict], points: list[dict]) -> list[Path]:
    """Write every format into `out` and return the created paths."""
    return [write_geojson(out / "zonas.geojson", zones), write_geojson(out / "pontos_coleta.geojson", points),
            write_kml(out / "zonas_pontos.kml", zones, points), write_shapefile_zip(out / "shapefile.zip", zones, points)]
