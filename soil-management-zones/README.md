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
Zones are ordered from lowest to highest relative NDVI (Normalized Difference Vegetation Index); Z1, Z2 and Z3 mark the suggested points, and the legend shows the percentage of the mapped area.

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
- Computes the mean across seasons and groups values into ordered zones.
- Excludes a 40 m disk at the pivot center and a 20 m strip along the inside edge. A local median reduces thin lines, and patches smaller than 2,500 m² are merged into neighboring zones. The sampling point is placed at the pixel farthest from the boundary of each zone's largest component.
- Zones indicate where to sample soil; they do not diagnose the cause of differences. Laboratory analysis investigates that cause.

## Design decisions
- Public Sentinel-2 L2A imagery from Microsoft Planetary Computer requires no key, but depends on service availability.
- The approximate circular area in Cristalina, GO (Goiás, Brazil), was chosen only for demonstration; it does not represent a cadastral boundary or agronomic recommendation.
- Comparing against the field's own median highlights internal differences without directly comparing crops or properties.

<details>
<summary>Technical details: stack, setup and tests</summary>

- Python 3.12, uv, NumPy, SciPy, scikit-learn, Rasterio, Pillow, PySTAC Client and planetary-computer.
- Each growing season covers January through June of a complete year; up to six scenes with less than 20% scene cloud cover are selected. Pixels classified as vegetation or bare soil are used. Pixels without observations in at least half the seasons are excluded from the map.
- Areas and percentages are approximate; percentages use the mapped area as the denominator. Analysis resolution is approximately 10 m; images are enlarged for presentation.
- Run `uv run soil-zones --field demo/field.geojson --seasons 3 --k 3 --out out/` to generate the files. The GeoJSON must contain a single polygon in longitude and latitude (WGS84). The options `--center-radius-m`, `--edge-buffer-m` and `--min-patch-area-m2` adjust exclusions and minimum area; the pivot center is estimated from the center of the polygon's extent.
- Run `uv run pytest -q` for offline tests. A real run requires internet access and no environment variables.

</details>
