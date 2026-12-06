# solar-siting

Solar potential at two scales: siting of ground-mounted plants from a DEM (irradiation, yield, LCOE, multi-criteria suitability and an ML siting model), and rooftop potential per building from LiDAR.

![CI](https://github.com/mvittorio-dev/solar-siting/actions/workflows/ci.yml/badge.svg)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)

![demo](docs/figures/solar_siting.png)

## Background

States, municipalities, utilities and land trusts need to answer the same question: *where can solar go, how much energy will it produce, and at what cost and land-use trade-off?* Commercial tools are expensive, and spreadsheets ignore terrain. This package runs the whole chain in open code:

```
DEM ─▶ slope / aspect ─▶ annual plane-of-array irradiation ─▶ kWh, capacity factor, LCOE
                                   │
grid distance, protected areas, ───┴─▶ AHP weighted overlay ─▶ suitability map
land cover, existing farms ────────────▶ gradient-boosting siting model ─▶ probability map + drivers
```

## Features

| Module | Contents |
|---|---|
| `terrain` | Horn (1981) slope and aspect, hillshade |
| `sun` | Solar position, Haurwitz clear-sky GHI, isotropic-sky (Liu-Jordan) transposition, annual irradiation for every cell (vectorised) |
| `energy` | PV yield, capacity factor, LCOE with degradation and discounting |
| `rooftop` | Per-building rooftop potential from a LiDAR DSM + footprints: usable area (steep, north-facing and fragmented planes excluded), irradiation, kWp, kWh/yr |
| `suitability` | AHP weights with consistency ratio, weighted overlay with exclusion constraints, ML siting model (presence/background) with permutation importance |

No heavy GIS stack is needed for the core. Add `[geo]` for rasterio and pvlib.

## Quick start

```bash
pip install -e ".[dev]"
python examples/demo.py
```

```python
from solarsiting import slope_aspect, annual_poa_irradiation, pv_yield, lcoe
slope, aspect = slope_aspect(dem, cellsize=10)
poa = annual_poa_irradiation(slope, aspect, lat_deg=41.3)
kwh, cf = pv_yield(poa)            # per kWp
cost = lcoe(capex_per_kw=1100, energy_kwh_per_kw=kwh)
```

### Rooftop potential

```python
from solarsiting import rooftop_potential
table, usable_mask = rooftop_potential(dsm_1m, building_id_grid, cellsize=1.0, lat_deg=41.3)
table.sort_values("kwh_yr", ascending=False).head()
```

Typical inputs: USGS 3DEP or state LiDAR (1 m DSM) and Microsoft / OpenStreetMap building footprints. The output feeds municipal solar maps, community-solar targeting and the demand side of grid planning.

## Real data (free)

- **DEM / DSM:** USGS 3DEP LiDAR (1 m–30 m), Copernicus GLO-30 (global)
- **Buildings:** Microsoft Global ML Building Footprints, OpenStreetMap
- **Irradiance calibration:** NREL NSRDB (Americas), PVGIS (Europe/Africa/Asia)
- **Constraints:** USGS PAD-US / WDPA protected areas, NLCD / ESA WorldCover land cover, HIFLD transmission lines
- **Existing installations (for ML):** USPVDB (US Large-Scale Solar Photovoltaic Database), OpenStreetMap `generator:source=solar`

## Policy applications

- Statewide solar siting studies and "dual-use" screening for agrivoltaics
- Brownfield and landfill solar prioritisation
- Community-solar equity analysis (combine with census data)
- Checking whether land-use rules (e.g. setbacks, prime-farmland exclusions) leave enough developable land to meet targets

## Limitations

The terrain screening uses panel tilt equal to terrain slope and ignores horizon shading. For project-level design, use measured TMY data and a full PV model such as pvlib, SAM or PVsyst.

## Maps and GIS files

`python examples/gis_outputs.py` writes the results as standard GIS files and draws the map below. Copies are in [`docs/sample_outputs/`](docs/sample_outputs/) (synthetic terrain on a 30 m grid, placed in UTM zone 18N near the Connecticut shore).

![map](docs/figures/solar_sites_map.png)

| File | Contents |
|---|---|
| [`solar.tif`](docs/sample_outputs/solar.tif) | bands: dem, slope_deg, poa_kwh_m2, capacity_factor, lcoe_usd_kwh, ahp_suitability, ml_probability |
| [`candidate_sites.gpkg`](docs/sample_outputs/candidate_sites.gpkg) | contiguous areas in the top 10% of suitability, with mean yield, LCOE and area in hectares |

The GeoTIFFs are tiled and compressed, with overviews and named bands. GeoPackages can hold several layers. Both open directly in ArcGIS Pro (Add Data, or drag into the map), QGIS (Layer > Add Layer, or drag and drop) and GeoLibre, and in Python:

```python
import rasterio
with rasterio.open("docs/sample_outputs/solar.tif") as src:
    print(src.crs, src.descriptions)
    band1 = src.read(1)

import geopandas as gpd
print(gpd.list_layers("docs/sample_outputs/candidate_sites.gpkg"))
gdf = gpd.read_file("docs/sample_outputs/candidate_sites.gpkg")
```

The writers are in `solarsiting.geoout` (`write_geotiff`, `write_vector`, `polygons_from_labels`), so you can produce the same outputs from your own data. They need `pip install ".[gis]"` (rasterio, geopandas, pyarrow).

## References

- Horn, B. K. P. (1981). Hill shading and the reflectance map. *Proceedings of the IEEE*, 69(1), 14–47. https://doi.org/10.1109/PROC.1981.11918
  The slope and aspect finite-difference scheme used in `terrain.py`, which drives the tilted-surface irradiance.
- Liu, B. Y. H., & Jordan, R. C. (1963). The long-term average performance of flat-plate solar-energy collectors. *Solar Energy*, 7(2), 53–74. https://doi.org/10.1016/0038-092X(63)90006-9
  The isotropic-sky model for transposing horizontal irradiance onto tilted panels in `sun.py`.
- Haurwitz, B. (1945). Insolation in relation to cloudiness and cloud density. *Journal of Meteorology*, 2(3), 154–166. https://doi.org/10.1175/1520-0469(1945)002<0154:IIRTCA>2.0.CO;2
  The clear-sky irradiance model used when no measured irradiance is available.
- Saaty, T. L. (1980). *The Analytic Hierarchy Process*. McGraw-Hill.
  The Analytic Hierarchy Process behind the pairwise weighting of siting criteria in `suitability.py`.
- Al Garni, H. Z., & Awasthi, A. (2017). Solar PV power plant site selection using a GIS-AHP based approach with application in Saudi Arabia. *Applied Energy*, 206, 1225–1240. https://doi.org/10.1016/j.apenergy.2017.10.024
  A worked GIS-AHP solar site-selection study with the same criteria structure (terrain, irradiance, distance to grid and roads, exclusions).

## Citation and license

See [`CITATION.cff`](CITATION.cff). MIT-licensed.

---
Maintained by Michele Vittorio.
