# Real-data sample: Trowbridge and Melksham, Wiltshire (England)

A small, openly licensed extract used by `examples/wiltshire_siting.py` and
`examples/rooftop_melksham.py`. Everything here is real public data; nothing is
synthetic. It was downloaded on 5 December 2026 with `scripts/fetch_wiltshire_data.py`,
which you can re-run to refresh the files or point at another area.

- Study area: British National Grid (EPSG:27700) 380000-396000 E, 152000-168000 N
  (16 x 16 km around Trowbridge, Melksham, Bradford on Avon and the north edge of Westbury).
- Context layers (built-up areas and power lines) reach 3 km beyond that box, so distances near
  the edge are not cut short.
- Rooftop block: 390750-391350 E, 161850-162450 N (600 x 600 m at Bowerhill, Melksham).

Why here: the area has a dense mix of operational and consented solar farms, a 400 kV
substation at Melksham, farmland of every provisional grade, ancient woodland, SSSIs and the
edge of the Cotswolds National Landscape, all published as open data.

## Files

| File | Contents | Source | Licence |
|---|---|---|---|
| `dtm_25m.tif` | Bare-earth elevation (m above Ordnance Datum), resampled server-side from 1 m to 25 m, float32, 640 x 640 | Environment Agency, LIDAR Composite DTM 1 m (2025) | OGL v3 |
| `rooftop/dsm_1m.tif` | First-return surface model, 1 m, 600 x 600 (roofs, trees) | Environment Agency, LIDAR Composite First Return DSM 1 m (2025) | OGL v3 |
| `rooftop/dtm_1m.tif` | Bare-earth model, 1 m, same grid | Environment Agency, LIDAR Composite DTM 1 m (2025) | OGL v3 |
| `rooftop/buildings_os.gpkg` | 149 building footprints wholly inside the rooftop block | Ordnance Survey, OS OpenMap - Local buildings (via Esri UK's hosted copy) | OGL v3 (OS OpenData) |
| `constraints.gpkg` / `sssi` | Sites of Special Scientific Interest | Natural England | OGL v3 |
| `constraints.gpkg` / `aonb` | Areas of Outstanding Natural Beauty (now "National Landscapes"); here the Cotswolds | Natural England | OGL v3 |
| `constraints.gpkg` / `ancient_woodland` | Ancient Woodland Inventory | Natural England | OGL v3 |
| `constraints.gpkg` / `alc_provisional` | Provisional Agricultural Land Classification (grades 1-5, non-agricultural, urban) | Natural England | OGL v3 |
| `constraints.gpkg` / `woodland_nfi` | National Forest Inventory England 2025 | Forestry Commission | OGL v3 |
| `constraints.gpkg` / `built_up_areas` | Built Up Areas (December 2024) boundaries | Office for National Statistics | ONS geography licence (OGL v3) |
| `constraints.gpkg` / `parishes` | Parishes and non-civil-parished areas (December 2023), generalised | Office for National Statistics | ONS geography licence (OGL v3) |
| `power_lines_osm.gpkg` | Power lines and cables (`power=line/minor_line/cable`) with voltage; `voltage_kv` parsed from the first listed voltage | OpenStreetMap, via the "OpenStreetMap Power Lines for Europe" live layer on ArcGIS Online | ODbL 1.0 |
| `solar_farms_repd.gpkg` | Solar PV projects of any status (36 records): name, capacity, status, mounting | DESNZ Renewable Energy Planning Database, Q4 2025 extract (University of Manchester hosted copy) | OGL v3 |

Sizes: about 3.5 MB at the top level and 1.3 MB in `rooftop/`; no file is over 2.5 MB.

## Required attribution

- Contains Environment Agency information © Environment Agency copyright and/or database right 2025. All rights reserved. Licensed under the Open Government Licence v3.0.
- © Natural England copyright. Contains Ordnance Survey data © Crown copyright and database right 2024.
- © Forestry Commission copyright. Contains Ordnance Survey data © Crown copyright and database right 2026.
- Source: Office for National Statistics licensed under the Open Government Licence v3.0. Contains OS data © Crown copyright and database right.
- Contains OS data © Crown copyright and database right (OS OpenMap - Local).
- Contains public sector information licensed under the Open Government Licence v3.0 (Renewable Energy Planning Database, DESNZ).
- Power lines © OpenStreetMap contributors, available under the Open Database Licence (https://www.openstreetmap.org/copyright). The power-line file is kept separate from the OGL layers so the ODbL applies to it alone.

Open Government Licence v3.0: https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/

## Things to know before using these data

- **OSM is incomplete for the distribution network.** 400, 275 and 132 kV lines are well mapped;
  11 and 33 kV lines are mapped only in places, and underground cables mostly not at all. Real
  connection options come from the distribution network operator (here National Grid Electricity
  Distribution), whose network maps and capacity data have their own terms and are not included.
  The National Grid transmission route maps were left out on purpose: their terms forbid commercial use.
- **REPD points are approximate** (often a centroid or the address of the site) and the database
  only covers projects above 150 kW. Treat them as "about here", not as site boundaries.
- **The provisional ALC map is coarse.** Natural England says these maps are "not at a scale suitable
  or accurate for assessment of individual fields or sites", and in this sample grade 3 is not split
  into 3a (best and most versatile) and 3b. Field surveys decide.
- **Missing constraints.** No flood zones, rivers, roads, public rights of way, listed buildings,
  scheduled monuments, Ministry of Defence land or residential setbacks. Several of these are open
  data too (for example the Environment Agency flood map); add them before drawing conclusions.
- **OS OpenMap - Local buildings are generalised**: terraces and joined buildings are often merged
  into one footprint, so "per building" in the rooftop example sometimes means "per block".
- **LIDAR dates vary**: the composite mixes surveys from 2016/17 to 2024/25, so recent buildings and
  solar farms may be missing or partly built.
