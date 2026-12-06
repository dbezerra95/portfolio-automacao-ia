"""Interface de linha de comando e exportação dos resultados."""
import argparse
import json
import math
from datetime import date
from pathlib import Path

import numpy as np
from rasterio.features import geometry_mask
from rasterio.transform import from_bounds, rowcol, xy

from .data import CROP_WINDOWS, _parse_md, completed_seasons, load_scenes
from .export import export_all, point_features, zone_features
from .processing import (
    classify,
    pivot_center,
    relative_ndvi,
    required_seasons,
    sampling_points,
    seasonal_relative_ndvi,
    usable_field,
    zone_season_means,
)
from .rendering import render
from .report import GuideCapacityError, write_guide

M_PER_DEG_LAT = 110574
M_PER_DEG_LON_EQUATOR = 111320


def polygon_area_ha(geometry: dict) -> float:
    """Approximate area of a lon/lat polygon (holes subtracted), using a local equirectangular scale."""
    rings = [np.asarray(ring, dtype=float) for ring in geometry["coordinates"]]
    lat0 = math.radians(float(np.mean(rings[0][:, 1])))
    areas = []
    for ring in rings:
        x = ring[:, 0] * M_PER_DEG_LON_EQUATOR * math.cos(lat0)
        y = ring[:, 1] * M_PER_DEG_LAT
        areas.append(abs(float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))) / 2)
    return (areas[0] - sum(areas[1:])) / 10000


def parse_pivot_center(value: str) -> str | tuple[float, float]:
    """`auto`, `none` or `LON,LAT`."""
    if value in ("auto", "none"):
        return value
    try:
        lon, lat = (float(v) for v in value.split(","))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("use auto, none ou LON,LAT") from exc
    if not (-180 <= lon <= 180 and -90 <= lat <= 90):
        raise argparse.ArgumentTypeError("longitude/latitude fora do intervalo")
    return lon, lat


def uniform_notice(k: int, n_zones: int, min_delta: float) -> str | None:
    """Aviso de talhão uniforme, só quando é um achado real (k > 1 e uma única zona)."""
    if k == 1:
        return "Zona única solicitada (--k 1); uniformidade não avaliada."
    if n_zones == 1:
        delta = f"{min_delta:.2f}".replace(".", ",")
        return (f"Talhão uniforme: nenhuma diferença de NDVI relativo acima de {delta} entre zonas; "
                "recomenda-se 1 amostra composta.")
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Zonas de manejo por NDVI relativo")
    parser.add_argument("--field", type=Path, required=True)
    parser.add_argument("--seasons", type=int, default=3)
    parser.add_argument("--k", type=int, default=3)
    parser.add_argument("--crop", choices=sorted(CROP_WINDOWS), default="soja")
    parser.add_argument("--window", help="Janela da safra MM-DD/MM-DD (substitui --crop)")
    parser.add_argument("--max-field-cloud", type=float, default=0.2, help="Fração máxima de nuvem dentro do talhão (0 a 1)")
    parser.add_argument("--max-scene-cloud", type=float, default=60, help="Nuvem máxima da cena inteira, em %% (0 a 100)")
    parser.add_argument("--min-zone-delta", type=float, default=0.05, help="Diferença mínima de NDVI relativo entre zonas vizinhas")
    parser.add_argument("--out", type=Path, default=Path("out"))
    parser.add_argument("--center-radius-m", type=float, default=40)
    parser.add_argument("--edge-buffer-m", type=float, default=20)
    parser.add_argument("--min-patch-area-m2", type=float, default=2500)
    parser.add_argument("--pivot-center", type=parse_pivot_center, default="auto",
                        help="Centro do pivô: auto (ajuste de círculo no limite), none ou LON,LAT")
    parser.add_argument("--max-area-ha", type=float, default=200, help="Área máxima aceita para o polígono, em ha")
    parser.add_argument("--subsamples", type=int, default=10, help="Subamostras por amostra composta (por zona)")
    parser.add_argument("--subsample-edge-m", type=float, default=20,
                        help="Distância mínima das subamostras até o limite da zona, em metros")
    parser.add_argument("--min-persistence", type=float, default=2 / 3,
                        help="Fração das safras em que duas zonas vizinhas precisam diferir (0 a 1)")
    parser.add_argument("--pdf", action="store_true",
                        help="Também gera guia-amostragem.pdf (Guia de Amostragem, 2 páginas A4)")
    parser.add_argument("--field-name", help="Nome do talhão exibido no guia (opcional)")
    parser.add_argument("--municipality", help="Município/UF exibido no guia (opcional)")
    args = parser.parse_args()
    if args.seasons < 1 or args.k < 1 or args.subsamples < 1:
        parser.error("--seasons, --k e --subsamples devem ser positivos")
    if min(args.center_radius_m, args.edge_buffer_m, args.min_patch_area_m2, args.subsample_edge_m) < 0:
        parser.error("distâncias e áreas não podem ser negativas")
    if args.max_area_ha <= 0:
        parser.error("--max-area-ha deve ser positivo")
    if not 0 < args.min_persistence <= 1:
        parser.error("--min-persistence deve estar entre 0 (exclusivo) e 1")
    if not 0 <= args.max_field_cloud <= 1:
        parser.error("--max-field-cloud deve estar entre 0 e 1")
    if not 0 <= args.max_scene_cloud <= 100:
        parser.error("--max-scene-cloud deve estar entre 0 e 100")
    if args.min_zone_delta < 0:
        parser.error("--min-zone-delta não pode ser negativo")
    if args.window:
        parts = args.window.split("/")
        if len(parts) != 2:
            parser.error("--window deve ter o formato MM-DD/MM-DD")
        try:
            for part in parts:
                _parse_md(part)
        except ValueError as exc:
            parser.error(f"--window: {exc}")
        window, window_label = (parts[0], parts[1]), f"personalizada: {parts[0]} a {parts[1]}"
        crop = None
    else:
        window = CROP_WINDOWS[args.crop]
        window_label = f"{args.crop}: {window[0]} a {window[1]}"
        crop = args.crop
    geo = json.loads(args.field.read_text(encoding="utf-8"))
    if geo.get("type") == "FeatureCollection" and len(geo.get("features", [])) == 1:
        geometry = geo["features"][0]["geometry"]
    elif geo.get("type") == "Feature":
        geometry = geo["geometry"]
    else:
        parser.error("O arquivo deve conter um único polígono GeoJSON")
    if geometry["type"] != "Polygon":
        parser.error("O talhão deve ser um polígono GeoJSON em longitude/latitude")
    area_ha = polygon_area_ha(geometry)
    if area_ha > args.max_area_ha:
        parser.error(f"O talhão tem {area_ha:.0f} ha, acima do limite de {args.max_area_ha:g} ha. "
                     "Divida o polígono ou ajuste --max-area-ha.")
    coordinates = np.array([p for ring in geometry["coordinates"] for p in ring])
    left, bottom = coordinates.min(axis=0)
    right, top = coordinates.max(axis=0)
    dx, dy = (right - left) * .1, (top - bottom) * .1
    bbox = (left - dx, bottom - dy, right + dx, top + dy)
    width_m = (bbox[2] - bbox[0]) * 111320 * math.cos(math.radians((top + bottom) / 2))
    height_m = (bbox[3] - bbox[1]) * 110574
    # Square pixels in the exported map, with a square bounding box.
    side = max(width_m, height_m)
    cx, cy = (left + right) / 2, (bottom + top) / 2
    hx = side / (2 * 111320 * math.cos(math.radians(cy)))
    hy = side / (2 * 110574)
    bbox = (cx - hx, cy - hy, cx + hx, cy + hy)
    size = max(1, math.ceil(side / 10))
    shape = (size, size)
    transform = from_bounds(*bbox, size, size)
    field = geometry_mask([geometry], out_shape=shape, transform=transform, invert=True)
    if not field.any():
        parser.error("O polígono não cobre pixels na resolução de análise")
    pixel_size = side / size
    if args.pivot_center == "auto":
        center = pivot_center(field)
    elif args.pivot_center == "none":
        center = None
    else:
        row, col = rowcol(transform, *args.pivot_center, op=float)
        center = (float(row) - 0.5, float(col) - 0.5)
    try:
        seasons = completed_seasons(args.seasons, *window, today=date.today())
        loaded = load_scenes(bbox, shape, seasons, window, args.max_field_cloud, field,
                              max_scene_cloud=args.max_scene_cloud, field_geometry=geometry)
        scenes, records, rgb, rgb_date = loaded.scenes, loaded.records, loaded.rgb, loaded.rgb_date
        seasonal = seasonal_relative_ndvi(scenes, field)
        index = relative_ndvi(scenes, field, seasonal)
        usable = usable_field(field, pixel_size, args.center_radius_m, args.edge_buffer_m, center)
        zones = classify(index, usable, args.k, max(1, math.ceil(args.min_patch_area_m2 / pixel_size**2)),
                         args.min_zone_delta, seasonal, args.min_persistence)
    except Exception as exc:  # noqa: BLE001 - CLI boundary: report any data or network failure and exit 1
        parser.exit(1, f"Erro ao obter ou processar imagens: {exc}\n")
    points = sampling_points(zones, args.subsamples, args.subsample_edge_m / pixel_size, index)
    args.out.mkdir(parents=True, exist_ok=True)
    render(rgb, index, zones, points, str(args.out), [record["ano"] for record in records])
    total = int((zones > 0).sum())
    pixel_ha = pixel_size ** 2 / 10000
    per_season = zone_season_means(zones, seasonal)
    years = [record["ano"] for record in records]
    zone_summary = []
    for z in np.unique(zones[zones > 0]):
        count = int((zones == z).sum())
        zone_summary.append({
            "zona": int(z), "area_ha": round(count * pixel_ha, 2),
            "percentual_area_mapeada": round(100 * count / total, 2),
            "ndvi_relativo_medio": round(float(index[zones == z].mean()), 4),
            "ndvi_relativo_por_safra": dict(zip(map(str, years), per_season[int(z)])),
            "subamostras": sum(1 for p in points if p.zone == z)})
    if center is None:
        center_info = None
    else:
        lon, lat = xy(transform, center[0], center[1])
        center_info = {"lon": round(float(lon), 7), "lat": round(float(lat), 7),
                       "origem": "informado" if isinstance(args.pivot_center, tuple) else "ajuste de círculo"}
    summary = {"fonte": "Sentinel-2 L2A / Microsoft Planetary Computer", "janela_safra": window_label, "tile_mgrs": loaded.tile, "epsg": loaded.epsg,
               "cultura": crop, "diferenca_minima_zonas": args.min_zone_delta,
               "persistencia": {"safras": len(years), "safras_exigidas": required_seasons(len(years), args.min_persistence)},
               "centro_pivo": center_info, "safras": records,
               "data_cor_real": rgb_date, "resolucao_m": pixel_size, "area_poligono_ha": round(area_ha, 2),
               "area_talhao_ha": round(int(field.sum()) * pixel_ha, 2),
               "area_mapeada_ha": round(total * pixel_ha, 2), "zonas": zone_summary,
               "amostragem": {"subamostras_por_zona": args.subsamples, "distancia_borda_m": args.subsample_edge_m},
               "pontos_coleta": len(points),
               "parametros": {"nuvem_max_talhao": args.max_field_cloud, "nuvem_max_cena_pct": args.max_scene_cloud,
                              "borda_talhao_m": args.edge_buffer_m,
                              "raio_centro_m": args.center_radius_m if center is not None else None},
               "talhao": {"nome": args.field_name, "municipio": args.municipality}}
    notices = [n for n in (uniform_notice(args.k, len(zone_summary), args.min_zone_delta),) if n]
    if len(years) == 1:
        notices.append("Apenas uma safra: persistência das zonas não avaliada.")
    if center is None and args.pivot_center == "auto":
        notices.append("Limite não parece um pivô circular; centro do pivô não excluído (use --pivot-center LON,LAT).")
    if notices:
        summary["aviso"] = " ".join(notices)
    (args.out / "resumo.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    attributes = {z["zona"]: {"area_ha": z["area_ha"], "ndvi_rel": z["ndvi_relativo_medio"]} for z in zone_summary}
    export_all(args.out, zone_features(zones, transform, attributes), point_features(points, transform, pixel_size))
    if args.pdf:
        try:
            write_guide(args.out, summary)
        except GuideCapacityError as exc:
            parser.exit(1, f"Erro ao gerar o guia em PDF: {exc}\n")
    print(f"{len(zone_summary)} zonas, {len(points)} subamostras; {total * pixel_ha:.1f} ha mapeados em {args.out}")
