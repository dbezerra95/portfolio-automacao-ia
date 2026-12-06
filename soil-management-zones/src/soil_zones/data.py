"""Consulta ao catálogo público e leitura das bandas Sentinel-2 L2A."""
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

import numpy as np
import planetary_computer
import rasterio
from pystac_client import Client
from rasterio.enums import Resampling
from rasterio.transform import from_bounds
from rasterio.vrt import WarpedVRT
from shapely.geometry import box
from shapely.geometry import shape as to_shape

STAC = "https://planetarycomputer.microsoft.com/api/stac/v1"

# Defaults for the Cerrado (GO/DF) reproductive peak; approximate, override with --window.
CROP_WINDOWS: dict[str, tuple[str, str]] = {"soja": ("12-01", "02-28"), "milho-safrinha": ("03-15", "05-31")}

# ESA introduced the BOA reflectance offset with processing baseline 04.00 (2022-01-25).
BOA_BASELINE = (4, 0)
BOA_DATE = date(2022, 1, 25)
BOA_OFFSET = -1000
QUANTIFICATION = 10000.0
MAX_SCENES_PER_SEASON = 6


@dataclass
class SceneSet:
    """Resultado de load_scenes."""
    scenes: np.ndarray
    records: list[dict]
    rgb: np.ndarray
    rgb_date: str
    tile: str
    epsg: int | None


def boa_offset(properties: dict, acquired: date) -> int:
    """Offset de reflectância de superfície (BOA_ADD_OFFSET) conforme a baseline de processamento."""
    match = re.fullmatch(r"(\d+)\.(\d+)", str(properties.get("s2:processing_baseline", "")).strip())
    if match:
        return BOA_OFFSET if (int(match[1]), int(match[2])) >= BOA_BASELINE else 0
    return BOA_OFFSET if acquired >= BOA_DATE else 0


def ndvi_from_dn(red: np.ndarray, nir: np.ndarray, scl: np.ndarray, offset: int) -> np.ndarray:
    """NDVI a partir de DN L2A; NaN em nuvem/sombra, nodata (DN 0) ou reflectância não positiva após o offset."""
    red_r = (red.astype(np.float64) + offset) / QUANTIFICATION
    nir_r = (nir.astype(np.float64) + offset) / QUANTIFICATION
    total = red_r + nir_r
    valid = np.isin(scl, [4, 5]) & (red > 0) & (nir > 0) & (red_r > 0) & (nir_r > 0)
    ndvi = np.full(red.shape, np.nan, dtype=np.float32)
    ndvi[valid] = ((nir_r - red_r)[valid] / total[valid]).astype(np.float32)
    return ndvi


def _parse_md(value: str) -> tuple[int, int]:
    match = re.fullmatch(r"(\d{2})-(\d{2})", value)
    if not match:
        raise ValueError(f"Data inválida '{value}'; use o formato MM-DD")
    month, day = int(match[1]), int(match[2])
    try:
        date(2000, month, day)
    except ValueError as exc:
        raise ValueError(f"Data inválida '{value}'; use o formato MM-DD") from exc
    return month, day


def _safe_date(year: int, month: int, day: int) -> date:
    try:
        return date(year, month, day)
    except ValueError:  # 02-29 in a non-leap year
        return date(year, month, 28)


def season_window(season: int, start_md: str, end_md: str) -> tuple[date, date]:
    """Janela da safra; `season` é o ano civil em que ela termina."""
    start, end = _parse_md(start_md), _parse_md(end_md)
    start_year = season - 1 if start > end else season
    return _safe_date(start_year, *start), _safe_date(season, *end)


def completed_seasons(n: int, start_md: str, end_md: str, today: date) -> list[int]:
    """As últimas n safras cuja janela já terminou, em ordem crescente."""
    season = today.year
    while season_window(season, start_md, end_md)[1] >= today:
        season -= 1
    return list(range(season - n + 1, season + 1))


def item_epsg(item: Any) -> int | None:
    """EPSG nativo do item (proj:epsg ou proj:code)."""
    props = item.properties
    if props.get("proj:epsg") is not None:
        return int(props["proj:epsg"])
    match = re.fullmatch(r"EPSG:(\d+)", str(props.get("proj:code", "")))
    return int(match[1]) if match else None


def _covers(item: Any, bbox: tuple[float, float, float, float], field_geometry: dict | None = None) -> bool:
    """O footprint do item contém o polígono do talhão (ou o bbox, se não houver polígono)."""
    target = to_shape(field_geometry) if field_geometry else box(*bbox)
    return bool(item.geometry) and to_shape(item.geometry).contains(target)


def select_tile(items_by_season: dict[int, list], bbox: tuple[float, float, float, float],
                field_geometry: dict | None = None) -> str:
    """Tile MGRS que cobre o talhão inteiro com ao menos duas cenas em todas as safras.

    Entre os elegíveis, vence o de mais itens no total (empate: menor ordem lexicográfica).
    """
    per_season = {season: Counter(i.properties["s2:mgrs_tile"] for i in items
                                  if i.properties.get("s2:mgrs_tile") and _covers(i, bbox, field_geometry))
                  for season, items in items_by_season.items()}
    tiles = set().union(*per_season.values()) if per_season else set()
    if not tiles:
        raise ValueError("Nenhum tile Sentinel-2 cobre o talhão inteiro; mosaico não suportado")
    eligible = {t: sum(c[t] for c in per_season.values()) for t in tiles if all(c[t] >= 2 for c in per_season.values())}
    if not eligible:
        raise ValueError("Nenhum tile Sentinel-2 cobre o talhão com ao menos duas cenas em todas as safras; mosaico não suportado")
    return min(eligible, key=lambda tile: (-eligible[tile], tile))


def read_band(href: str, bbox: tuple[float, float, float, float], shape: tuple[int, int]) -> np.ndarray:
    """Lê uma banda reamostrada (vizinho mais próximo) para a grade do talhão."""
    transform = from_bounds(*bbox, shape[1], shape[0])
    with rasterio.open(href) as src, WarpedVRT(src, crs="EPSG:4326", transform=transform, width=shape[1],
                                               height=shape[0], resampling=Resampling.nearest) as vrt:
        return vrt.read(1)


def read_rgb(href: str, bbox: tuple[float, float, float, float], shape: tuple[int, int]) -> np.ndarray:
    """Lê o asset visual (cor real) na grade do talhão."""
    transform = from_bounds(*bbox, shape[1], shape[0])
    with rasterio.open(href) as src, WarpedVRT(src, crs="EPSG:4326", transform=transform, width=shape[1],
                                               height=shape[0]) as vrt:
        return np.moveaxis(vrt.read([1, 2, 3]), 0, -1)


def _pick_scenes(items: list, bbox, shape, field: np.ndarray, max_field_cloud: float):
    """Até seis datas distintas, menos nubladas primeiro, descartando nuvem dentro do talhão."""
    accepted, dates = [], set()
    for item in sorted(items, key=lambda i: i.properties.get("eo:cloud_cover", 100)):
        day = item.datetime.date()
        if day in dates:
            continue
        scl = read_band(item.assets["SCL"].href, bbox, shape)
        if (~np.isin(scl, [4, 5]))[field].mean() > max_field_cloud:
            continue
        dates.add(day)
        accepted.append((item, scl))
        if len(accepted) == MAX_SCENES_PER_SEASON:
            break
    return accepted


def load_scenes(bbox: tuple[float, float, float, float], shape: tuple[int, int], seasons: list[int],
                window: tuple[str, str], max_field_cloud: float = 0.2, field: np.ndarray | None = None,
                catalog: Any = None, max_scene_cloud: float = 60, field_geometry: dict | None = None,
                on_progress: Callable[[int, int], None] | None = None) -> SceneSet:
    """Busca até seis cenas pouco nubladas por safra, em um único tile MGRS.

    `on_progress(atual, total)` é chamado antes de ler as cenas de cada safra (a parte lenta).
    """
    if catalog is None:
        catalog = Client.open(STAC, modifier=planetary_computer.sign_inplace)
    if field is None:
        field = np.ones(shape, dtype=bool)
    windows = {s: season_window(s, *window) for s in seasons}
    found = {}
    for season, (start, end) in windows.items():
        search = catalog.search(collections=["sentinel-2-l2a"], bbox=bbox, datetime=f"{start}/{end}",
                                query={"eo:cloud_cover": {"lt": max_scene_cloud}})
        found[season] = list(search.items())
    tile = select_tile(found, bbox, field_geometry)
    epsg = None
    stacks, records = [], []
    best_rgb, best_score, rgb_date, best_item = None, -1, "", None
    for index, season in enumerate(seasons, start=1):
        if on_progress is not None:
            on_progress(index, len(seasons))
        items = [i for i in found[season] if i.properties.get("s2:mgrs_tile") == tile and _covers(i, bbox, field_geometry)]
        accepted = _pick_scenes(items, bbox, shape, field, max_field_cloud)
        if len(accepted) < 2:
            raise ValueError(f"Safra {season}: menos de duas cenas com nuvem da cena abaixo de {max_scene_cloud:g}% "
                             f"e até {max_field_cloud:.0%} de nuvens no talhão")
        images, used = [], []
        for item, scl in accepted:
            day = item.datetime.date()
            red = read_band(item.assets["B04"].href, bbox, shape)
            nir = read_band(item.assets["B08"].href, bbox, shape)
            ndvi = ndvi_from_dn(red, nir, scl, boa_offset(item.properties, day))
            images.append(ndvi)
            epsg = epsg or item_epsg(item)
            used.append({"id": item.id, "data": day.isoformat(), "nuvem_cena_pct": item.properties.get("eo:cloud_cover")})
            score = int(np.isfinite(ndvi).sum())
            if season == max(seasons) and score > best_score:
                best_score, rgb_date, best_item = score, day.isoformat(), item
        stacks.append(images)
        start, end = windows[season]
        records.append({"ano": season, "janela": f"{start}/{end}", "cenas": used})
    if best_item is not None:
        best_rgb = read_rgb(best_item.assets["visual"].href, bbox, shape)
    # Pad only if a season has fewer scenes than the others.
    maximum = max(map(len, stacks))
    for stack in stacks:
        stack.extend([np.full(shape, np.nan, dtype=np.float32)] * (maximum - len(stack)))
    if best_rgb is None:
        raise ValueError("Não foi possível obter imagem em cor real")
    return SceneSet(np.asarray(stacks), records, best_rgb, rgb_date, tile, epsg)
