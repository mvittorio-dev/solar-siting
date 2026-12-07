# solar-siting

Solar potential at two scales: siting of ground-mounted plants from a DEM (irradiation, yield, LCOE, multi-criteria suitability and an ML siting model), and rooftop potential per building from LiDAR. Version 0.2 adds a worked case study on real terrain and real constraint data in Wiltshire, England, covering utility-scale, community and rooftop solar, agrivoltaics, supply curves and weight sensitivity, with GIS-ready outputs.

![CI](https://github.com/mvittorio-dev/solar-siting/actions/workflows/ci.yml/badge.svg)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)

![Wiltshire case study](docs/figures/wiltshire_applications.png)
*Real terrain and constraints around Trowbridge and Melksham, Wiltshire: utility-scale shortlist, community-solar candidates and an agrivoltaics screen (details below).*

## Background

States, municipalities, utilities and land trusts need to answer the same question: *where can solar go, how much energy will it produce, and at what cost and land-use trade-off?* Commercial tools are expensive, and spreadsheets ignore terrain. This package runs the whole chain in open code:

```
DEM ─▶ slope / aspect ─▶ annual plane-of-array irradiation ─▶ kWh, capacity factor, LCOE
                                   │
grid distance, protected areas, ───┴─▶ AHP weighted overlay ─▶ suitability map
land cover, existing farms ────────────▶ gradient-boosting siting model ─▶ probability map + drivers
```


## Case study on real data: Trowbridge and Melksham, Wiltshire

`python examples/wiltshire_siting.py` runs the whole chain on a 16 x 16 km area of west Wiltshire, and `python examples/rooftop_melksham.py` does the rooftop analysis for a 600 x 600 m block in Melksham. Both run from data shipped in [`data/wiltshire/`](data/wiltshire/README.md), so no download is needed:

| Layer | Source (all open) |
|---|---|
| Terrain, 25 m (from 1 m LIDAR) and 1 m roof surface model | Environment Agency LIDAR Composite 2025 (OGL v3) |
| SSSIs, Cotswolds National Landscape, ancient woodland, provisional farmland grade | Natural England (OGL v3) |
| Woodland | Forestry Commission, National Forest Inventory 2025 (OGL v3) |
| Built-up areas and parishes | ONS boundaries (OGL v3) |
| Power lines with voltage | OpenStreetMap (ODbL) |
| Existing and consented solar farms | DESNZ Renewable Energy Planning Database, Q4 2025 (OGL v3) |
| Building footprints | OS OpenMap - Local (OGL v3) |

The area was picked because it has what a siting study needs in one place: 23 ground-mount solar projects that are built, under construction or consented, a 400 kV substation at Melksham, farmland of every grade, ancient woodland, SSSIs and the edge of a protected landscape. Costs and the all-sky irradiance factor are illustrative assumptions, listed in the `ASSUME` block at the top of the script; change them to match your market. The synthetic generator in `solarsiting.synthetic` is still used by the first demo and the tests, and is labelled as synthetic wherever it appears.

![study area](docs/figures/wiltshire_context.png)

The map shows the inputs on a hillshade of the real terrain: the vale between Trowbridge and Melksham is gentle, the steep ground is at the chalk scarp in the south-east (Salisbury Plain edge) and the Avon valley in the west. Many of the built and consented farms (orange) sit close to the 400 kV and 132 kV lines, which is what you would expect where connection costs matter.

### How the screen works

1. Slope and aspect from the DTM (Horn's method).
2. Capacity density. Fixed south-facing racks at 30 degrees, spaced so that rows do not shade each other at noon on the winter solstice (`row_gcr`). Ground that falls to the south lets rows sit closer; ground that falls to the north spreads them out. With 210 W/m2 modules and 70% of the land usable for rows, flat land holds about 0.54 MWp/ha (`capacity_density_mw_ha`).
3. Exclusions: SSSI, National Landscape, ancient woodland plus a 50 m buffer, other woodland, built-up areas, slope over 10 degrees, and land where density falls below 0.3 MWp/ha. In this area 19,529 of 25,600 ha (76%) remain; see the limits below for why that is too generous.
4. Distances to 33 kV-and-above lines, to 11-33 kV lines and to built-up areas. Lines and towns up to 3 km outside the box are included, so the edges are not penalised.
5. AHP weights from a pairwise matrix (consistency ratio 0.026): grid distance 0.42, capacity density 0.27, farmland grade 0.19 (poorer land scores higher), distance from towns 0.12.
6. Candidate units: developable land cut by a 600 m grid (a stand-in for field boundaries, which are not open data in England), keeping pieces of at least 12 ha. That gives 611 units and about 10.2 GWp of technical potential.

### 1-3. Utility-scale shortlist, community solar, agrivoltaics

These are the three panels of the figure at the top of this page.

- **Utility scale (left).** Colour is the AHP suitability; the ten outlined units are the shortlist (175 MWp on 296 ha). The shortlist is picked best-first, skipping any unit within 1.5 km of one already chosen, so it names ten different places instead of ten neighbouring blocks of one field. The bright band follows the 400 kV and 132 kV lines across flat, grade 3-4 land. None of the ten is on grade 1-2 land. Several shortlisted units touch the edge of the study area; look at the land beyond the edge before treating them as stand-alone sites.
- **Community solar (middle).** 1-5 MWp units (cut on a 300 m grid) within 1 km of a built-up area and 0.5 km of a mapped 11 or 33 kV line, ranked by LCOE with a cheaper distribution connection. 764 units qualify, so the rule narrows the search rather than picks sites. The numbered ten are the cheapest; they are the larger units sitting on a line, mostly north-west of Melksham. Because OSM maps only part of the 11 kV network, some good land is missing from this map.
- **Agrivoltaics screen (right).** Developable land by provisional farmland grade. Grades 1-2 (1,694 ha, red) are best and most versatile land; English policy steers development away from it, so panels there would need to keep the land in genuine farm use (raised or widely spaced arrays with grazing or crops). Grade 3 (14,232 ha) is the planning question in this area: the provisional map does not say whether it is 3a (best and most versatile) or 3b, so a soil survey decides. Grades 4-5 (3,445 ha, blue) are where conventional arrays meet the least farmland objection.

### 4. Capacity and energy by parish

![parish totals](docs/figures/wiltshire_parish_totals.png)

Technical potential per parish (all candidate units) with the shortlisted part in dark blue. Melksham Without, the rural parish around Melksham, alone holds about 1.2 GWp and 1.2 TWh/yr of technical potential. The energy figures use 1,012 kWh/kWp, which follows from the assumed all-sky factor and should be calibrated against PVGIS before use. "Technical potential" here means land that passes the screen times the density; it is not what the grid could take or what the parish would accept. It is useful for asking whether a local target fits on the available land, and for spotting parishes where almost all of it falls on one owner or one landscape.

### 5. Supply curve: MW against $/kWh

![supply curve](docs/figures/wiltshire_supply_curve.png)

Every step is one candidate unit, sorted by its LCOE, which includes a line to the nearest 33 kV-or-higher circuit ($250k/km), a fixed connection cost ($750k), land lease ($1,000/ha/yr), capex of $800/kWp, opex of $15/kWp/yr, a 6% discount rate and 30 years. The curve is almost flat: 9 GWp of units cost between $0.079 and $0.083/kWh. In a small, well-networked area like this, the cost of land and connection hardly separates sites; what separates them is what the model leaves out, mainly the spare capacity at the substation and the queue of projects ahead. The shortlisted units (orange) are spread along the curve rather than sitting at its cheap end, because the AHP rewards farmland grade and distance from towns, which the LCOE does not price. That gap is a useful conversation for a planning committee: the cheapest sites and the least contentious sites are not the same list.

### 6. How much does the shortlist depend on the AHP weights?

![AHP sensitivity](docs/figures/wiltshire_ahp_sensitivity.png)

Each pairwise judgement was moved by up to one step on Saaty's 1-9 scale, at random, 500 times; matrices with a consistency ratio above 0.1 were discarded and the shortlist was re-picked each time with the same spacing rule (`perturb_judgements`, `shortlist_stability`). Seven of the ten units stay on the shortlist in at least 80% of the runs; base-case #10 holds on in about half and #9 in a third, and 32 different units make the list at least once. The practical reading: the top seven are robust to reasonable disagreement about weights, while the last places on the list depend on the judgement calls and should be presented as "one of several similar options".

### 7. Check against where farms have actually been built

![existing farms](docs/figures/wiltshire_existing_farms.png)

The 23 ground-mount projects in the REPD that are built, under construction or consented were placed on the suitability map, taking the best cell within 100 m because REPD coordinates are approximate. 21 of 23 fall on land the screen keeps. Their median suitability percentile is 80, against 73 for random developable points treated the same way (one-sided Mann-Whitney p = 0.27). So the weights point roughly in the direction developers have gone, but with 23 sites the evidence is weak; it does not validate the weights. With more sites (a whole county or region) the same comparison, or the ML model in `fit_siting_model`, becomes a real test.

### Rooftop potential per building from LiDAR

![rooftop](docs/figures/melksham_rooftop.png)

`examples/rooftop_melksham.py` runs `rooftop_potential` on the Environment Agency 1 m first-return DSM with OS footprints for 149 buildings at Bowerhill, Melksham. Roof cells are kept if they are not too steep, not facing north, not on the footprint edge (`edge_px=1` drops walls and misregistration) and part of a plane of at least 8 m2. Left: annual yield per building. Middle: the usable roof planes, coloured by irradiation, which shows south-facing pitches of houses scoring higher than flat industrial roofs. Right: the 15 largest producers.

Of 76,925 m2 of roof, 55,677 m2 (72%) is usable, enough for about 7.8 MWp and 6,000 MWh/yr under the stated assumptions. The 18 buildings with more than 1,000 m2 of roof hold 62% of that energy and the top 10 hold 42%. For a council or a community energy group this says where to knock first: a handful of warehouse owners matter more than hundreds of households. Shading by neighbouring buildings and trees is not modelled, existing rooftop panels are not detected, and structural capacity of the roofs is unknown.

### Implications

- In this area land is not the constraint. Even with an incomplete constraint set, the screen leaves far more land than any plausible target needs; the binding questions are grid capacity, farmland quality (the grade 3a/3b split) and landscape.
- Grid distance dominates both the AHP result and the observed pattern of real farms. Planning for solar here is mostly planning around the 132 kV and 400 kV network and its substations.
- A shortlist is only as stable as its weights. Publishing the sensitivity (which sites are robust, which are marginal) is more honest than publishing a single ranked list.
- Rooftops are concentrated: a few large roofs give a large share of the rooftop potential, and they avoid the farmland and landscape trade-offs entirely.

### Limits of the case study

- Constraints are incomplete: flood zones, rivers, roads, rights of way, heritage assets, residential setbacks, MoD land and existing solar farms are not excluded, so 76% developable is far too high for a real study. The workflow takes any extra mask, so adding them is a few lines.
- Irradiance is a clear-sky model scaled by an assumed all-sky factor (0.55); it gives the right shape but not a bankable number. Calibrate with PVGIS or measured data.
- OSM does not show all 11 and 33 kV lines, and no layer shows spare grid capacity, which in practice decides where projects go.
- Candidate units are grid blocks, not land parcels or ownership boundaries.
- Costs are illustrative US-dollar values, not a market survey.
- Provisional ALC is not suitable for site decisions (Natural England's own wording), and REPD locations are approximate.

## Features

| Module | Contents |
|---|---|
| `terrain` | Horn (1981) slope and aspect, hillshade |
| `sun` | Solar position, Haurwitz clear-sky GHI, isotropic-sky (Liu-Jordan) transposition, annual irradiation for every cell (vectorised) |
| `energy` | PV yield, capacity factor, LCOE with degradation and discounting; row spacing on sloping ground (`row_gcr`), MWp per hectare, site LCOE with grid connection and land lease |
| `rooftop` | Per-building rooftop potential from a LiDAR DSM + footprints: usable area (steep, north-facing and fragmented planes excluded), irradiation, kWp, kWh/yr |
| `suitability` | AHP weights with consistency ratio, weighted overlay with exclusion constraints, ML siting model (presence/background) with permutation importance |
| `screening` | Developable-land mask, candidate units, unit tables, spaced shortlist, community-solar and agrivoltaics screens, supply curve, totals by zone |
| `sensitivity` | Perturbed AHP judgements (kept only if consistent) and shortlist stability |
| `geoout` | GeoTIFF and GeoPackage/GeoParquet writers, rasterize, distance to features (with padding beyond the study area), map scale bar and north arrow |

The core needs only numpy, scipy, pandas, scikit-learn and matplotlib. The case studies and the GIS writers need `pip install ".[gis]"` (rasterio, geopandas, pyarrow, shapely, pyproj).

## Quick start

```bash
pip install -e ".[dev]"
python examples/demo.py               # synthetic landscape, the whole chain in one figure
python examples/wiltshire_siting.py   # real terrain and constraints, six applications
python examples/rooftop_melksham.py   # real 1 m LiDAR, per-building rooftop potential
```

![synthetic demo](docs/figures/solar_siting.png)
*The synthetic demo (`examples/demo.py`): made-up terrain, used to show the whole chain including the ML siting model.*

Every example also takes `--quick` (smaller and faster, output to a temp folder), which is what CI runs.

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

Typical inputs: USGS 3DEP or state LiDAR (1 m DSM), the Environment Agency LIDAR composite in England, and OS, Microsoft or OpenStreetMap building footprints. The output feeds municipal solar maps, community-solar targeting and the demand side of grid planning.

## Real data (free)

- **DEM / DSM:** USGS 3DEP LiDAR (1 m–30 m), Environment Agency LIDAR composite (England, 1 m DTM and DSM), Copernicus GLO-30 (global)
- **Buildings:** Microsoft Global ML Building Footprints, OpenStreetMap
- **Irradiance calibration:** NREL NSRDB (Americas), PVGIS (Europe/Africa/Asia)
- **Constraints:** USGS PAD-US / WDPA protected areas, NLCD / ESA WorldCover land cover, HIFLD transmission lines; in England, Natural England designations and provisional ALC, Forestry Commission NFI, OpenStreetMap power lines
- **Existing projects (UK):** DESNZ Renewable Energy Planning Database
- **Existing installations (for ML):** USPVDB (US Large-Scale Solar Photovoltaic Database), OpenStreetMap `generator:source=solar`

## Policy applications

- Statewide solar siting studies and "dual-use" screening for agrivoltaics
- Brownfield and landfill solar prioritisation
- Community-solar equity analysis (combine with census data)
- Checking whether land-use rules (e.g. setbacks, prime-farmland exclusions) leave enough developable land to meet targets

## Limitations

The synthetic demo's irradiance map uses panel tilt equal to terrain slope; the Wiltshire case study instead assumes fixed 30-degree racks and lets terrain change row spacing. Neither models horizon shading. Irradiance comes from a clear-sky model scaled by an assumed all-sky factor. For project-level design, use measured or typical-year data and a full PV model such as pvlib, SAM or PVsyst. See the case study for limits specific to the real data.

## Maps and GIS files

### Case-study outputs

`examples/wiltshire_siting.py` and `examples/rooftop_melksham.py` write these to [`docs/sample_outputs/wiltshire/`](docs/sample_outputs/wiltshire/) and [`docs/sample_outputs/rooftop/`](docs/sample_outputs/rooftop/), all in British National Grid (EPSG:27700):

| File | Contents |
|---|---|
| `wiltshire_suitability.tif` | 25 m bands: slope_deg, mw_per_ha, dist_grid_33kv_plus_km, ahp_suitability, share_in_top10_under_ahp_perturbation |
| `wiltshire_classes.tif` | developable (0/1), alc_grade (1-5, 6 non-agricultural, 7 urban), agrivoltaic_class (1-4), candidate_unit (0/1) |
| `wiltshire_sites.gpkg` | layers `utility_candidate_units` (611 polygons with hectares, MWp, GWh/yr, connection distance, LCOE, rank, shortlist position, share of AHP samples shortlisted), `utility_shortlist`, `community_solar_candidates`, `agrivoltaic_screen`, `parish_totals`, `repd_ground_mount_check` |
| `wiltshire_units.csv` | the unit table, for spreadsheets |
| `rooftop_buildings.gpkg` | one polygon per building: roof and usable area, mean irradiation, kWp, MWh/yr, mean height, rank |
| `rooftop_potential.tif` | 1 m bands: roof irradiation, usable roof (0/1), height above ground |

### Using the outputs in ArcGIS Pro, QGIS and GeoLibre

The rasters are tiled, compressed GeoTIFFs with overviews and named bands; the GeoPackages hold several layers each. Both open directly (drag into the map, or Add Data in ArcGIS Pro, Layer > Add Layer in QGIS; GeoLibre adds them as layers in the same way). A planner would typically:

- **Review the shortlist on aerial imagery.** Add `utility_shortlist` over the basemap, label by `shortlist_pos`, and check each unit for things the screen does not know about: houses, footpaths, existing panels, drainage. Units that touch the study-area edge need a look at the land beyond it.
- **Change the rules without re-running Python.** In QGIS, Raster Calculator on the two TIFFs, for example `"wiltshire_suitability@4" > 0.7 AND "wiltshire_classes@3" = 3` (high suitability on grade 4-5 land); in ArcGIS Pro, the Raster Calculator tool does the same. To filter vectors, use a definition query (ArcGIS Pro) or a layer filter (QGIS), e.g. `share_in_top >= 0.8`.
- **Add local constraints.** Load the council's own layers (flood zones, conservation areas, allocated sites), then Select by Location / Erase (ArcGIS Pro) or Difference (QGIS Processing) against `utility_candidate_units` and recompute the totals with Zonal Statistics as Table (ArcGIS Pro) or Zonal statistics (QGIS) on `mw_per_ha`.
- **Report by area.** `parish_totals` already carries MWp and GWh/yr per parish for a choropleth; join `wiltshire_units.csv` to the unit polygons on `unit_id` for anything else.
- **Rooftop campaigns.** Symbolise `rooftop_buildings` by `mwh_yr`, sort the attribute table, and export the top rows as a contact list for building owners.

### Synthetic demo outputs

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

## Learning with this repo

If you are studying GIS site selection or energy planning, this repo doubles as a course module: sun and terrain, LCOE and the cost of capital, AHP and how robust a shortlist really is, and the policy questions a model cannot answer. The questions and exercises are in [LEARNING.md](LEARNING.md), with answer sketches you can open after trying them. Corrections and better answers are welcome.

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

- Chen, Y., Yu, J., & Khan, S. (2010). Spatial sensitivity analysis of multi-criteria weights in GIS-based land suitability evaluation. *Environmental Modelling & Software*, 25(12), 1582–1591. https://doi.org/10.1016/j.envsoft.2010.06.001
  Shows how far GIS suitability maps move when AHP weights change; the reason for the shortlist sensitivity analysis in `sensitivity.py`.
- Dupraz, C., Marrou, H., Talbot, G., Dufour, L., Nogier, A., & Ferard, Y. (2011). Combining solar photovoltaic panels and food crops for optimising land use: Towards new agrivoltaic schemes. *Renewable Energy*, 36(10), 2725–2732. https://doi.org/10.1016/j.renene.2011.03.005
  The early agrivoltaics study showing that shared land can produce more crop-plus-energy output than separate uses; background for the agrivoltaics screen.
- Natural England (2026, updated 24 July). *Guide to assessing development proposals on agricultural land*. GOV.UK. https://www.gov.uk/government/publications/agricultural-land-assess-proposals-for-development/guide-to-assessing-development-proposals-on-agricultural-land
  Defines best and most versatile land as grades 1 to 3a and warns that the provisional ALC maps are not suitable for field- or site-level decisions; used for the agrivoltaics classes and the limits.

## Citation and license

See [`CITATION.cff`](CITATION.cff). MIT-licensed.

---
Maintained by Michele Vittorio.
