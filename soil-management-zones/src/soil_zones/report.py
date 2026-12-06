"""Two-page A4 PDF "Guia de Amostragem" built from the outputs of one run.

Inputs are the files the CLI writes to the output directory: ``resumo.json``, ``zonas.png``,
``ndvi_relativo.png``, ``pontos_coleta.geojson`` and, when present, ``zonas.geojson`` (zone outlines
on the page-2 map). Every number in the guide comes from those files; nothing is estimated here.

HTML + CSS rendered by WeasyPrint: the approved mockup is HTML, so the layout carries over almost
verbatim, and WeasyPrint needs no browser download (only Pango, present on Linux desktops and CI
runners). IBM Plex is bundled (SIL OFL) and only ``file:``/``data:`` URLs are fetched, so the
guide renders offline.
"""
import argparse
import json
import math
import re
from html import escape
from pathlib import Path

from .rendering import ZONE_COLORS

GUIDE_NAME = "guia-amostragem.pdf"
ASSETS = Path(__file__).parent / "assets"
FONTS = ASSETS / "fonts"
# Page 2 holds at most this many points (two dense columns of 30 rows); see points_layout.
MAX_POINTS = 60

_FONT_FACES = [("IBM Plex Sans", 400, "IBMPlexSans-Regular"), ("IBM Plex Sans", 500, "IBMPlexSans-Medium"),
               ("IBM Plex Sans", 600, "IBMPlexSans-SemiBold"), ("IBM Plex Sans", 700, "IBMPlexSans-Bold"),
               ("IBM Plex Mono", 400, "IBMPlexMono-Regular"), ("IBM Plex Mono", 600, "IBMPlexMono-SemiBold")]

LIMITATIONS = ("Padrões sem validação agronômica; janelas de safra aproximadas; o guia orienta a amostragem, "
               "não substitui análise de laboratório. Fatores de manejo (irrigação, pragas, falhas de plantio ou "
               "compactação local) devem ser conferidos em campo pelo responsável técnico.")


# Lucide icon bodies (ISC license), same as the mockup.
_ICONS = {
    "check": '<polyline points="20 6 9 17 4 12"/>',
    "layers": '<polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/>'
              '<polyline points="2 12 12 17 22 12"/>',
    "file": '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/>',
    "map": '<polygon points="1 6 1 22 8 18 16 22 23 18 23 2 16 6 8 2 1 6"/><line x1="8" y1="2" x2="8" y2="18"/>'
           '<line x1="16" y1="6" x2="16" y2="22"/>',
    "table": '<rect x="3" y="3" width="18" height="18" rx="2" ry="2"/><line x1="3" y1="9" x2="21" y2="9"/>'
             '<line x1="3" y1="15" x2="21" y2="15"/><line x1="9" y1="3" x2="9" y2="21"/>',
    "info": '<circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/>',
    "pin": '<path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/>',
    "alert": '<circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/>',
}


def icon(name: str) -> str:
    return ('<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" '
            f'stroke-linecap="round" stroke-linejoin="round" xmlns="http://www.w3.org/2000/svg">{_ICONS[name]}</svg>')


class GuideCapacityError(ValueError):
    """The run has more sampling points than the two-page layout can hold."""


# ---- formatting -------------------------------------------------------------------------

def fmt(value: float | None, decimals: int = 2) -> str:
    """Brazilian decimal comma; ``n/d`` for missing values."""
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return "n/d"
    return f"{value:,.{decimals}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def fmt_date(iso: str | None) -> str:
    if not iso:
        return "n/d"
    year, month, day = iso[:10].split("-")
    return f"{day}/{month}/{year}"


def plural(n: int, singular: str, plural_form: str) -> str:
    return f"{n} {singular if n == 1 else plural_form}"


def _swatch(zone: int) -> str:
    r, g, b = ZONE_COLORS[(zone - 1) % len(ZONE_COLORS)]
    return f'<span class="swatch" style="background: rgb({r},{g},{b})"></span>'


# ---- inputs -----------------------------------------------------------------------------

def load_points(path: Path) -> list[dict]:
    """Sampling points ordered by zone and subsample, numbered 1..n (IDs P01, P02, ...)."""
    features = json.loads(path.read_text(encoding="utf-8"))["features"]
    rows = sorted(features, key=lambda f: (f["properties"]["zona"], f["properties"]["subamostra"]))
    width = max(2, len(str(len(rows))))
    return [{"num": i, "id": f"P{i:0{width}d}", "zona": int(f["properties"]["zona"]),
             "lon": float(f["geometry"]["coordinates"][0]), "lat": float(f["geometry"]["coordinates"][1]),
             "dist_borda": f["properties"].get("dist_borda")}
            for i, f in enumerate(rows, start=1)]


def points_layout(n_points: int) -> str:
    """Table layout for page 2: ``single`` (one roomy table), ``dense`` or ``xdense`` (two columns)."""
    if n_points > MAX_POINTS:
        raise GuideCapacityError(
            f"O guia de 2 páginas comporta até {MAX_POINTS} pontos de coleta; esta execução tem {n_points}. "
            "Reduza --subsamples ou --k, ou use pontos_coleta.geojson / zonas_pontos.kml no campo.")
    if n_points <= 12:
        return "single"
    return "dense" if n_points <= 40 else "xdense"


def _crop(summary: dict) -> str | None:
    if summary.get("cultura"):
        return summary["cultura"]
    label = summary.get("janela_safra", "")
    prefix = label.split(":", 1)[0].strip() if ":" in label else ""
    return prefix if prefix and prefix != "personalizada" else None


def _window(summary: dict) -> str | None:
    found = re.findall(r"(\d{2})-(\d{2})", summary.get("janela_safra", ""))
    if len(found) != 2:
        return None
    return " a ".join(f"{day}/{month}" for month, day in found)


# ---- page-2 map -------------------------------------------------------------------------

def mini_map_svg(points: list[dict], zones_fc: dict | None, center: dict | None) -> str:
    """Field sketch from the real coordinates: zone outlines (when available), pivot center and numbered points."""
    rings_by_zone: list[tuple[int, list]] = []
    for feature in (zones_fc or {}).get("features", []):
        geometry = feature["geometry"]
        polygons = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
        rings_by_zone.append((int(feature["properties"]["zona"]), [ring for poly in polygons for ring in poly]))
    lonlat = [(p["lon"], p["lat"]) for p in points]
    lonlat += [tuple(c[:2]) for _, rings in rings_by_zone for ring in rings for c in ring]
    if center:
        lonlat.append((center["lon"], center["lat"]))
    lons, lats = [c[0] for c in lonlat], [c[1] for c in lonlat]
    lon0, lat0 = (min(lons) + max(lons)) / 2, (min(lats) + max(lats)) / 2
    kx = 111320 * math.cos(math.radians(lat0))
    w = max((max(lons) - min(lons)) * kx, 1.0)
    h = max((max(lats) - min(lats)) * 110574, 1.0)
    box_cx, box_cy, box_w, box_h = 100.0, 95.0, 172.0, 166.0
    scale = min(box_w / w, box_h / h)

    def proj(lon: float, lat: float) -> tuple[float, float]:
        return box_cx + (lon - lon0) * kx * scale, box_cy - (lat - lat0) * 110574 * scale

    parts = []
    for zone, rings in rings_by_zone:
        r, g, b = ZONE_COLORS[(zone - 1) % len(ZONE_COLORS)]
        d = " ".join("M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in (proj(*c[:2]) for c in ring)) + " Z"
                     for ring in rings)
        parts.append(f'<path d="{d}" fill="rgb({r},{g},{b})" fill-opacity="0.45" fill-rule="evenodd" '
                     'stroke="#0a1820" stroke-width="1"/>')
    if center:
        x, y = proj(center["lon"], center["lat"])
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="6" fill="#ffffff" stroke="#0a1820" stroke-width="1.2"/>'
                     f'<circle cx="{x:.1f}" cy="{y:.1f}" r="1.8" fill="#0a1820"/>')
    radius, font = (8.5, 8.2) if len(points) <= 12 else (6.4, 6.3) if len(points) <= 30 else (5.0, 4.8)
    for p in points:
        x, y = proj(p["lon"], p["lat"])
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius}" fill="#0a1820" stroke="#ffffff" stroke-width="1.2"/>'
                     f'<text x="{x:.1f}" y="{y + font * 0.36:.1f}" text-anchor="middle" font-family="IBM Plex Mono" '
                     f'font-size="{font}" font-weight="600" fill="#ffffff">{p["num"]}</text>')
    zones = sorted({p["zona"] for p in points})
    if len(zones) == 1:
        caption = f"Zona única (Z{zones[0]})"
        if center:
            caption += f" | Centro: {center['lat']:.4f}, {center['lon']:.4f}"
    else:
        spans = []
        for z in zones:
            nums = [p["num"] for p in points if p["zona"] == z]
            spans.append(f"Z{z} ({min(nums)}-{max(nums)})" if len(nums) > 1 else f"Z{z} ({nums[0]})")
        caption = " | ".join(spans)
    parts.append('<g transform="translate(204, 22)"><polygon points="0,-10 4,3 0,0 -4,3" fill="#0a1820"/>'
                 '<text x="0" y="13" text-anchor="middle" font-family="IBM Plex Sans" font-size="8.5" '
                 'font-weight="700" fill="#0a1820">N</text></g>')
    caption_size = 7.4 if len(caption) <= 48 else 6.0
    parts.append(f'<text x="110" y="198" text-anchor="middle" font-family="IBM Plex Sans" font-size="{caption_size}" '
                 f'fill="#3b4b52">{escape(caption)}</text>')
    return ('<svg viewBox="0 0 220 205" xmlns="http://www.w3.org/2000/svg" role="img" '
            f'aria-label="Mapa dos {len(points)} pontos de coleta numerados">{"".join(parts)}</svg>')


# ---- HTML -------------------------------------------------------------------------------

def _points_table(points: list[dict], layout: str) -> str:
    def rows(chunk: list[dict]) -> str:
        return "".join(
            f'<tr><td class="center mono" style="font-weight:600">{p["id"]}</td>'
            f'<td class="center" style="font-weight:700">Z{p["zona"]}</td>'
            f'<td class="num">{p["lat"]:.5f}</td><td class="num">{p["lon"]:.5f}</td>'
            '<td class="center"><span class="chk-cell"></span></td><td><span class="obs-line"></span></td></tr>'
            for p in chunk)

    if layout == "single":
        head = ('<tr><th class="center" style="width:9%">ID</th><th class="center" style="width:10%">Zona</th>'
                '<th class="num" style="width:17%">Latitude</th><th class="num" style="width:17%">Longitude</th>'
                '<th class="center" style="width:11%">Coletado</th><th style="width:36%">Observação de campo</th></tr>')
        return f'<table class="data-table points-table"><thead>{head}</thead><tbody>{rows(points)}</tbody></table>'
    head = ('<tr><th class="center" style="width:13%">ID</th><th class="center" style="width:11%">Zona</th>'
            '<th class="num" style="width:22%">Latitude</th><th class="num" style="width:22%">Longitude</th>'
            '<th class="center" style="width:10%">OK</th><th style="width:22%">Obs.</th></tr>')
    half = math.ceil(len(points) / 2)
    cls = "data-table points-table--dense" + (" points-table--xdense" if layout == "xdense" else "")
    tables = "".join(f'<table class="{cls}"><thead>{head}</thead><tbody>{rows(chunk)}</tbody></table>'
                     for chunk in (points[:half], points[half:]))
    return f'<div class="points-two-col">{tables}</div>'


def build_html(summary: dict, points: list[dict], zones_fc: dict | None = None,
               zones_png: str = "zonas.png", ndvi_png: str = "ndvi_relativo.png") -> str:
    """Complete HTML document of the guide; image paths are resolved against the renderer's base URL."""
    layout = points_layout(len(points))
    zones = summary["zonas"]
    n_zones = len(zones)
    sub_per_zone = summary["amostragem"]["subamostras_por_zona"]
    sub_edge = summary["amostragem"]["distancia_borda_m"]
    params = summary.get("parametros", {})
    border = params.get("borda_talhao_m")
    center_radius = params.get("raio_centro_m")
    max_field_cloud = params.get("nuvem_max_talhao")
    years = [s["ano"] for s in summary["safras"]]
    n_scenes = sum(len(s.get("cenas", [])) for s in summary["safras"])
    persistence = summary["persistencia"]
    n_seasons, req = persistence["safras"], persistence["safras_exigidas"]
    delta = fmt(summary["diferenca_minima_zonas"], 2)
    crop = _crop(summary)
    window = _window(summary)
    field_info = summary.get("talhao") or {}
    name = field_info.get("nome") or "Não informado"
    place = field_info.get("municipio") or "Não informado"
    footer_mid = " | ".join(v for v in (field_info.get("nome"), field_info.get("municipio")) if v) or "Talhão"
    center = summary.get("centro_pivo")
    notice = summary.get("aviso")
    years_label = (f"{years[0]}" if len(years) == 1 else
                   ", ".join(map(str, years[:-1])) + f" e {years[-1]}")
    crop_label = crop.capitalize() if crop else "Cultura não informada"
    mapped = summary["area_mapeada_ha"]

    # Area-weighted means over the mapped area (each zone mean is already a pixel mean).
    def weighted(values: list[float | None]) -> float | None:
        pairs = [(v, z["area_ha"]) for v, z in zip(values, zones) if v is not None]
        total = sum(a for _, a in pairs)
        return sum(v * a for v, a in pairs) / total if total else None

    mean_all = weighted([z["ndvi_relativo_medio"] for z in zones])

    # Verdict
    if n_zones == 1:
        uniform = bool(notice and "Talhão uniforme" in notice)
        seal = "Talhão uniforme" if uniform else "Zona única"
        main = notice or "Uma única zona de manejo; recomenda-se 1 amostra composta."
        if n_seasons > 1:
            why = (f"Por quê: ao comparar o NDVI relativo (índice de vigor da vegetação medido por satélite, "
                   f"comparado à mediana do próprio talhão) em {n_seasons} safras"
                   f"{' de ' + crop if crop else ''} ({years[0]} a {years[-1]}), não houve áreas com diferença "
                   f"persistente acima de {delta} em pelo menos {req} das {n_seasons} safras. "
                   "Dividir a área em várias zonas não traria ganho prático na coleta.")
        else:
            why = "Por quê: com uma única safra a persistência das diferenças não foi avaliada."
        if not uniform:
            why = "Uniformidade não avaliada nesta execução." if notice and "--k 1" in notice else why
        banner = ""
    else:
        seal = f"{n_zones} zonas de manejo"
        main = (f"Talhão com {n_zones} zonas distintas de vigor: recomenda-se coletar {n_zones} amostras compostas "
                "separadas (uma para cada zona).")
        why = (f"Por quê: diferenças acima de {delta} no NDVI relativo (índice de vigor da vegetação medido por "
               f"satélite) se mantiveram em pelo menos {req} das {n_seasons} safras, indicando regiões que merecem "
               "análise de solo separada.")
        banner = f'<div class="notice-banner">Aviso: {escape(notice)}</div>' if notice else ""
    tag = plural(n_zones, "ZONA", "ZONAS")

    meta = [("Talhão", escape(name)), ("Município / UF", escape(place)),
            ("Área total / mapeada", f"{fmt(summary['area_talhao_ha'])} ha <small>({fmt(mapped)} ha úteis)</small>"),
            ("Centro do pivô (lat / lon)",
             f'<span class="mono">{center["lat"]:.4f}, {center["lon"]:.4f}</span>' if center else "Não excluído"),
            ("Data da imagem de referência", fmt_date(summary.get("data_cor_real"))),
            ("Cultura e safras avaliadas", f"{escape(crop_label)} ({years_label})")]
    meta_html = "".join(f'<div class="meta-cell"><div class="meta-label">{label}</div>'
                        f'<div class="meta-value">{value}</div></div>' for label, value in meta)

    border_txt = f"Borda descartada: {fmt(border, 0)} m." if border is not None else ""
    zones_sub = (f"Z{zones[0]['zona']} = {fmt(zones[0]['percentual_area_mapeada'], 1)}% ({fmt(mapped)} ha)"
                 if n_zones == 1 else f"{n_zones} zonas | {fmt(mapped)} ha")
    excl = (f"exceto {fmt(border, 0)} m da borda" if border is not None else "exceto a bordadura") + \
        (" e o centro da torre" if center else "")
    zones_caption = (f"Toda a área útil ({excl}) forma uma única zona (Z{zones[0]['zona']}) com os "
                     f"{len(points)} pontos distribuídos." if n_zones == 1 else
                     f"Área útil ({excl}) dividida em {n_zones} zonas, ordenadas do menor (Z1) para o maior NDVI "
                     "relativo; os pontos são as subamostras de cada zona.")
    ndvi_caption = ("Valores próximos a 1,0 indicam vigor parecido com a mediana do talhão; vermelho fica abaixo e "
                    "verde acima." + (" Manchas isoladas não formaram zonas persistentes." if n_zones == 1 else ""))

    # Zone table
    season_heads = "".join(f'<th class="num">Safra {y}</th>' for y in years)
    zone_rows = []
    for i, z in enumerate(zones):
        if n_zones == 1:
            label = "única"
        else:
            label = "menor vigor" if i == 0 else "maior vigor" if i == n_zones - 1 else "intermediária"
        per_season = "".join(f'<td class="num">{fmt(z["ndvi_relativo_por_safra"].get(str(y)), 3)}</td>' for y in years)
        zone_rows.append(
            f'<tr><td><span class="zone-chip">{_swatch(z["zona"])}Z{z["zona"]} ({label})</span></td>'
            f'<td class="num">{fmt(z["area_ha"])}</td><td class="num">{fmt(z["percentual_area_mapeada"], 1)}%</td>'
            f'<td class="num">{fmt(z["ndvi_relativo_medio"], 3)}</td>{per_season}'
            f'<td class="num">{z["subamostras"]}</td><td class="center"><strong>1</strong></td></tr>')
    total_season = "".join(
        f'<td class="num">{fmt(weighted([z["ndvi_relativo_por_safra"].get(str(y)) for z in zones]), 3)}</td>'
        for y in years)
    zone_rows.append(
        f'<tr class="total-row"><td>Total mapeado</td><td class="num">{fmt(sum(z["area_ha"] for z in zones))}</td>'
        f'<td class="num">{fmt(sum(z["percentual_area_mapeada"] for z in zones), 1)}%</td>'
        f'<td class="num">{fmt(mean_all, 3)}</td>{total_season}'
        f'<td class="num">{sum(z["subamostras"] for z in zones)}</td><td class="center">{n_zones}</td></tr>')
    excl_note = (f"após excluir {fmt(border, 0)} m de bordadura" if border is not None else "após excluir a bordadura")
    if center:
        excl_note += (f" e o centro do pivô (raio de {fmt(center_radius, 0)} m)" if center_radius is not None
                      else " e o centro do pivô")
    area_note = (f"Nota: área do talhão de {fmt(summary['area_talhao_ha'])} ha (polígono de "
                 f"{fmt(summary['area_poligono_ha'])} ha); área mapeada útil de {fmt(mapped)} ha {excl_note}. "
                 "NDVI relativo arredondado para 3 casas decimais.")

    # Method (page 2)
    res = summary.get("resolucao_m")
    res_txt = f"~{fmt(res, 0)} m" if res is not None else "n/d"
    cloud = (f"{plural(n_scenes, 'cena', 'cenas')} com no máximo {fmt(100 * max_field_cloud, 0)}% de nuvem sobre o "
             "talhão" if max_field_cloud is not None else
             f"{plural(n_scenes, 'cena', 'cenas')} filtradas pela nuvem sobre o talhão")
    window_txt = (f" na janela de safra{' da ' + crop if crop else ''} (<strong>{window}</strong>)" if window else "")
    if n_seasons > 1:
        persist_txt = (f"Uma zona só é criada quando há diferença acima de <strong>{delta}</strong> repetida em pelo "
                       f"menos <strong>{req} de {n_seasons} safras</strong> (critério de persistência).")
        persist_pill = f"{req} de {n_seasons} safras (&gt;{delta})"
    else:
        persist_txt = (f"Zonas vizinhas com diferença menor que <strong>{delta}</strong> são unidas; com uma safra a "
                       "persistência não é avaliada.")
        persist_pill = "não avaliada (1 safra)"
    dists = [p["dist_borda"] for p in points if p["dist_borda"] is not None]
    if dists and min(dists) < sub_edge:
        points_txt = (f"Os pontos de coleta miram <strong>{fmt(sub_edge, 0)} m</strong> do limite da zona (menor "
                      f"distância obtida: {fmt(min(dists), 0)} m, em zona estreita)")
    else:
        points_txt = f"Os pontos de coleta ficam a no mínimo <strong>{fmt(sub_edge, 0)} m</strong> do limite da zona"
    excluded = []
    if border is not None:
        excluded.append(f"a faixa de <strong>{fmt(border, 0)} m</strong> junto à borda do talhão")
    if center:
        excluded.append("o centro do pivô (torre)")
    method = (f"A análise usa imagens do satélite <strong>Sentinel-2 L2A</strong> (satélite público de monitoramento "
              f"agrícola, com resolução de <strong>{res_txt}</strong>){window_txt} das safras "
              f"<strong>{years_label}</strong> ({cloud}; pixels de nuvem e sombra descartados). Em cada safra "
              "calcula-se o <strong>NDVI relativo</strong> (vigor de cada ponto comparado à mediana do próprio "
              f"talhão). {persist_txt} " + (f"São excluídos {' e '.join(excluded)}. " if excluded else "")
              + f"{points_txt}, para evitar interferências.")
    border_pill = f"{fmt(border, 0)} m mínimos" if border is not None else "n/d"

    font_css = "".join(
        f'@font-face {{ font-family: "{family}"; font-weight: {weight}; '
        f'src: url("{(FONTS / (file + ".ttf")).as_uri()}"); }}\n' for family, weight, file in _FONT_FACES)
    css = (ASSETS / "guide.css").read_text(encoding="utf-8")
    n_points = len(points)
    composites = plural(n_zones, "amostra composta", "amostras compostas")

    return f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8">
<title>Guia de Amostragem de Solo por Zonas de Manejo</title>
<style>{font_css}{css}</style></head>
<body>
<section class="page">
  <div class="doc-header">
    <div>
      <div class="brand-pill">DBC Tech | Agricultura de Precisão</div>
      <h1 class="doc-title">Guia de Amostragem de Solo por Zonas de Manejo</h1>
      <p class="doc-subtitle">Orientação de coleta em campo baseada em histórico de satélite
        ({plural(n_seasons, 'safra', 'safras')}{' de ' + escape(crop) if crop else ''})</p>
    </div>
    <div class="header-meta">
      <div><strong>Página 1 de 2</strong> (Decisão)</div>
      <div>Imagem base: <strong>{fmt_date(summary.get('data_cor_real'))}</strong></div>
      <div>{escape(place)}</div>
    </div>
  </div>
  <div class="doc-header-bar"></div>
  <div class="page-body">
    {banner}
    <div class="meta-grid">{meta_html}</div>
    <div class="decision-row">
      <div class="verdict-card">
        <div class="verdict-badge-row"><span class="verdict-seal">{icon("check" if n_zones == 1 else "layers")}{escape(seal)}</span>
          <span class="verdict-tag">{tag}</span></div>
        <p class="verdict-main">{escape(main)}</p>
        <p class="verdict-why">{why}</p>
      </div>
      <div class="sampling-card">
        <div class="section-kicker">{icon("file")}Recomendação de amostragem</div>
        <div class="sampling-kpis">
          <div class="kpi-box"><div class="kpi-num">{n_zones}</div><div class="kpi-lbl">amostra(s) composta(s)</div></div>
          <div class="kpi-box"><div class="kpi-num">{sub_per_zone}</div><div class="kpi-lbl">subamostras por zona</div></div>
        </div>
        <div class="depth-field">
          <div><strong>Profundidade (preencher no campo):</strong></div>
          <div class="depth-checks"><span><span class="chk-box"></span>0-20 cm</span>
            <span><span class="chk-box"></span>20-40 cm</span><span>Outra: <span class="fill-line"></span> cm</span></div>
          <div class="small-note">Amostra composta (mistura homogênea das {sub_per_zone} subamostras da mesma zona).
            {border_txt}</div>
        </div>
      </div>
    </div>
    <div>
      <div class="section-kicker">{icon("map")}Mapas do talhão (satélite Sentinel-2 L2A, safras {years[0]} a {years[-1]})</div>
      <div class="maps-grid">
        <div class="map-frame">
          <div class="map-frame-head"><span>Mapa de zonas de manejo</span><span class="map-frame-sub">{zones_sub}</span></div>
          <div class="map-img-wrap"><img src="{escape(zones_png)}" alt="Mapa de zonas de manejo"></div>
          <div class="map-caption">{zones_caption}</div>
        </div>
        <div class="map-frame">
          <div class="map-frame-head"><span>NDVI relativo ({plural(n_seasons, 'safra', 'safras')})</span>
            <span class="map-frame-sub">Média do talhão: {fmt(mean_all, 3)}</span></div>
          <div class="map-img-wrap"><img src="{escape(ndvi_png)}" alt="Mapa de NDVI relativo"></div>
          <div class="map-caption">{ndvi_caption}</div>
        </div>
      </div>
    </div>
    <div>
      <div class="section-kicker">{icon("table")}Resumo das zonas de manejo</div>
      <table class="data-table">
        <thead><tr><th>Zona</th><th class="num">Área (ha)</th><th class="num">% mapeada</th>
          <th class="num">NDVI rel. médio</th>{season_heads}<th class="num">Subamostras</th>
          <th class="center">Amostra composta</th></tr></thead>
        <tbody>{''.join(zone_rows)}</tbody>
      </table>
      <p class="small-note" style="margin-top:3px">{area_note}</p>
    </div>
  </div>
  <footer class="page-footer"><span>Gerado por <strong>DBC Tech</strong></span><span>{escape(footer_mid)}</span>
    <span><strong>Página 1 de 2</strong></span></footer>
</section>
<section class="page">
  <div class="doc-header doc-header--compact">
    <div>
      <h2 class="doc-title">Guia de Coleta em Campo e Pontos de Amostragem</h2>
      <p class="doc-subtitle">{escape(name)} | {escape(place)} | Coordenadas em WGS 84 (padrão GPS)</p>
    </div>
    <div class="header-meta">
      <div><strong>Página 2 de 2</strong> (Campo)</div>
      <div>{plural(n_points, 'ponto', 'pontos')} | {composites}</div>
    </div>
  </div>
  <div class="doc-header-bar"></div>
  <div class="page-body page-body--p2">
    <div class="p2-top-grid">
      <div class="mini-map-card">
        <div class="map-frame-head"><span>Mapa dos pontos numerados</span><span class="map-frame-sub">Norte para cima</span></div>
        <div class="mini-map-svg-wrap">{mini_map_svg(points, zones_fc, center)}</div>
      </div>
      <div class="method-card">
        <div class="section-kicker">{icon("info")}Método utilizado</div>
        <p class="method-text">{method}</p>
        <div class="method-specs">
          <div class="spec-pill"><span>Satélite / Resolução</span><strong>Sentinel-2 / {res_txt}</strong></div>
          <div class="spec-pill"><span>Persistência</span><strong>{persist_pill}</strong></div>
          <div class="spec-pill"><span>Margem de borda</span><strong>{border_pill}</strong></div>
        </div>
      </div>
    </div>
    <div class="field-table-wrap">
      <div class="field-table-header">
        <div class="section-kicker">{icon("pin")}Tabela de pontos de coleta</div>
        <span class="field-table-note">Coordenadas em graus decimais (5 casas) para GPS / aplicativo de campo</span>
      </div>
      {_points_table(points, layout)}
    </div>
    <div class="limitations-box">{icon("alert")}<div>
      <div class="limitations-title">Limitações importantes</div>
      <p class="limitations-text">{LIMITATIONS}</p>
    </div></div>
    <div class="signature-box">
      <div class="section-kicker">Responsável técnico pela coleta e recomendação agronômica</div>
      <div class="sig-grid">
        <div class="sig-field">Nome completo e assinatura do responsável técnico</div>
        <div class="sig-field">Registro CREA / UF</div>
        <div class="sig-field">Data da coleta (___/___/______)</div>
      </div>
    </div>
  </div>
  <footer class="page-footer"><span>Gerado por <strong>DBC Tech</strong></span><span>{escape(footer_mid)}</span>
    <span><strong>Página 2 de 2</strong></span></footer>
</section>
</body></html>"""


def write_guide(out_dir: Path, summary: dict | None = None, filename: str = GUIDE_NAME) -> Path:
    """Render the guide from the run outputs in ``out_dir`` and return the PDF path."""
    from weasyprint import HTML
    from weasyprint.urls import URLFetcher

    out_dir = Path(out_dir)
    if summary is None:
        summary = json.loads((out_dir / "resumo.json").read_text(encoding="utf-8"))
    points = load_points(out_dir / "pontos_coleta.geojson")
    zones_path = out_dir / "zonas.geojson"
    zones_fc = json.loads(zones_path.read_text(encoding="utf-8")) if zones_path.exists() else None
    for image in ("zonas.png", "ndvi_relativo.png"):
        if not (out_dir / image).exists():
            raise FileNotFoundError(f"{image} não encontrado em {out_dir}")
    html = build_html(summary, points, zones_fc)
    fetcher = URLFetcher(allowed_protocols={"file", "data"}, fail_on_errors=True)
    document = HTML(string=html, base_url=out_dir.resolve().as_uri() + "/", url_fetcher=fetcher).render()
    if len(document.pages) != 2:
        raise GuideCapacityError(f"O guia ocupou {len(document.pages)} páginas em vez de 2.")
    path = out_dir / filename
    document.write_pdf(path)
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description="Gera o Guia de Amostragem (PDF) a partir de uma pasta de saída")
    parser.add_argument("out", type=Path, help="Pasta com resumo.json, zonas.png, ndvi_relativo.png e pontos_coleta.geojson")
    args = parser.parse_args()
    try:
        path = write_guide(args.out)
    except (GuideCapacityError, FileNotFoundError) as exc:
        parser.exit(1, f"Erro: {exc}\n")
    print(path)
