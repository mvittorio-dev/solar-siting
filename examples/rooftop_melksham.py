"""Rooftop solar potential per building from real LiDAR: Bowerhill, Melksham (Wiltshire, England).

    python examples/rooftop_melksham.py            # files in docs/sample_outputs/rooftop, figure in docs/figures
    python examples/rooftop_melksham.py --quick    # coarser sun sampling, temp folder (CI)

Inputs (real, in data/wiltshire/rooftop, see the README there): Environment Agency 1 m LIDAR first-return
DSM and DTM (OGL v3) and OS OpenMap Local building footprints (OGL v3) for a 600 x 600 m block that mixes
an industrial estate with streets of houses. The all-sky factor and module assumptions are illustrative.
"""
import argparse
import pathlib
import tempfile

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy import ndimage

from solarsiting import hillshade, rooftop_potential
from solarsiting.geoout import (add_north_arrow, add_scalebar, extent, rasterize, read_raster, write_geotiff,
                                write_vector)

ap = argparse.ArgumentParser()
ap.add_argument("--quick", action="store_true")
args = ap.parse_args()
import geopandas as gpd  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "wiltshire" / "rooftop"
OUT = pathlib.Path(tempfile.mkdtemp()) if args.quick else ROOT / "docs" / "sample_outputs" / "rooftop"
FIG = OUT if args.quick else ROOT / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)
LAT, CLEARNESS = 51.36, 0.55          # clearness: assumed all-sky factor, calibrate with PVGIS
BLUE, ORANGE, INK, MUTED, GRID = "#257de0", "#f47230", "#191919", "#666666", "#dddddd"
plt.rcParams.update({"font.size": 9, "axes.titlesize": 10, "axes.edgecolor": MUTED, "xtick.color": MUTED,
                     "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False})

dsm, T, CRS = read_raster(DATA / "dsm_1m.tif")
dtm, _, _ = read_raster(DATA / "dtm_1m.tif")
dsm = np.where(np.isnan(dsm), dtm, dsm)
bld = gpd.read_file(DATA / "buildings_os.gpkg")
ids = rasterize(bld, T, dsm.shape, values="building_id")

table, usable, poa = rooftop_potential(dsm, ids, cellsize=1.0, lat_deg=LAT, clearness=CLEARNESS, edge_px=1,
                                       return_poa=True, day_step=30 if args.quick else 7,
                                       hour_step=1.0 if args.quick else 0.5)
height = ndimage.mean(dsm - dtm, ids, table.index.to_numpy())
table["mean_height_m"] = height
table["mwh_yr"] = table.kwh_yr / 1e3
table["usable_share"] = table.usable_m2 / table.roof_m2
b = bld.merge(table, left_on="building_id", right_index=True).sort_values("mwh_yr", ascending=False)
b["rank"] = np.arange(1, len(b) + 1)
tot = b.mwh_yr.sum()
big = b[b.roof_m2 >= 1000]
print(f"{len(b)} buildings, {b.roof_m2.sum():,.0f} m2 of roof, {b.usable_m2.sum():,.0f} m2 usable "
      f"({b.usable_m2.sum() / b.roof_m2.sum():.0%}); {b.kwp.sum() / 1e3:,.2f} MWp, {tot:,.0f} MWh/yr")
print(f"{len(big)} buildings with >= 1,000 m2 of roof hold {big.mwh_yr.sum() / tot:.0%} of the energy; "
      f"the top 10 hold {b.head(10).mwh_yr.sum() / tot:.0%}")

write_vector(b.round(3), OUT / "rooftop_buildings.gpkg", "buildings")
write_geotiff(OUT / "rooftop_potential.tif",
              np.stack([np.where(ids > 0, poa, np.nan).round(1), usable.astype("float32"),
                        (dsm - dtm).round(2)]).astype("float32"), T, CRS, nodata=np.nan, predictor=2,
              band_names=["roof_poa_kwh_m2_yr", "usable_roof", "height_above_ground_m"],
              tags={"source": "EA LIDAR Composite 1 m DSM/DTM (OGL v3), OS OpenMap Local buildings (OGL v3)"})

# ---------------------------------------------------------------- figure
E = extent(T, dsm.shape)
hs = hillshade(dsm, 1.0)
fig, axs = plt.subplots(1, 3, figsize=(19, 6.6), gridspec_kw={"width_ratios": [1, 1, 0.8]})
for ax in axs[:2]:
    ax.imshow(hs, cmap="gray", extent=E, vmin=0.2, vmax=1.0)
    ax.set_xlabel("easting (m, British National Grid)"); ax.set_ylabel("northing (m)")
    ax.ticklabel_format(useOffset=False, style="plain")
    add_scalebar(ax, 0.1, 1000.0); add_north_arrow(ax, loc=(0.95, 0.06))
ax = axs[0]
b.plot(ax=ax, column="mwh_yr", cmap="viridis", edgecolor="white", lw=0.4, legend=True,
       legend_kwds={"shrink": 0.75, "label": "annual yield per building (MWh/yr)"})
for _, r_ in b.head(10).iterrows():
    c = r_.geometry.representative_point()
    ax.annotate(str(r_["rank"]), (c.x, c.y), fontsize=7.5, fontweight="bold", ha="center", va="center",
                bbox=dict(boxstyle="circle,pad=0.2", fc="white", ec=ORANGE, lw=1))
ax.set_title("Annual rooftop yield per building (top 10 numbered)", loc="left")
ax = axs[1]
im = ax.imshow(np.ma.masked_where(~usable, poa), cmap="inferno", extent=E, interpolation="nearest",
               vmin=np.percentile(poa[usable], 2), vmax=np.percentile(poa[usable], 98))
b.boundary.plot(ax=ax, color="white", lw=0.4)
fig.colorbar(im, ax=ax, shrink=0.75, label="irradiation on usable roof (kWh/m2/yr)")
ax.set_title("Usable roof planes from the 1 m DSM (steep, north-facing,\nedge and small fragments removed)",
             loc="left")
ax = axs[2]
top = b.head(15).iloc[::-1]
ax.barh([f"#{r}  ({a:,.0f} m2 roof)" for r, a in zip(top["rank"], top.roof_m2)], top.mwh_yr, color=BLUE,
        height=0.7)
for k, v in enumerate(top.mwh_yr):
    ax.text(v, k, f" {v:,.0f}", va="center", fontsize=8, color=INK)
ax.set_xlabel("MWh per year"); ax.grid(axis="x", color=GRID, lw=0.6); ax.set_axisbelow(True)
ax.set_xlim(0, top.mwh_yr.max() * 1.18)
ax.set_title(f"15 largest producers ({b.head(15).mwh_yr.sum() / tot:.0%} of {tot:,.0f} MWh/yr\n"
             f"from {len(b)} buildings)", loc="left")
fig.text(0.01, -0.01, "EA LIDAR Composite 1 m DSM/DTM, (c) Environment Agency 2025; OS OpenMap Local buildings, "
         "contains OS data (c) Crown copyright and database right. Both OGL v3. Yield assumes 200 W/m2 modules "
         "at 70% cover of usable roof, PR 0.8, no shading by neighbours or trees.", fontsize=7, color=MUTED)
fig.tight_layout()
fig.savefig(FIG / "melksham_rooftop.png", dpi=120, bbox_inches="tight", facecolor="white")
print("wrote", sorted(p.name for p in OUT.iterdir()))
