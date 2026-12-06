# Management Zones for Soil Sampling

**English** | [Português](README.pt-BR.md)
> Identifies persistent vegetation differences within a field and suggests where to collect soil samples.

**What this project demonstrates**
- Compares a field against itself across growing seasons.
- Separates areas of lower and higher relative vigor and suggests sampling points.
- Produces maps, composite-sample point layers (GeoJSON, KML, shapefile) and an auditable summary of the scenes used.

## Demo
![Frames from the Olho na Lavoura Instagram reel](docs/reel-instagram.jpg)

The same method, presented in the Instagram series *Olho na Lavoura* [@dbctech.br](https://www.instagram.com/dbctech.br/): zones for each center-pivot field based on four growing seasons and, in uniform fields, a single sampling point without inventing zones.

![Management zones over a true-color image](docs/zonas.png)
Zones are ordered from lowest to highest relative NDVI (Normalized Difference Vegetation Index); dots mark the subsample points of each zone's composite sample (Zn labels the first one), and the legend shows the percentage of the mapped area. In this demo pivot (Cristalina/GO, soybean window, 2024-2026 seasons) no pair of zones differs by 0.05 or more in relative NDVI, so the output is one zone and one composite sample of 10 subsamples; the pivot center found by the circle fit is the excluded disk in the middle.

![Mean relative NDVI](docs/ndvi_relativo.png)
Red indicates values below the field median; green indicates values above it.

## Sampling guide (PDF)
`--pdf` also writes `guia-amostragem.pdf`, a two-page A4 "Guia de Amostragem" (sampling guide, in Portuguese) for the field team: page 1 has the field identification, the verdict (uniform field or N management zones), the number of composite samples (one per zone) and subsamples per zone, a depth box to fill in, both maps and the zone table with relative NDVI per season; page 2 has a map of the numbered points drawn from their real coordinates, the point table (latitude/longitude with 5 decimals, collected box, notes), the method with the run's real parameters, limitations and a signature block for the agronomist (CREA). Every number comes from the run outputs. `--field-name` and `--municipality` fill the identification; `uv run soil-zones-guide <out>` rebuilds the PDF from an existing output folder. The layout holds up to 60 points (two compact columns from 13 points on); above that the CLI exits with an error and the GeoJSON/KML layers should be used instead. Rendering uses WeasyPrint (HTML/CSS, no browser) with bundled IBM Plex fonts (SIL OFL) and fetches nothing from the network. [Demo guide](docs/guia-amostragem.pdf).

## How it works
```mermaid
flowchart LR
    A[Field polygon] --> B[Sentinel-2 scenes]
    B --> C[Peak and median per season]
    C --> D[Relative mean across seasons]
    D --> E[Zones persistent across seasons]
    E --> G[Composite-sample subsample points]
    G --> F[Maps, GeoJSON, KML, shapefile, summary]
```
- For each season, takes each pixel's highest valid NDVI and divides it by the field median.
- Computes the mean across seasons and groups values into ordered zones. Neighboring zones whose mean relative NDVI differs by less than 0.05 (`--min-zone-delta`) are merged, so a uniform field yields a single zone and a recommendation of one composite sample. The uniformity shortcut uses the P5 to P95 spread of the field, so a patch smaller than about 5% of the area may be absorbed; inspect the NDVI map.
- **Persistence across seasons:** two neighboring zones are kept apart only if the difference between them reaches `--min-zone-delta` in at least two thirds of the seasons (`--min-persistence`, never fewer than two seasons when two or more are analyzed: 2 of 2, 2 of 3, 3 of 4). A single anomalous season (hail, drought, a planting failure) therefore cannot create a zone on its own. The summary lists each zone's mean relative NDVI per season so the decision can be audited. With a single season, persistence is not evaluated and the summary says so.
- **Pivot center:** estimated from the field boundary with a circle fit (deterministic RANSAC plus least squares), so it works for full, half and quarter pivots, not just at the middle of the polygon's extent. A 40 m disk (`--center-radius-m`) around it is excluded. If the boundary is not a circular arc (a rectangular field, or a pivot with an attached strip), no center is excluded and the summary carries a notice; pass `--pivot-center=LON,LAT` to set it or `--pivot-center none` to disable it.
- Excludes a 20 m strip along the inside edge (`--edge-buffer-m`). A local median reduces thin lines, and patches smaller than 2,500 m² are merged into neighboring zones.
- **Composite samples:** each zone gets one composite sample made of 10 subsample points (`--subsamples`). Candidates are pixels at least 20 m (`--subsample-edge-m`) from any other zone or excluded area, and pixels outside the zone's 5th to 95th percentile of relative NDVI (wheel tracks, outliers) are skipped. Points are placed by k-means over the candidate pixels (seeded by farthest-point sampling, so runs are deterministic) and snapped to a candidate pixel, so each subsample stands for a similar share of the zone area and a zone split into patches is sampled in every sizable patch. A zone too small for the requested count gets fewer subsamples (reported per zone in the summary); only a zone with no pixel at that distance relaxes it, and each point records the edge distance it actually achieved. The number of subsamples and the edge distance are agronomic choices; the defaults are placeholders to be set by the agronomist.
- **Area cap:** polygons larger than 200 ha (`--max-area-ha`) are rejected before any download, with a message showing the polygon area.
- Zones indicate where to sample soil; they do not diagnose the cause of differences. Laboratory analysis investigates that cause.

## Design decisions
- Public Sentinel-2 L2A imagery from Microsoft Planetary Computer requires no key, but depends on service availability.
- The approximate circular area in Cristalina, GO (Goiás, Brazil), was chosen only for demonstration; it does not represent a cadastral boundary or agronomic recommendation.
- Comparing against the field's own median highlights internal differences without directly comparing crops or properties.
- Not validated agronomically: the crop windows, the persistence rule, the subsample count and the edge distances are reasoned defaults, not calibrated against soil laboratory results. Checking that soil properties differ more between zones than within them requires laboratory data and an agronomist.

<details>
<summary>Technical details: stack, setup and tests</summary>

- Python 3.12, uv, NumPy, SciPy, scikit-learn, Rasterio, Shapely, pyshp, Pillow, PySTAC Client and planetary-computer.
- Each growing season uses a crop-specific window (`--crop soja`: Dec 1 to Feb 28; `--crop milho-safrinha`: Mar 15 to May 31; Cerrado defaults, approximate) or a custom one with `--window MM-DD/MM-DD`, over the last completed seasons. The season label is the calendar year in which the window ends (soja 2024 = Dec 2023 to Feb 2024). Up to six scenes with less than `--max-scene-cloud` (default 60%) whole-scene cloud cover are selected, and scenes with more than `--max-field-cloud` (default 0.2) cloud inside the field are dropped. All scenes come from a single MGRS tile that fully covers the field polygon, with at least two candidate scenes in every season (mosaics are not supported), and reflectance applies the BOA offset (-1000) for processing baseline 04.00 and later. Pixels classified as vegetation or bare soil are used. Pixels without observations in at least half the seasons are excluded from the map.
- Areas and percentages are approximate; percentages use the mapped area as the denominator. Analysis resolution is approximately 10 m; images are enlarged for presentation.
- Run `uv run soil-zones --field demo/field.geojson --seasons 3 --k 3 --out out/` to generate the files. The GeoJSON must contain a single polygon in longitude and latitude (WGS84). The options `--crop`, `--window`, `--max-field-cloud`, `--max-scene-cloud`, `--min-zone-delta`, `--min-persistence`, `--pivot-center`, `--center-radius-m`, `--edge-buffer-m`, `--min-patch-area-m2`, `--subsamples`, `--subsample-edge-m` and `--max-area-ha` adjust the method; `uv run soil-zones --help` lists them.
- Outputs in `--out`: `zonas.png`, `ndvi_relativo.png`, `resumo.json`, `zonas.geojson` (one MultiPolygon per zone with area and mean relative NDVI), `pontos_coleta.geojson` (subsample points with zone, subsample number and edge distance in meters), `zonas_pontos.kml` (zones and points in one document, for Google Earth or field apps) and `shapefile.zip` (`zonas` and `pontos_coleta` layers with `.prj` in WGS84), plus `guia-amostragem.pdf` with `--pdf`. All geometries are WGS84 longitude/latitude.
- Run `uv run pytest -q` for offline tests: synthetic rasters and GeoTIFFs, a mocked STAC catalog, an end-to-end CLI run with the satellite download replaced by synthetic NDVI, and round-trips of every export format. A real run requires internet access and no environment variables.

</details>
