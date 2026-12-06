import numpy as np
import pytest
from scipy import ndimage

from soil_zones.processing import (
    classify,
    clean_patches,
    merge_inconsistent_zones,
    pivot_center,
    relative_ndvi,
    required_seasons,
    sampling_points,
    seasonal_relative_ndvi,
    usable_field,
    zone_season_means,
)


def test_median_normalization_and_clouds():
    field = np.array([[True, True], [True, False]])
    seasons = np.array([[[[.2, .4], [np.nan, .9]], [[.4, .2], [np.nan, .9]]], [[[.4, .8], [np.nan, .9]], [[.8, .4], [np.nan, .9]]]])
    result = relative_ndvi(seasons, field)
    np.testing.assert_allclose(result[0], [1, 1])
    assert np.isnan(result[1]).all()


def test_zones_are_ordered_stable_and_points_inside():
    index = np.tile(np.repeat([.7, 1., 1.3], 10), (20, 1))
    field = np.ones(index.shape, bool)
    zones = classify(index, field)
    np.testing.assert_array_equal(zones, classify(index, field))
    assert [zones[0, i] for i in (0, 10, 20)] == [1, 2, 3]
    for point in sampling_points(zones):
        assert zones[point.row, point.col] == point.zone


def test_small_patch_cleanup_preserves_mask():
    zones = np.ones((10, 10), dtype=int)
    zones[5, 5] = 2
    zones[0, 0] = 0
    cleaned = clean_patches(zones, 3)
    assert cleaned[5, 5] == 1
    assert cleaned[0, 0] == 0


def test_uniform_field_one_zone():
    index = np.full((10, 10), .8)
    zones = classify(index, np.ones_like(index, dtype=bool))
    assert np.unique(zones).tolist() == [1]
    points = sampling_points(zones)
    assert {p.zone for p in points} == {1} and len(points) == 10


def test_track_exclusions_and_largest_patch_sampling():
    y, x = np.indices((101, 101))
    field = (y - 50)**2 + (x - 50)**2 <= 48**2
    usable = usable_field(field, 10, center_radius=40, edge_buffer=20, center=pivot_center(field))
    index = np.ones(field.shape)
    index[15:35, 25:45] = .6
    index[50, 50:95] = .6
    index[65:85, 55:75] = 1.4
    zones = classify(index, usable, min_pixels=25)
    assert set(np.unique(zones)) == {0, 1, 2, 3}
    assert zones[20, 30] == 1
    assert zones[50, 80] != 1
    points = sampling_points(zones, index=index)
    for point in points:
        row, col = point.row, point.col
        assert usable[row, col]
        assert not (row == 50 and 50 <= col < 95)
        assert np.hypot(row - 50, col - 50) * 10 >= 40
        assert ndimage.distance_transform_edt(np.pad(field, 1))[row + 1, col + 1] * 10 > 20


def test_noise_only_field_is_one_zone():
    rng = np.random.default_rng(0)
    index = 1 + rng.normal(0, 0.01, (40, 40))
    zones = classify(index, np.ones(index.shape, bool))
    assert np.unique(zones).tolist() == [1]


def test_close_zones_are_merged_demo_like():
    rng = np.random.default_rng(1)
    index = np.tile(np.repeat([0.911, 0.987, 1.002], 15), (30, 1)) + rng.normal(0, 0.005, (30, 45))
    zones = classify(index, np.ones(index.shape, bool))
    assert np.unique(zones).tolist() == [1, 2]
    assert zones[15, 5] == 1
    assert zones[15, 20] == zones[15, 35] == 2


def test_negative_min_delta_rejected():
    with pytest.raises(ValueError):
        classify(np.ones((5, 5)), np.ones((5, 5), bool), min_delta=-1)


# ---- pivot center ---------------------------------------------------------------

@pytest.fixture
def grid():
    return np.indices((121, 121))


@pytest.mark.parametrize("name,expected", [("full", (60, 60)), ("half", (60, 60)), ("quarter", (60, 60))])
def test_pivot_center_full_and_partial_pivots(grid, name, expected):
    y, x = grid
    disk = (y - 60)**2 + (x - 60)**2 <= 55**2
    field = {"full": disk, "half": disk & (y <= 60), "quarter": disk & (y <= 60) & (x >= 60)}[name]
    center = pivot_center(field)
    assert center is not None
    # Within 2 px (20 m at 10 m pixels); the bbox center of a quarter pivot would be ~27 px off.
    assert np.hypot(center[0] - expected[0], center[1] - expected[1]) <= 2


def test_pivot_center_off_bbox_center(grid):
    """A half pivot's center sits on its straight edge, not at the middle of its extent."""
    y, x = grid
    half = ((y - 60)**2 + (x - 60)**2 <= 55**2) & (y <= 60)
    rows, _ = np.where(half)
    cy, _ = pivot_center(half)
    assert abs(cy - 60) <= 1 and abs((rows.min() + rows.max()) / 2 - 60) > 25


@pytest.mark.parametrize("name", ["rectangle", "ellipse", "triangle", "pivot_with_strip", "tiny"])
def test_pivot_center_rejects_non_pivots(grid, name):
    y, x = grid
    rect = np.zeros((121, 121), bool)
    rect[10:110, 20:100] = True
    fields = {
        "rectangle": rect,
        "ellipse": ((y - 60) / 55)**2 + ((x - 60) / 35)**2 <= 1,
        "triangle": (y >= 10) & (x >= 10) & (y + x <= 110),
        "pivot_with_strip": ((y - 40)**2 + (x - 70)**2 <= 35**2) | ((y > 70) & (y < 110) & (x > 20) & (x < 100)),
        "tiny": (y - 60)**2 + (x - 60)**2 <= 2**2,
    }
    assert pivot_center(fields[name]) is None


def test_usable_field_without_center_keeps_middle():
    y, x = np.indices((101, 101))
    field = (y - 50)**2 + (x - 50)**2 <= 48**2
    assert usable_field(field, 10, 40, 20)[50, 50]
    assert not usable_field(field, 10, 40, 20, center=(50, 50))[50, 50]
    assert not usable_field(field, 10, 40, 20)[50, 2]


# ---- persistence across seasons -------------------------------------------------

@pytest.mark.parametrize("n,fraction,expected", [(1, 2 / 3, 1), (2, 2 / 3, 2), (3, 2 / 3, 2), (4, 2 / 3, 3),
                                                 (5, 2 / 3, 4), (3, 1.0, 3), (3, 0.1, 2)])
def test_required_seasons(n, fraction, expected):
    assert required_seasons(n, fraction) == expected


@pytest.mark.parametrize("n,fraction", [(0, 0.5), (3, 0), (3, 1.5)])
def test_required_seasons_invalid(n, fraction):
    with pytest.raises(ValueError):
        required_seasons(n, fraction)


def _seasons_with_patch(patch_values):
    """Peak-NDVI stacks (seasons, scenes, rows, cols): 0.8 everywhere, a 10x10 patch per season."""
    seasons = np.full((len(patch_values), 2, 30, 30), 0.8)
    for s, value in enumerate(patch_values):
        seasons[s, :, 5:15, 5:15] = value
    return seasons


def test_single_bad_season_does_not_create_zone():
    field = np.ones((30, 30), bool)
    seasons = _seasons_with_patch([0.8, 0.8, 0.4])  # hail/drought in one season only
    seasonal = seasonal_relative_ndvi(seasons, field)
    index = relative_ndvi(seasons, field, seasonal)
    assert index[10, 10] == pytest.approx((1 + 1 + 0.5) / 3)
    # The mean alone would split the patch into its own zone...
    assert len(np.unique(classify(index, field))) == 2
    # ...but it is not persistent, so it is merged.
    assert np.unique(classify(index, field, seasonal=seasonal)).tolist() == [1]


@pytest.mark.parametrize("patch", [[0.6, 0.6, 0.6], [0.6, 0.6, 0.8], [0.8, 0.6, 0.6]])
def test_persistent_zone_survives(patch):
    field = np.ones((30, 30), bool)
    seasons = _seasons_with_patch(patch)
    seasonal = seasonal_relative_ndvi(seasons, field)
    zones = classify(relative_ndvi(seasons, field, seasonal), field, seasonal=seasonal)
    assert np.unique(zones).tolist() == [1, 2]
    assert zones[10, 10] == 1 and zones[25, 25] == 2


def test_two_seasons_require_both():
    field = np.ones((30, 30), bool)
    seasons = _seasons_with_patch([0.8, 0.4])
    seasonal = seasonal_relative_ndvi(seasons, field)
    assert np.unique(classify(relative_ndvi(seasons, field, seasonal), field, seasonal=seasonal)).tolist() == [1]


def test_unobserved_season_does_not_count_as_separation():
    zones = np.ones((10, 10), int)
    zones[:, 5:] = 2
    seasonal = np.ones((3, 10, 10))
    seasonal[:, :, 5:] = 1.2
    seasonal[1:, :, 5:] = np.nan  # zone 2 seen in only one season
    index = np.where(zones == 2, 1.2, 1.0)
    assert np.unique(merge_inconsistent_zones(zones, index, seasonal, 0.05, 2)).tolist() == [1]


def test_zone_season_means():
    zones = np.array([[1, 1, 2, 0]])
    seasonal = np.array([[[0.9, 0.95, 1.1, 5.0]], [[np.nan, np.nan, 1.2, 5.0]]])
    assert zone_season_means(zones, seasonal) == {1: [0.925, None], 2: [1.1, 1.2]}


# ---- composite sampling points --------------------------------------------------

def test_composite_points_spread_inside_zones_and_away_from_edges():
    zones = np.zeros((60, 60), np.int16)
    zones[5:55, 5:30] = 1
    zones[5:55, 30:55] = 2
    points = sampling_points(zones, n_subsamples=8, min_edge_px=3)
    for zone in (1, 2):
        own = [p for p in points if p.zone == zone]
        assert [p.subsample for p in own] == list(range(1, 9))
        assert len({(p.row, p.col) for p in own}) == 8
        coords = np.array([(p.row, p.col) for p in own])
        assert all(zones[r, c] == zone for r, c in coords)
        assert all(p.edge_distance >= 3 for p in own)
        # Spread: no two subsamples within 5 px, and they span most of the zone's length.
        pairwise = np.hypot(*(coords[:, None] - coords[None]).transpose(2, 0, 1))
        assert pairwise[np.triu_indices(8, 1)].min() > 5
        assert np.ptp(coords[:, 0]) >= 30


def test_composite_points_are_area_balanced_not_edge_hugging():
    """Each subsample should represent a similar share of the zone, not sit on its perimeter."""
    y, x = np.indices((101, 101))
    zones = ((y - 50)**2 + (x - 50)**2 <= 45**2).astype(np.int16)
    points = sampling_points(zones, n_subsamples=10, min_edge_px=2)
    coords = np.array([(p.row, p.col) for p in points])
    candidates = np.argwhere(zones > 0)
    owner = np.hypot(*(candidates[:, None] - coords[None]).transpose(2, 0, 1)).argmin(axis=1)
    shares = np.bincount(owner, minlength=10) / len(candidates)
    assert shares.min() > 0.05 and shares.max() < 0.16
    radii = np.hypot(coords[:, 0] - 50, coords[:, 1] - 50)
    assert (radii < 40).all()  # none pushed to the 43 px edge limit


def test_atypical_pixels_avoided_unless_nothing_else():
    zones = np.ones((30, 30), np.int16)
    index = np.ones((30, 30))
    index[15, :] = 0.5  # one wheel track (3% of the zone)
    assert any(p.row == 15 for p in sampling_points(zones, 30, 0))
    assert not any(p.row == 15 for p in sampling_points(zones, 30, 0, index))
    assert len(sampling_points(zones, 6, 0, np.full((30, 30), np.nan))) == 6


def test_sampling_points_deterministic():
    rng = np.random.default_rng(3)
    zones = (rng.random((40, 40)) > 0.5).astype(np.int16) + 1
    assert sampling_points(zones, 5, 0) == sampling_points(zones, 5, 0)


def test_composite_points_cover_every_patch():
    zones = np.zeros((40, 80), np.int16)
    zones[5:35, 5:35] = 1
    zones[5:35, 45:75] = 1
    points = sampling_points(zones, n_subsamples=6, min_edge_px=2)
    assert {p.col < 40 for p in points} == {True, False}


def test_narrow_zone_falls_back_to_available_pixels():
    zones = np.zeros((20, 20), np.int16)
    zones[10, 2:18] = 1  # one pixel wide: no pixel is 2 px from the edge
    points = sampling_points(zones, n_subsamples=4, min_edge_px=2)
    assert len(points) == 4
    assert all(zones[p.row, p.col] == 1 and p.edge_distance < 2 for p in points)


def test_small_zone_gets_fewer_subsamples():
    zones = np.zeros((20, 20), np.int16)
    zones[5:12, 5:12] = 1  # only the 3x3 core is >= 3 px from the edge
    points = sampling_points(zones, n_subsamples=15, min_edge_px=3)
    assert len(points) == 9
    assert all(p.edge_distance >= 3 for p in points)


@pytest.mark.parametrize("n,edge", [(0, 2), (3, -1)])
def test_sampling_points_invalid_arguments(n, edge):
    with pytest.raises(ValueError):
        sampling_points(np.ones((5, 5), int), n, edge)
