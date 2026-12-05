# Management Zones for Soil Sampling

**English** | [Português](README.pt-BR.md)
> Identifies persistent vegetation differences within a field and suggests where to collect soil samples.

**What this project demonstrates**
- Compares a field against itself across growing seasons.
- Separates areas of lower and higher relative vigor and suggests sampling points.
- Produces maps, geographic points and an auditable summary of the scenes used.

## Demo
![Frames from the Olho na Lavoura Instagram reel](docs/reel-instagram.jpg)

The same method in production, presented in the Instagram series *Olho na Lavoura* [@dbctech.br](https://www.instagram.com/dbctech.br/): zones for each center-pivot field based on four growing seasons and, in uniform fields, a single sampling point without inventing zones.

![Management zones over a true-color image](docs/zonas.png)
Zones are ordered from lowest to highest relative NDVI (Normalized Difference Vegetation Index); each Zn marks a suggested sampling point, and the legend shows the percentage of the mapped area. In this demo pivot (Cristalina/GO, soybean window, 2024-2026 seasons) no pair of zones differs by 0.05 or more in relative NDVI, so the output is one zone and one composite sample.

![Mean relative NDVI](docs/ndvi_relativo.png)
Red indicates values below the field median; green indicates values above it.

## How it works
```mermaid
flowchart LR
    A[Field polygon] --> B[Sentinel-2 scenes]
    B --> C[Peak and median per season]
    C --> D[Relative mean across seasons]
    D --> E[Zones and sampling points]
    E --> F[Maps and summary]
```
- For each season, takes each pixel's highest valid NDVI and divides it by the field median.
- Computes the mean across seasons and groups values into ordered zones. Neighboring zones whose mean relative NDVI differs by less than 0.05 (`--min-zone-delta`) are merged, so a uniform field yields a single zone and a recommendation of one composite sample. The uniformity shortcut uses the P5 to P95 spread of the field, so a patch smaller than about 5% of the area may be absorbed; inspect the NDVI map.
- Excludes a 40 m disk at the pivot center and a 20 m strip along the inside edge. A local median reduces thin lines, and patches smaller than 2,500 m² are merged into neighboring zones. The sampling point is placed at the pixel farthest from the boundary of each zone's largest component.
- Zones indicate where to sample soil; they do not diagnose the cause of differences. Laboratory analysis investigates that cause.

## Design decisions
- Public Sentinel-2 L2A imagery from Microsoft Planetary Computer requires no key, but depends on service availability.
- The approximate circular area in Cristalina, GO (Goiás, Brazil), was chosen only for demonstration; it does not represent a cadastral boundary or agronomic recommendation.
- Comparing against the field's own median highlights internal differences without directly comparing crops or properties.

<details>
<summary>Technical details: stack, setup and tests</summary>

- Python 3.12, uv, NumPy, SciPy, scikit-learn, Rasterio, Pillow, PySTAC Client and planetary-computer.
- Each growing season uses a crop-specific window (`--crop soja`: Dec 1 to Feb 28; `--crop milho-safrinha`: Mar 15 to May 31; Cerrado defaults, approximate) or a custom one with `--window MM-DD/MM-DD`, over the last completed seasons. The season label is the calendar year in which the window ends (soja 2024 = Dec 2023 to Feb 2024). Up to six scenes with less than `--max-scene-cloud` (default 60%) whole-scene cloud cover are selected, and scenes with more than `--max-field-cloud` (default 0.2) cloud inside the field are dropped. All scenes come from a single MGRS tile that fully covers the field polygon, with at least two candidate scenes in every season (mosaics are not supported), and reflectance applies the BOA offset (-1000) for processing baseline 04.00 and later. Pixels classified as vegetation or bare soil are used. Pixels without observations in at least half the seasons are excluded from the map.
- Areas and percentages are approximate; percentages use the mapped area as the denominator. Analysis resolution is approximately 10 m; images are enlarged for presentation.
- Run `uv run soil-zones --field demo/field.geojson --seasons 3 --k 3 --out out/` to generate the files. The GeoJSON must contain a single polygon in longitude and latitude (WGS84). The options `--crop`, `--window`, `--max-field-cloud`, `--max-scene-cloud`, `--min-zone-delta`, `--center-radius-m`, `--edge-buffer-m` and `--min-patch-area-m2` adjust exclusions and minimum area; the pivot center is estimated from the center of the polygon's extent.
- Run `uv run pytest -q` for offline tests. A real run requires internet access and no environment variables.

</details>
