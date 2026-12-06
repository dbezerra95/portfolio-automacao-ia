"""Operações numéricas independentes de acesso a dados e apresentação."""
import itertools
import math
import warnings
from dataclasses import dataclass

import numpy as np
from scipy import ndimage
from sklearn.cluster import KMeans


def seasonal_relative_ndvi(seasons: np.ndarray, field: np.ndarray) -> np.ndarray:
    """Per-season peak NDVI divided by the field median of that season, shape (seasons, rows, cols)."""
    normalized = []
    for scenes in seasons:
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message="All-NaN slice encountered")
            peak = np.nanmax(scenes, axis=0)
        valid = field & np.isfinite(peak)
        if not valid.any():
            raise ValueError("Safra sem pixels válidos dentro do talhão")
        median = float(np.median(peak[valid]))
        if median <= 0:
            raise ValueError("Mediana de NDVI não positiva; não é possível normalizar")
        normalized.append(np.where(valid, peak / median, np.nan))
    return np.stack(normalized)


def relative_ndvi(seasons: np.ndarray, field: np.ndarray, seasonal: np.ndarray | None = None) -> np.ndarray:
    """Média dos picos por safra divididos pela mediana do talhão em cada safra."""
    stack = seasonal_relative_ndvi(seasons, field) if seasonal is None else seasonal
    count = np.sum(np.isfinite(stack), axis=0)
    # Require observations in at least half the seasons.
    total = np.nansum(stack, axis=0)
    return np.divide(total, count, out=np.full(field.shape, np.nan), where=count >= (len(stack) + 1) // 2)


def required_seasons(n_seasons: int, min_fraction: float = 2 / 3) -> int:
    """Seasons in which a zone difference must show up; never fewer than two when two or more exist."""
    if n_seasons < 1 or not 0 < min_fraction <= 1:
        raise ValueError("Número de safras ou fração de persistência inválidos")
    return min(n_seasons, max(2, math.ceil(min_fraction * n_seasons - 1e-9))) if n_seasons > 1 else 1


def _season_means(seasonal: np.ndarray, mask: np.ndarray) -> np.ndarray:
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="Mean of empty slice")
        return np.array([np.nanmean(season[mask]) if mask.any() else np.nan for season in seasonal])


def merge_inconsistent_zones(zones: np.ndarray, index: np.ndarray, seasonal: np.ndarray, min_delta: float,
                             required: int) -> np.ndarray:
    """Merge neighboring zones (by mean value) that are not separated by min_delta in `required` seasons.

    A season counts only if both zones were observed in it and the higher zone's mean exceeds
    the lower one's by at least min_delta. One anomalous season therefore cannot keep a zone alive.
    """
    result = zones.copy()
    while True:
        labels = sorted(np.unique(result[result > 0]), key=lambda z: float(np.mean(index[result == z])))
        if len(labels) < 2:
            return result
        means = {z: _season_means(seasonal, result == z) for z in labels}
        passes = [int(np.sum((means[b] - means[a]) >= min_delta)) for a, b in itertools.pairwise(labels)]
        weakest = int(np.argmin(passes))
        if passes[weakest] >= required:
            return result
        result[result == labels[weakest + 1]] = labels[weakest]


def zone_season_means(zones: np.ndarray, seasonal: np.ndarray) -> dict[int, list[float | None]]:
    """Mean relative NDVI of each zone in each season (None when the zone was not observed)."""
    return {int(z): [None if not np.isfinite(v) else round(float(v), 4) for v in _season_means(seasonal, zones == z)]
            for z in np.unique(zones[zones > 0])}


def fit_circle(points: np.ndarray) -> tuple[float, float, float]:
    """Algebraic least-squares circle (Kasa fit) through (row, col) points: (center_row, center_col, radius)."""
    y, x = points[:, 0].astype(float), points[:, 1].astype(float)
    a = np.column_stack([y, x, np.ones_like(x)])
    (b0, b1, b2), *_ = np.linalg.lstsq(a, y**2 + x**2, rcond=None)
    cy, cx = b0 / 2, b1 / 2
    return float(cy), float(cx), float(np.sqrt(max(b2 + cy**2 + cx**2, 0.0)))


def _circle_through(p: np.ndarray) -> tuple[float, float, float] | None:
    (y1, x1), (y2, x2), (y3, x3) = p.astype(float)
    d = 2 * (x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2))
    if abs(d) < 1e-9:
        return None
    s1, s2, s3 = x1**2 + y1**2, x2**2 + y2**2, x3**2 + y3**2
    cx = (s1 * (y2 - y3) + s2 * (y3 - y1) + s3 * (y1 - y2)) / d
    cy = (s1 * (x3 - x2) + s2 * (x1 - x3) + s3 * (x2 - x1)) / d
    return cy, cx, float(np.hypot(y1 - cy, x1 - cx))


def pivot_center(field: np.ndarray, tolerance: float = 1.5, min_inliers: float = 0.35,
                 min_arc_degrees: float = 80, trials: int = 400) -> tuple[float, float] | None:
    """Center of a center-pivot field estimated from its circular boundary, in (row, col) pixels.

    A deterministic RANSAC picks the circle that most boundary pixels lie on, then a
    least-squares fit refines it on those pixels, so the straight edges of a partial pivot
    (half, quarter) do not pull the center. Returns None when no circular arc covering at
    least `min_arc_degrees` holds `min_inliers` of the boundary, or when the field extends
    beyond that circle (for example a rectangular field, or a pivot with an attached strip).
    """
    if not field.any():
        raise ValueError("Máscara vazia")
    boundary = field & ~ndimage.binary_erosion(field, border_value=0)
    points = np.argwhere(boundary)
    if len(points) < 8:
        return None
    rows, cols = np.where(field)
    max_radius = float(np.hypot(np.ptp(rows) + 1, np.ptp(cols) + 1))
    rng = np.random.default_rng(0)
    best, best_count = None, 0
    for _ in range(trials):
        circle = _circle_through(points[rng.choice(len(points), 3, replace=False)])
        if circle is None or not 3 <= circle[2] <= max_radius:
            continue
        count = int(np.sum(np.abs(np.hypot(points[:, 0] - circle[0], points[:, 1] - circle[1]) - circle[2]) <= tolerance))
        if count > best_count:
            best, best_count = circle, count
    if best is None:
        return None
    for _ in range(3):
        residual = np.abs(np.hypot(points[:, 0] - best[0], points[:, 1] - best[1]) - best[2])
        best = fit_circle(points[residual <= tolerance])
    cy, cx, radius = best
    on_arc = points[np.abs(np.hypot(points[:, 0] - cy, points[:, 1] - cx) - radius) <= tolerance]
    if not 3 <= radius <= max_radius or len(on_arc) < min_inliers * len(points):
        return None
    angles = np.sort(np.degrees(np.arctan2(on_arc[:, 0] - cy, on_arc[:, 1] - cx)))
    gaps = np.diff(np.concatenate([angles, angles[:1] + 360]))
    if 360 - gaps.max() < min_arc_degrees:
        return None
    # A pivot (full or partial) lies inside its own circle and its center sits on the field.
    distance = np.hypot(rows - cy, cols - cx)
    if distance.max() > radius + tolerance + 1 or distance.min() > 1:
        return None
    return cy, cx


def usable_field(field: np.ndarray, pixel_size: float, center_radius: float = 40, edge_buffer: float = 20,
                 center: tuple[float, float] | None = None) -> np.ndarray:
    """Exclui o centro do pivô (quando informado) e uma faixa interna junto ao limite."""
    if pixel_size <= 0 or center_radius < 0 or edge_buffer < 0 or not field.any():
        raise ValueError("Máscara ou distâncias inválidas")
    edge_distance = ndimage.distance_transform_edt(np.pad(field, 1))[1:-1, 1:-1] * pixel_size
    usable = field & (edge_distance > edge_buffer)
    if center is not None:
        y, x = np.indices(field.shape)
        usable &= np.hypot(y - center[0], x - center[1]) * pixel_size >= center_radius
    return usable


def clean_patches(zones: np.ndarray, min_pixels: int) -> np.ndarray:
    """Substitui componentes pequenos pela zona vizinha mais frequente."""
    result = zones.copy()
    structure = ndimage.generate_binary_structure(2, 1)
    for zone in np.unique(zones[zones > 0]):
        components, count = ndimage.label(zones == zone, structure)
        for component in range(1, count + 1):
            patch = components == component
            if patch.sum() >= min_pixels:
                continue
            neighbors = result[ndimage.binary_dilation(patch, structure=structure) & ~patch]
            neighbors = neighbors[(neighbors > 0) & (neighbors != zone)]
            if neighbors.size:
                result[patch] = np.bincount(neighbors).argmax()
    return result


def merge_close_zones(zones: np.ndarray, index: np.ndarray, min_delta: float) -> np.ndarray:
    """Funde zonas adjacentes (em ordem de média) cuja diferença de média é menor que min_delta."""
    result = zones.copy()
    while True:
        labels = sorted(np.unique(result[result > 0]), key=lambda z: float(np.mean(index[result == z])))
        if len(labels) < 2:
            return result
        means = [float(np.mean(index[result == z])) for z in labels]
        gaps = np.diff(means)
        closest = int(gaps.argmin())
        if gaps[closest] >= min_delta:
            return result
        result[result == labels[closest + 1]] = labels[closest]


def classify(index: np.ndarray, field: np.ndarray, k: int = 3, min_pixels: int = 25, min_delta: float = 0.05,
             seasonal: np.ndarray | None = None, min_persistence: float = 2 / 3) -> np.ndarray:
    """K-means determinístico, com zona 1 representando o menor NDVI relativo.

    Zonas adjacentes com média de NDVI relativo mais próxima que min_delta são fundidas.
    With `seasonal` (per-season relative NDVI), neighboring zones must also differ by min_delta
    in at least `required_seasons(n, min_persistence)` seasons, or they are merged.
    """
    if min_delta < 0:
        raise ValueError("min_delta deve ser não negativo")
    valid = field & np.isfinite(index)
    # A mediana local elimina linhas de um pixel sem misturar pixels excluídos.
    padded = np.pad(np.where(valid, index, np.nan), 1, constant_values=np.nan)
    windows = np.lib.stride_tricks.sliding_window_view(padded, (3, 3))
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="All-NaN slice encountered")
        filtered = np.nanmedian(windows, axis=(-2, -1))
    values = filtered[valid]
    if not values.size or k < 1:
        raise ValueError("Sem pixels válidos ou número de zonas inválido")
    zones = np.zeros(field.shape, dtype=np.int16)
    if np.ptp(values) < 1e-6 or np.percentile(values, 95) - np.percentile(values, 5) < min_delta:
        zones[valid] = 1
        return zones
    n = min(k, np.unique(values).size)
    model = KMeans(n_clusters=n, random_state=0, n_init=10).fit(values.reshape(-1, 1))
    order = np.argsort(model.cluster_centers_.ravel())
    ranks = np.empty(n, dtype=int)
    ranks[order] = np.arange(1, n + 1)
    zones[valid] = ranks[model.labels_]
    zones = clean_patches(zones, min_pixels)
    zones = merge_close_zones(zones, index, min_delta)
    if seasonal is not None:
        zones = merge_inconsistent_zones(zones, index, seasonal, min_delta,
                                         required_seasons(len(seasonal), min_persistence))
    # Cleanup can change means; order the remaining zones by their actual values.
    labels = sorted(np.unique(zones[zones > 0]), key=lambda z: float(np.mean(index[zones == z])))
    return np.select([zones == z for z in labels], list(range(1, len(labels) + 1)), default=0).astype(np.int16)


@dataclass(frozen=True)
class SamplePoint:
    """One subsample location of a zone's composite sample, in raster (row, col)."""
    zone: int
    subsample: int
    row: int
    col: int
    edge_distance: float  # pixels to the nearest pixel outside the zone


def sampling_points(zones: np.ndarray, n_subsamples: int = 10, min_edge_px: float = 2.0,
                    index: np.ndarray | None = None) -> list[SamplePoint]:
    """Subsample locations for one composite sample per zone, spread evenly over the zone interior.

    Candidates are zone pixels at least `min_edge_px` pixels from any pixel outside the zone
    (other zones and excluded areas). With `index`, candidates whose value falls outside the
    zone's 5th to 95th percentile (wheel tracks, outliers) are also dropped, unless that would
    leave none. Points are placed by k-means over the candidate pixel
    coordinates (seeded by farthest-point sampling, so the result is deterministic) and snapped
    to the candidate nearest each cluster center: each subsample represents a similar share of
    the zone area, and a zone split into patches gets subsamples in every sizable patch.
    A zone with fewer candidates than requested gets fewer subsamples; only a zone with no
    candidate at all has the edge distance halved until one exists. Each point reports the
    edge distance it actually achieved.
    """
    if n_subsamples < 1 or min_edge_px < 0:
        raise ValueError("Número de subamostras ou distância da borda inválidos")
    points = []
    for zone in np.unique(zones[zones > 0]):
        mask = zones == zone
        distance = ndimage.distance_transform_edt(np.pad(mask, 1))[1:-1, 1:-1]
        threshold = min_edge_px
        candidates = np.argwhere(mask & (distance >= threshold))
        while not len(candidates) and threshold > 0.5:
            threshold /= 2
            candidates = np.argwhere(mask & (distance >= threshold))
        if not len(candidates):
            candidates = np.argwhere(mask)
        if index is not None:
            values = index[mask]
            values = values[np.isfinite(values)]
            if values.size:
                low, high = np.percentile(values, [5, 95])
                candidate_values = index[tuple(candidates.T)]
                typical = (candidate_values >= low) & (candidate_values <= high)
                if typical.any():
                    candidates = candidates[typical]
        n = min(n_subsamples, len(candidates))
        # Farthest-point seeds, starting at the deepest candidate.
        seeds = [int(distance[tuple(candidates.T)].argmax())]
        nearest = np.hypot(*(candidates - candidates[seeds[0]]).T)
        while len(seeds) < n:
            seeds.append(int(nearest.argmax()))
            nearest = np.minimum(nearest, np.hypot(*(candidates - candidates[seeds[-1]]).T))
        coords = candidates.astype(float)
        if n < len(candidates):
            model = KMeans(n_clusters=n, init=coords[seeds], n_init=1, random_state=0).fit(coords)
            chosen = []
            for label, center in enumerate(model.cluster_centers_):
                members = candidates[model.labels_ == label]
                chosen.append(members[np.hypot(*(members - center).T).argmin()])
        else:
            chosen = list(candidates)
        # Number subsamples in a stable reading order (north to south, west to east).
        chosen = sorted((int(r), int(c)) for r, c in chosen)
        for number, (row, col) in enumerate(chosen, start=1):
            points.append(SamplePoint(int(zone), number, row, col, float(distance[row, col])))
    return points
