from dataclasses import dataclass
from dataclasses import field as dc_field
from datetime import date, datetime

import numpy as np
import pytest

from soil_zones import data

BBOX = (-47.7, -16.0, -47.6, -15.9)
SHAPE = (10, 10)


def test_ndvi_with_boa_offset_matches_reflectance():
    red = np.full((2, 2), 1500)
    nir = np.full((2, 2), 5000)
    scl = np.full((2, 2), 4)
    ndvi = data.ndvi_from_dn(red, nir, scl, data.boa_offset({"s2:processing_baseline": "05.10"}, date(2024, 5, 3)))
    np.testing.assert_allclose(ndvi, 0.7778, atol=1e-3)
    assert ndvi.dtype == np.float32


def test_ndvi_old_baseline_without_offset():
    ndvi = data.ndvi_from_dn(np.full((2, 2), 500), np.full((2, 2), 4000), np.full((2, 2), 5),
                             data.boa_offset({"s2:processing_baseline": "02.12"}, date(2021, 5, 29)))
    np.testing.assert_allclose(ndvi, 0.7778, atol=1e-3)


def test_ndvi_nodata_and_cloud_are_nan():
    red = np.array([[0, 1500, 1500]])
    nir = np.array([[5000, 5000, 5000]])
    scl = np.array([[4, 8, 4]])
    ndvi = data.ndvi_from_dn(red, nir, scl, -1000)
    assert np.isnan(ndvi[0, 0]) and np.isnan(ndvi[0, 1])
    assert ndvi[0, 2] == pytest.approx(0.7778, abs=1e-3)


def test_boa_offset_falls_back_to_date():
    assert data.boa_offset({}, date(2022, 1, 24)) == 0
    assert data.boa_offset({}, date(2022, 1, 25)) == -1000
    assert data.boa_offset({"s2:processing_baseline": "garbage"}, date(2023, 1, 1)) == -1000
    assert data.boa_offset({"s2:processing_baseline": "03.01"}, date(2023, 1, 1)) == 0


def test_season_window_crossing_year():
    assert data.season_window(2023, "12-01", "02-28") == (date(2022, 12, 1), date(2023, 2, 28))


def test_season_window_same_year_and_leap_clamp():
    assert data.season_window(2024, "03-15", "05-31") == (date(2024, 3, 15), date(2024, 5, 31))
    assert data.season_window(2023, "12-01", "02-29") == (date(2022, 12, 1), date(2023, 2, 28))


def test_season_window_invalid_format():
    with pytest.raises(ValueError):
        data.season_window(2023, "12/01", "02-28")
    with pytest.raises(ValueError):
        data.season_window(2023, "13-01", "02-28")


def test_completed_seasons():
    assert data.completed_seasons(3, "12-01", "02-28", today=date(2026, 12, 5)) == [2024, 2025, 2026]
    assert data.completed_seasons(3, "12-01", "02-28", today=date(2026, 2, 1)) == [2023, 2024, 2025]


# ---- load_scenes with fake catalog ------------------------------------------------

def square(x0, y0, x1, y1):
    return {"type": "Polygon", "coordinates": [[(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]]}


COVER = square(-48, -16.5, -47, -15.5)
PARTIAL = square(-47.65, -16.5, -47, -15.5)


@dataclass
class Asset:
    href: str


@dataclass
class FakeItem:
    id: str
    datetime: datetime
    properties: dict
    geometry: dict
    assets: dict = dc_field(default_factory=dict)


def make_item(item_id, day, tile="23KKB", geometry=COVER, cloud=5.0, epsg=32723):
    return FakeItem(item_id, datetime.fromisoformat(day), {
        "eo:cloud_cover": cloud, "s2:mgrs_tile": tile, "proj:epsg": epsg, "s2:processing_baseline": "05.10"},
        geometry, {b: Asset(f"{item_id}:{b}") for b in ("B04", "B08", "SCL", "visual")})


class FakeSearch:
    def __init__(self, items):
        self._items = items

    def items(self):
        return iter(self._items)


class FakeCatalog:
    def __init__(self, items):
        self.items = items
        self.datetimes = []
        self.queries = []

    def search(self, collections, bbox, datetime, query):
        self.datetimes.append(datetime)
        self.queries.append(query)
        start, end = (date.fromisoformat(p) for p in datetime.split("/"))
        return FakeSearch([i for i in self.items if start <= i.datetime.date() <= end])


@pytest.fixture
def field_mask():
    mask = np.zeros(SHAPE, bool)
    mask[:, :5] = True
    return mask


@pytest.fixture
def fake_reads(monkeypatch):
    cloudy_in_field = set()

    def read_band(href, bbox, shape):
        item_id, band = href.split(":")
        if band == "B04":
            return np.full(shape, 1500)
        if band == "B08":
            return np.full(shape, 5000)
        scl = np.full(shape, 4)
        if item_id in cloudy_in_field:
            scl[:, :3] = 8  # 60% of the field (left half) is cloudy
        return scl

    monkeypatch.setattr(data, "read_band", read_band)
    monkeypatch.setattr(data, "read_rgb", lambda href, bbox, shape: np.zeros((*shape, 3), np.uint8))
    return cloudy_in_field


def test_load_scenes_uses_window_and_drops_field_cloud(fake_reads, field_mask):
    items = [make_item(f"a{i}", f"2023-01-{10 + i}") for i in range(3)] + \
            [make_item(f"b{i}", f"2024-01-{10 + i}") for i in range(3)]
    fake_reads.add("a0")
    catalog = FakeCatalog(items)
    result = data.load_scenes(BBOX, SHAPE, [2023, 2024], ("12-01", "02-28"), field=field_mask, catalog=catalog)
    assert catalog.datetimes == ["2022-12-01/2023-02-28", "2023-12-01/2024-02-28"]
    used = [s["id"] for r in result.records for s in r["cenas"]]
    assert "a0" not in used and {"a1", "a2"} <= set(used)
    assert result.records[0]["janela"] == "2022-12-01/2023-02-28"
    assert result.scenes.shape[0] == 2


def test_load_scenes_reports_progress_per_season(fake_reads, field_mask):
    items = [make_item(f"a{i}", f"2023-01-{10 + i}") for i in range(3)] + \
            [make_item(f"b{i}", f"2024-01-{10 + i}") for i in range(3)]
    progress = []
    data.load_scenes(BBOX, SHAPE, [2023, 2024], ("12-01", "02-28"), field=field_mask, catalog=FakeCatalog(items),
                     on_progress=lambda current, total: progress.append((current, total)))
    assert progress == [(1, 2), (2, 2)]


def test_load_scenes_requires_two_clean_scenes(fake_reads, field_mask):
    items = [make_item("a0", "2023-01-10"), make_item("a1", "2023-01-11")]
    fake_reads.add("a0")
    with pytest.raises(ValueError, match="2023"):
        data.load_scenes(BBOX, SHAPE, [2023], ("12-01", "02-28"), field=field_mask, catalog=FakeCatalog(items))


def test_single_tile_chosen_across_seasons(fake_reads, field_mask):
    items = [make_item(f"k{i}", f"2023-01-{10 + i}") for i in range(2)] + \
            [make_item(f"k{i}", f"2024-01-{10 + i}") for i in range(2, 4)] + \
            [make_item("h0", "2023-01-20", tile="22KHG", epsg=32722),
             make_item("h1", "2023-01-21", tile="22KHG", epsg=32722),
             make_item("p0", "2023-01-22", tile="23KKC", geometry=PARTIAL)]
    result = data.load_scenes(BBOX, SHAPE, [2023, 2024], ("12-01", "02-28"), field=field_mask, catalog=FakeCatalog(items))
    used = {s["id"] for r in result.records for s in r["cenas"]}
    assert used == {"k0", "k1", "k2", "k3"}
    assert result.tile == "23KKB" and result.epsg == 32723


def test_select_tile_ignores_partial_and_breaks_ties():
    items = [make_item("p0", "2023-01-01", tile="23KKC", geometry=PARTIAL),
             make_item("p1", "2023-01-02", tile="23KKC", geometry=PARTIAL),
             make_item("p2", "2023-01-02", tile="23KKC", geometry=PARTIAL),
             make_item("b0", "2023-01-03", tile="22KHG"), make_item("b1", "2023-01-03", tile="22KHG"),
             make_item("a0", "2023-01-04", tile="21AAA"), make_item("a1", "2023-01-05", tile="21AAA")]
    assert data.select_tile({2023: items}, BBOX) == "21AAA"


def test_select_tile_no_cover_raises():
    with pytest.raises(ValueError, match="Nenhum tile"):
        data.select_tile({2023: [make_item("p", "2023-01-01", geometry=PARTIAL)]}, BBOX)


def test_select_tile_requires_two_covering_items_in_every_season():
    def items(tile, counts):
        return {2023 + n: [make_item(f"{tile}{n}{i}", f"{2023 + n}-01-{10 + i}", tile=tile) for i in range(c)]
                for n, c in enumerate(counts)}

    a, b = items("23AAA", (5, 2, 0)), items("23BBB", (2, 2, 2))
    by_season = {year: a[year] + b[year] for year in a}
    assert data.select_tile(by_season, BBOX) == "23BBB"
    with pytest.raises(ValueError, match="ao menos duas cenas"):
        data.select_tile(a, BBOX)


def test_select_tile_skips_items_without_tile():
    item = make_item("x", "2023-01-01")
    del item.properties["s2:mgrs_tile"]
    with pytest.raises(ValueError, match="Nenhum tile"):
        data.select_tile({2023: [item, item]}, BBOX)


def test_select_tile_uses_field_polygon_instead_of_bbox():
    footprint = square(-47.69, -15.99, -47.61, -15.91)  # covers the field, not the padded bbox
    field_polygon = square(-47.68, -15.98, -47.62, -15.92)
    by_season = {2023: [make_item("f0", "2023-01-10", geometry=footprint), make_item("f1", "2023-01-11", geometry=footprint)]}
    assert data.select_tile(by_season, BBOX, field_polygon) == "23KKB"
    with pytest.raises(ValueError, match="Nenhum tile"):
        data.select_tile(by_season, BBOX)


def test_load_scenes_accepts_tile_covering_field_polygon_only(fake_reads, field_mask):
    footprint = square(-47.69, -15.99, -47.61, -15.91)
    items = [make_item(f"f{i}", f"2023-01-{10 + i}", geometry=footprint) for i in range(2)]
    result = data.load_scenes(BBOX, SHAPE, [2023], ("12-01", "02-28"), field=field_mask, catalog=FakeCatalog(items),
                              field_geometry=square(-47.68, -15.98, -47.62, -15.92))
    assert {s["id"] for s in result.records[0]["cenas"]} == {"f0", "f1"}


def test_scene_cloud_query_default_and_override(fake_reads, field_mask):
    items = [make_item(f"a{i}", f"2023-01-{10 + i}") for i in range(2)]
    catalog = FakeCatalog(items)
    data.load_scenes(BBOX, SHAPE, [2023], ("12-01", "02-28"), field=field_mask, catalog=catalog)
    assert catalog.queries == [{"eo:cloud_cover": {"lt": 60}}]
    catalog = FakeCatalog(items)
    data.load_scenes(BBOX, SHAPE, [2023], ("12-01", "02-28"), field=field_mask, catalog=catalog, max_scene_cloud=30)
    assert catalog.queries == [{"eo:cloud_cover": {"lt": 30}}]


def test_too_few_scenes_message_mentions_both_thresholds(fake_reads, field_mask):
    items = [make_item("a0", "2023-01-10"), make_item("a1", "2023-01-11")]
    fake_reads.add("a0")
    with pytest.raises(ValueError, match="60%.*20%"):
        data.load_scenes(BBOX, SHAPE, [2023], ("12-01", "02-28"), field=field_mask, catalog=FakeCatalog(items))


def test_ndvi_does_not_clip_negative_reflectance():
    ndvi = data.ndvi_from_dn(np.array([[900, 1500]]), np.array([[1100, 5000]]), np.array([[4, 4]]), -1000)
    assert np.isnan(ndvi[0, 0])
    assert ndvi[0, 1] == pytest.approx(0.7778, abs=1e-3)


def test_epsg_from_proj_code():
    item = make_item("x", "2023-01-01")
    del item.properties["proj:epsg"]
    item.properties["proj:code"] = "EPSG:32723"
    assert data.item_epsg(item) == 32723


# ---- raster reads on synthetic GeoTIFFs (no network) -----------------------------

@pytest.fixture
def utm_tiff(tmp_path):
    """Synthetic 10 m band in UTM 22S around (-50.0, -20.0); value = column index + 1."""
    import rasterio
    from rasterio.transform import from_origin
    from rasterio.warp import transform as reproject_points

    (x,), (y,) = reproject_points("EPSG:4326", "EPSG:32722", [-50.0], [-20.0])
    size = 200
    array = np.tile(np.arange(1, size + 1, dtype=np.uint16), (size, 1))
    path = tmp_path / "band.tif"
    profile = {"driver": "GTiff", "width": size, "height": size, "count": 3, "dtype": "uint16", "crs": "EPSG:32722",
               "transform": from_origin(x - 1000, y + 1000, 10, 10)}
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(np.stack([array, array * 2, array * 3]))
    return str(path)


def test_read_band_reprojects_to_field_grid(utm_tiff):
    bbox = (-50.002, -20.002, -49.998, -19.998)  # ~420 m box inside the 2 km raster
    band = data.read_band(utm_tiff, bbox, (40, 40))
    assert band.shape == (40, 40) and band.dtype == np.uint16
    assert (band > 0).all()
    # Value grows eastward and is constant along each column, as in the source raster.
    assert (np.diff(band.astype(int), axis=1) >= 0).all()
    assert band[:, 0].max() - band[:, 0].min() <= 1
    assert band[0, -1] - band[0, 0] == pytest.approx(42, abs=3)  # ~420 m / 10 m


def test_read_band_outside_raster_is_nodata(utm_tiff):
    band = data.read_band(utm_tiff, (-49.9, -19.9, -49.89, -19.89), (5, 5))
    assert (band == 0).all()


def test_read_rgb_channels_last(utm_tiff):
    rgb = data.read_rgb(utm_tiff, (-50.002, -20.002, -49.998, -19.998), (10, 12))
    assert rgb.shape == (10, 12, 3)
    np.testing.assert_array_equal(rgb[..., 1], rgb[..., 0] * 2)


def test_pick_scenes_skips_duplicate_dates_and_caps(fake_reads, field_mask):
    items = [make_item(f"d{i}", f"2023-01-{10 + i // 2:02d}T1{i % 2}:00:00", cloud=i) for i in range(16)]
    accepted = data._pick_scenes(items, BBOX, SHAPE, field_mask, 0.2)
    days = [item.datetime.date() for item, _ in accepted]
    assert len(accepted) == data.MAX_SCENES_PER_SEASON
    assert len(set(days)) == len(days)
    assert [item.id for item, _ in accepted][:2] == ["d0", "d2"]  # least cloudy first, one per day
