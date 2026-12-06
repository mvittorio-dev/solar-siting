"""Real-terrain case study: solar siting around Trowbridge and Melksham, Wiltshire (England).

    python examples/wiltshire_siting.py            # full run: files in docs/sample_outputs/wiltshire,
                                                   # figures in docs/figures
    python examples/wiltshire_siting.py --quick    # 50 m grid, fewer samples, temp folder (CI)

Everything spatial is real and ships in data/wiltshire (see its README for sources and licences):
Environment Agency LIDAR DTM resampled to 25 m, Natural England SSSIs, National Landscape (AONB),
ancient woodland and provisional Agricultural Land Classification, Forestry Commission woodland,
ONS built-up areas and parishes, OpenStreetMap power lines and the DESNZ Renewable Energy Planning
Database. Costs and the all-sky irradiance factor are illustrative assumptions (see ASSUME below).

Applications shown:
  1. utility-scale shortlist (AHP suitability over candidate units)
  2. community solar (small units near a town and an 11-33 kV line)
  3. agrivoltaics screening (farmland grade on developable land)
  4. capacity and energy totals by parish
  5. LCOE supply curve (MW vs $/kWh, grid connection included)
  6. sensitivity of the shortlist to the AHP judgements
  7. check against where solar farms have actually been built or consented
"""
import argparse
import pathlib
import tempfile

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from rasterio.transform import Affine, rowcol

from solarsiting import (agrivoltaic_classes, ahp_weights, annual_poa_irradiation, candidate_units,
                         capacity_density_mw_ha, community_solar_mask, developable, hillshade,
                         perturb_judgements, row_gcr, shortlist_stability, site_lcoe, slope_aspect,
                         supply_curve, unit_table, weighted_overlay, winter_noon_elevation, zone_totals)
from solarsiting.screening import select_shortlist
from solarsiting.geoout import (add_north_arrow, add_scalebar, distance_to, extent, polygons_from_labels,
                                rasterize, read_raster, resample_mean, write_geotiff, write_vector)
from solarsiting.screening import AGRIVOLTAIC_CLASSES, ALC_CODES

ap = argparse.ArgumentParser()
ap.add_argument("--quick", action="store_true", help="coarser grid, fewer samples, temp folder (CI)")
args = ap.parse_args()

import geopandas as gpd  # noqa: E402  (after argparse so --help works without the GIS stack)

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "wiltshire"
OUT = pathlib.Path(tempfile.mkdtemp()) if args.quick else ROOT / "docs" / "sample_outputs" / "wiltshire"
FIG = OUT if args.quick else ROOT / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------- assumptions (illustrative)
ASSUME = dict(
    lat=51.34,                 # centre of the study area
    clearness=0.55,            # all-sky / clear-sky ratio; calibrate against PVGIS before real use
    tilt=30.0,                 # fixed south-facing racks
    performance_ratio=0.85,
    max_slope=10.0,            # degrees
    min_mw_per_ha=0.30,        # drop steep north-facing land where rows must be spread out
    ancient_woodland_buffer_m=50.0,
    unit_block_m=600.0,        # candidate units: developable land cut by a 600 m grid (<= 36 ha)
    min_unit_ha=12.0,          # about 6 MWp at typical density
    shortlist_min_sep_km=1.5,  # shortlisted units must be this far apart (distinct places)
    capex_per_kw=800.0, opex_per_kw_yr=15.0, land_cost_per_ha_yr=1000.0, rate=0.06, years=30,
    hv_line_cost_per_km=250_000.0, hv_connection_fixed=750_000.0,     # utility scale, 33 kV and up
    lv_line_cost_per_km=100_000.0, lv_connection_fixed=150_000.0,     # community, 11-33 kV
    shortlist_size=10,
)
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, MUTED, GRID = "#191919", "#666666", "#dddddd"
plt.rcParams.update({"font.size": 9, "axes.titlesize": 10, "axes.edgecolor": MUTED, "axes.labelcolor": INK,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False,
                     "axes.spines.right": False})

# ---------------------------------------------------------------- terrain
dtm, T, CRS = read_raster(DATA / "dtm_25m.tif")
factor = 2 if args.quick else 1
if factor > 1:
    dtm, T = resample_mean(dtm, factor), T @ Affine.scale(factor)
cell = T.a
cell_ha = cell * cell / 1e4
shape = dtm.shape
slope, aspect = slope_aspect(dtm, cell)
gcr = row_gcr(slope, aspect, ASSUME["tilt"], winter_noon_elevation(ASSUME["lat"]))
mw_per_ha = capacity_density_mw_ha(gcr)
poa_plane = float(annual_poa_irradiation(ASSUME["tilt"], 180.0, ASSUME["lat"], clearness=ASSUME["clearness"],
                                         day_step=15 if args.quick else 5, hour_step=0.5))
kwh_per_kw = ASSUME["performance_ratio"] * poa_plane
print(f"grid {shape[1]} x {shape[0]} at {cell:.0f} m; plane-of-array {poa_plane:.0f} kWh/m2/yr "
      f"-> {kwh_per_kw:.0f} kWh/kWp (assumed clearness {ASSUME['clearness']})")

# ---------------------------------------------------------------- real constraint layers
gpkg = DATA / "constraints.gpkg"
L = {n: gpd.read_file(gpkg, layer=n) for n in gpd.list_layers(gpkg).name}
woodland = L["woodland_nfi"][L["woodland_nfi"].CATEGORY == "Woodland"]
ancient_buf = L["ancient_woodland"].buffer(ASSUME["ancient_woodland_buffer_m"]).to_frame("geometry")
power = gpd.read_file(DATA / "power_lines_osm.gpkg")
hv = power[power.voltage_kv >= 33]                        # 33, 132, 275, 400 kV
dist_lines = power[power.voltage_kv.isin([11, 33])]       # distribution network
repd = gpd.read_file(DATA / "solar_farms_repd.gpkg")

ex = {"SSSI": rasterize(L["sssi"], T, shape).astype(bool),
      "National Landscape (AONB)": rasterize(L["aonb"], T, shape).astype(bool),
      "Ancient woodland + 50 m": rasterize(ancient_buf, T, shape, all_touched=True).astype(bool),
      "Woodland (NFI)": rasterize(woodland, T, shape).astype(bool),
      "Built-up area": rasterize(L["built_up_areas"], T, shape).astype(bool)}
alc = L["alc_provisional"].assign(code=L["alc_provisional"].ALC_GRADE.map(ALC_CODES).fillna(0).astype(int))
alc_grade = rasterize(alc, T, shape, values="code")
ex["Urban (ALC)"] = alc_grade == 7
dist_grid = distance_to(hv, T, shape, pad_m=3000)              # lines and towns are stored 3 km beyond
dist_dist = distance_to(dist_lines, T, shape, pad_m=3000)       # the study area so edge cells are fair
dist_town = distance_to(L["built_up_areas"], T, shape, pad_m=3000)

dev = developable(slope, ex.values(), ASSUME["max_slope"], ASSUME["min_mw_per_ha"], mw_per_ha)
for k, v in ex.items():
    print(f"  excluded by {k:<26} {v.mean():6.1%}")
print(f"developable land: {dev.sum() * cell_ha:,.0f} ha of {dev.size * cell_ha:,.0f} ha ({dev.mean():.0%})")

# ---------------------------------------------------------------- 1. AHP suitability + utility units
names = ["capacity density", "grid distance", "farmland grade", "distance from towns"]
P = [[1, 1 / 2, 2, 2],          # row criterion vs column criterion, Saaty 1-9 scale
     [2, 1, 2, 3],
     [1 / 2, 1 / 2, 1, 2],
     [1 / 2, 1 / 3, 1 / 2, 1]]
w, cr = ahp_weights(P)
print("AHP weights:", dict(zip(names, np.round(w, 3))), f"CR = {cr:.3f}")
grade_score = np.clip(np.where(alc_grade == 6, 5, alc_grade), 1, 5).astype(float)   # higher = poorer land
layers = [mw_per_ha, dist_grid, grade_score, np.minimum(dist_town, 2.0)]
dirs = [+1, -1, +1, +1]
suit = weighted_overlay(layers, w, dirs, constraints=[~dev])

block = int(round(ASSUME["unit_block_m"] / cell))
units = candidate_units(dev, block, min_px=int(np.ceil(ASSUME["min_unit_ha"] / cell_ha)))
cap_mw = np.where(units > 0, mw_per_ha * cell_ha, 0.0)
U = unit_table(units, {"suitability": suit, "mw_per_ha": mw_per_ha, "dist_grid_km": dist_grid,
                       "dist_distribution_km": dist_dist, "dist_town_km": dist_town, "mw": cap_mw},
               cell * cell, sums=("mw",))
from scipy import ndimage  # noqa: E402

ids = U.unit_id.to_numpy()
U["connect_km"] = ndimage.minimum(dist_grid, units, ids)            # nearest point of the unit
U["connect_dist_km"] = ndimage.minimum(dist_dist, units, ids)
U["alc_grade"] = ndimage.median(alc_grade.astype(float), units, ids)
U["gwh_yr"] = U.mw * kwh_per_kw / 1e3
U["lcoe_usd_kwh"] = site_lcoe(U.mw * 1e3, kwh_per_kw, U.connect_km, ASSUME["capex_per_kw"],
                              ASSUME["hv_line_cost_per_km"], ASSUME["hv_connection_fixed"], U.hectares,
                              ASSUME["land_cost_per_ha_yr"], ASSUME["opex_per_kw_yr"], ASSUME["rate"],
                              ASSUME["years"])
U["rank"] = U.suitability.rank(ascending=False, method="first").astype(int)
com = np.array(ndimage.center_of_mass(np.ones(shape), units, ids))            # (row, col) of unit centres
U["x_km"], U["y_km"] = (T.c + (com[:, 1] + 0.5) * T.a) / 1e3, (T.f + (com[:, 0] + 0.5) * T.e) / 1e3
xy = U[["x_km", "y_km"]].to_numpy()
pick = select_shortlist(U.suitability, xy, ASSUME["shortlist_size"], ASSUME["shortlist_min_sep_km"])
U["shortlist_pos"] = 0
U.loc[U.index[pick], "shortlist_pos"] = np.arange(1, len(pick) + 1)
U["shortlist"] = U.shortlist_pos > 0
print(f"{len(U)} candidate units, {U.mw.sum():,.0f} MW technical potential; "
      f"shortlist {U[U.shortlist].mw.sum():.0f} MW on {U[U.shortlist].hectares.sum():.0f} ha")

# ---------------------------------------------------------------- 2. community solar
comm_mask = community_solar_mask(dev, dist_town, dist_dist, max_settlement_km=1.0, max_line_km=0.5)
cunits = candidate_units(comm_mask, int(round(300 / cell)), min_px=int(np.ceil(2.0 / cell_ha)))  # <= 9 ha
C = unit_table(cunits, {"mw": np.where(cunits > 0, mw_per_ha * cell_ha, 0.0), "dist_town_km": dist_town},
               cell * cell, sums=("mw",))
C["connect_dist_km"] = ndimage.minimum(dist_dist, cunits, C.unit_id.to_numpy())
C = C[C.mw.between(1, 5)].copy()
C["lcoe_usd_kwh"] = site_lcoe(C.mw * 1e3, kwh_per_kw, C.connect_dist_km, ASSUME["capex_per_kw"],
                              ASSUME["lv_line_cost_per_km"], ASSUME["lv_connection_fixed"], C.hectares,
                              ASSUME["land_cost_per_ha_yr"], ASSUME["opex_per_kw_yr"], ASSUME["rate"],
                              ASSUME["years"])
C["community_rank"] = C.lcoe_usd_kwh.rank(method="first").astype(int)
print(f"community solar: {len(C)} units of 1-5 MW within 1 km of a town and 0.5 km of an 11-33 kV line, "
      f"{C.mw.sum():.0f} MW")

# ---------------------------------------------------------------- 3. agrivoltaics
agv = agrivoltaic_classes(alc_grade, dev)
agv_ha = {AGRIVOLTAIC_CLASSES[k]: float((agv == k).sum() * cell_ha) for k in AGRIVOLTAIC_CLASSES}
for k, v in agv_ha.items():
    print(f"  {k:<55} {v:7,.0f} ha")
bmv_short = U[U.shortlist & (U.alc_grade <= 2)]
print(f"shortlisted units on grade 1-2 land: {len(bmv_short)}")

# ---------------------------------------------------------------- 4. totals by parish
par = L["parishes"].dissolve(by="PARNCP23NM", as_index=False)
par["zone_id"] = np.arange(1, len(par) + 1)
zones = rasterize(par, T, shape, values="zone_id")
short_mask = np.isin(units, U.unit_id[U.shortlist])
Z = zone_totals(zones, {"technical_mw": np.where(units > 0, cap_mw, 0),
                        "shortlist_mw": np.where(short_mask, cap_mw, 0),
                        "developable_ha": dev * cell_ha},
                dict(zip(par.zone_id, par.PARNCP23NM)))
Z["technical_gwh_yr"] = Z.technical_mw * kwh_per_kw / 1e3
Z["zone_ha"] = np.bincount(zones.ravel(), minlength=len(par) + 1)[1:][Z.zone_id - 1] * cell_ha
Z = Z.sort_values("technical_mw", ascending=False).reset_index(drop=True)
print(Z.head(5)[["zone", "technical_mw", "technical_gwh_yr", "shortlist_mw"]].round(1).to_string(index=False))

# ---------------------------------------------------------------- 5. supply curve
S = supply_curve(U, mw="mw", cost="lcoe_usd_kwh")
for target in (100, 1000, 5000, 9000):
    hit = S[S.cum_mw >= target]
    if len(hit):
        print(f"  the {target:,}th MW costs ${hit.lcoe_usd_kwh.iloc[0]:.3f}/kWh")

# ---------------------------------------------------------------- 6. AHP sensitivity
W = perturb_judgements(P, n=60 if args.quick else 500, steps=1, seed=1)
stab, freq = shortlist_stability(layers, dirs, W, units, top_k=ASSUME["shortlist_size"], base_weights=w,
                                 xy=xy, min_sep=ASSUME["shortlist_min_sep_km"])
assert (stab.base_shortlist_pos.to_numpy() == U.shortlist_pos.to_numpy()).all()
U = U.merge(stab.drop(columns="base_shortlist_pos"), on="unit_id")
robust = U[U.shortlist & (U.share_in_top >= 0.8)]
fragile = U[U.shortlist & (U.share_in_top < 0.5)]
print(f"{len(W)} consistent perturbed judgement sets; {len(robust)} of {ASSUME['shortlist_size']} "
      f"shortlisted units stay on the shortlist in >= 80% of them, {len(fragile)} in < 50%; "
      f"{(U.share_in_top > 0).sum()} units make the shortlist at least once")

# ---------------------------------------------------------------- 7. existing and consented farms
ground = repd[(repd.mounting == "Ground") & repd.status.isin(
    ["Operational", "Under Construction", "Awaiting Construction"])].copy()
SEARCH_M = 100                                # REPD coordinates are approximate
row, col = rowcol(T, ground.geometry.x.to_numpy(), ground.geometry.y.to_numpy())
row, col = np.clip(np.asarray(row), 0, shape[0] - 1), np.clip(np.asarray(col), 0, shape[1] - 1)
r = int(round(SEARCH_M / cell))               # REPD points are approximate: look within SEARCH_M
pad = np.pad(np.nan_to_num(suit, nan=-1), r, constant_values=-1)
dev_vals = np.sort(suit[dev])
best = np.array([pad[i:i + 2 * r + 1, j:j + 2 * r + 1].max() for i, j in zip(row, col)])
ground["suitability"] = np.where(best >= 0, best, np.nan)
ground["percentile"] = np.where(best >= 0, np.searchsorted(dev_vals, best) / len(dev_vals) * 100, np.nan)
ground["on_developable"] = best >= 0
from scipy.stats import mannwhitneyu  # noqa: E402
# fair baseline: the same "best cell within SEARCH_M" rule applied to random developable points
rr, cc = np.nonzero(dev)
pick_bg = np.random.default_rng(7).choice(len(rr), 3000, replace=False)
bg = np.array([pad[i:i + 2 * r + 1, j:j + 2 * r + 1].max() for i, j in zip(rr[pick_bg], cc[pick_bg])])
bg_pct = np.searchsorted(dev_vals, bg) / len(dev_vals) * 100
print(f"REPD ground-mount sites (built or consented): {len(ground)}; on developable land: "
      f"{ground.on_developable.sum()}; median suitability percentile {np.nanmedian(ground.percentile):.0f} "
      f"(random developable points under the same rule: {np.median(bg_pct):.0f}; one-sided Mann-Whitney "
      f"p = {mannwhitneyu(ground.percentile.dropna(), bg_pct, alternative='greater').pvalue:.2f})")

# ---------------------------------------------------------------- GIS outputs
TAGS = {"study_area": "Trowbridge-Melksham, Wiltshire, England", "crs": "British National Grid",
        "data": "real public data (see data/wiltshire/README.md); costs and clearness are assumptions"}
write_geotiff(OUT / "wiltshire_suitability.tif",
              np.stack([slope.round(1), mw_per_ha.round(2), dist_grid.round(2), suit.round(3),
                        freq.round(2)]).astype("float32"),
              T, CRS, nodata=np.nan, tags=TAGS, predictor=2,
              band_names=["slope_deg", "mw_per_ha", "dist_grid_33kv_plus_km", "ahp_suitability",
                          "share_in_top10_under_ahp_perturbation"])
write_geotiff(OUT / "wiltshire_classes.tif", np.stack([dev, alc_grade, agv, units > 0]).astype("uint8"),
              T, CRS, nodata=255, tags=TAGS,
              band_names=["developable", "alc_grade_1to5_6nonag_7urban", "agrivoltaic_class", "candidate_unit"])
upoly = polygons_from_labels(units, T, CRS).dissolve(by="class_id", as_index=False)
upoly = upoly.rename(columns={"class_id": "unit_id"}).drop(columns=["class", "area_m2"])
sites = upoly.merge(U, on="unit_id").round(4)
gpkg_out = OUT / "wiltshire_sites.gpkg"
gpkg_out.unlink(missing_ok=True)
write_vector(sites, gpkg_out, "utility_candidate_units")
write_vector(sites[sites.shortlist], gpkg_out, "utility_shortlist")
cpoly = polygons_from_labels(cunits, T, CRS).dissolve(by="class_id", as_index=False)
cpoly = cpoly.rename(columns={"class_id": "unit_id"}).drop(columns=["class", "area_m2"])
csites = cpoly.merge(C[["unit_id", "mw", "hectares", "dist_town_km", "connect_dist_km", "lcoe_usd_kwh",
                        "community_rank"]], on="unit_id").round(4)
write_vector(csites, gpkg_out, "community_solar_candidates")
apoly = polygons_from_labels(agv, T, CRS, names=AGRIVOLTAIC_CLASSES, min_pixels=4)
write_vector(apoly.rename(columns={"class": "agrivoltaic_class"}), gpkg_out, "agrivoltaic_screen")
write_vector(par.merge(Z.drop(columns="zone"), on="zone_id").round(3), gpkg_out, "parish_totals")
write_vector(ground.round(3), gpkg_out, "repd_ground_mount_check")
U.round(4).to_csv(OUT / "wiltshire_units.csv", index=False)

# ---------------------------------------------------------------- figures
km = 1e-3
E = tuple(v * km for v in extent(T, shape))
hs = hillshade(dtm, cell)
BUA = "#f3ede2"


def to_km(g):
    return g.set_geometry(g.geometry.scale(km, km, origin=(0, 0)))


def basemap(ax, title):
    ax.imshow(hs, cmap="gray", extent=E, vmin=0.2, vmax=1.0, interpolation="bilinear", alpha=0.9)
    to_km(L["built_up_areas"]).plot(ax=ax, facecolor=BUA, edgecolor="#9e9e9e", lw=0.4)
    ax.set_title(title, loc="left", pad=14)
    ax.set_xlabel("easting (km, British National Grid)"); ax.set_ylabel("northing (km)")
    ax.set_xlim(E[0], E[1]); ax.set_ylim(E[2], E[3]); ax.set_aspect("equal")


def furniture(ax, color="black"):
    add_scalebar(ax, 2, 1.0, color=color); add_north_arrow(ax, loc=(0.95, 0.06), color=color)


def towns(ax):
    for name, (x, y) in {"Trowbridge": (385.6, 157.9), "Melksham": (390.3, 163.9),
                         "Bradford on Avon": (382.4, 161.6), "Westbury": (387.0, 152.6)}.items():
        ax.text(x, y, name, fontsize=8, ha="center", va="center", color=INK,
                bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.8))


def numbered(ax, gdf, col, edge):
    for _, r_ in gdf.iterrows():
        c = r_.geometry.representative_point()
        ax.annotate(str(int(r_[col])), (c.x, c.y), xytext=(7, 7), textcoords="offset points", fontsize=7.5,
                    fontweight="bold", color=INK, ha="center", va="center",
                    bbox=dict(boxstyle="circle,pad=0.2", fc="white", ec=edge, lw=1))


def save(fig, name):
    fig.savefig(FIG / name, dpi=120, bbox_inches="tight", facecolor="white"); plt.close(fig)


bua_patch = Patch(facecolor=BUA, edgecolor="#9e9e9e", label="Built-up area (ONS)")

# Figure 1: context with every real layer
fig, ax = plt.subplots(figsize=(8.6, 8))
basemap(ax, "Study area: real terrain and constraints, Trowbridge-Melksham (16 x 16 km)")
to_km(woodland).plot(ax=ax, color="#2e7d32", alpha=0.55, lw=0)
to_km(L["ancient_woodland"]).plot(ax=ax, facecolor="none", edgecolor="#1b4d1f", hatch="////", lw=0.4)
to_km(L["sssi"]).plot(ax=ax, facecolor="none", edgecolor="#6a4ce2", hatch="\\\\\\\\", lw=1.0)
to_km(L["aonb"]).plot(ax=ax, facecolor="none", edgecolor="#6a4ce2", lw=1.6, ls="--")
for kvs, lw, ls in [((400, 275), 2.2, "-"), ((132,), 1.3, "-"), ((33,), 0.8, "--")]:
    sel = power[power.voltage_kv.isin(kvs)]
    if len(sel):
        to_km(sel).plot(ax=ax, color="black", lw=lw, ls=ls)
op = repd[(repd.mounting == "Ground") & (repd.status == "Operational")]
pipe = repd[(repd.mounting == "Ground") & repd.status.isin(["Under Construction", "Awaiting Construction"])]
for g, face in [(op, ORANGE), (pipe, "white")]:
    ax.scatter(g.geometry.x * km, g.geometry.y * km, s=12 + 2.5 * g.capacity_mw.fillna(2), facecolor=face,
               edgecolor=ORANGE, lw=1.4, zorder=5)
towns(ax); furniture(ax)
handles = [bua_patch, Patch(color="#2e7d32", alpha=0.55, label="Woodland (NFI)"),
           Patch(facecolor="none", edgecolor="#1b4d1f", hatch="////", label="Ancient woodland"),
           Patch(facecolor="none", edgecolor="#6a4ce2", hatch="\\\\\\\\", label="SSSI"),
           Line2D([], [], color="#6a4ce2", ls="--", lw=1.6, label="Cotswolds National Landscape"),
           Line2D([], [], color="black", lw=2.2, label="400 / 275 kV line (OSM)"),
           Line2D([], [], color="black", lw=1.3, label="132 kV line"),
           Line2D([], [], color="black", lw=0.8, ls="--", label="33 kV line"),
           Line2D([], [], marker="o", ls="", mfc=ORANGE, mec=ORANGE, label="Solar farm, operational (REPD)"),
           Line2D([], [], marker="o", ls="", mfc="white", mec=ORANGE, mew=1.4,
                  label="Solar farm, consented or building")]
ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(1.01, 1), frameon=False, fontsize=8)
ax.text(1.02, 0.0, "Marker area ~ capacity (MW).\nHillshade: EA LIDAR DTM at 25 m.\n"
        "Contains Environment Agency,\nNatural England, Forestry Commission,\nONS, OS and DESNZ data (OGL v3).\n"
        "Power lines (c) OpenStreetMap\ncontributors (ODbL).", transform=ax.transAxes, fontsize=7,
        color=MUTED, va="bottom")
save(fig, "wiltshire_context.png")

# Figure 2: three applications side by side
fig, axs = plt.subplots(1, 3, figsize=(19, 7.4))
ax = axs[0]
basemap(ax, "1  Utility scale: AHP suitability and shortlist")
im = ax.imshow(np.ma.masked_invalid(suit), cmap="viridis", extent=E, vmin=np.nanpercentile(suit, 2),
               vmax=np.nanpercentile(suit, 98), interpolation="nearest")
fig.colorbar(im, ax=ax, orientation="horizontal", shrink=0.8, pad=0.1, label="suitability (higher is better)")
sl = to_km(sites[sites.shortlist])
sl.boundary.plot(ax=ax, color="white", lw=2.6); sl.boundary.plot(ax=ax, color=ORANGE, lw=1.4)
numbered(ax, sl, "shortlist_pos", ORANGE)
to_km(hv).plot(ax=ax, color="black", lw=0.7)
furniture(ax)
ax = axs[1]
basemap(ax, "2  Community solar: 1-5 MW units within 1 km of a town, 0.5 km of a line")
to_km(dist_lines).plot(ax=ax, color="black", lw=0.6, ls="--")
cm_ = to_km(csites)
cm_.plot(ax=ax, facecolor=AQUA, edgecolor="none", alpha=0.75)
best10 = cm_[cm_.community_rank <= 10]
best10.boundary.plot(ax=ax, color=ORANGE, lw=1.4)
numbered(ax, best10, "community_rank", ORANGE)
towns(ax); furniture(ax)
ax.legend(handles=[Patch(facecolor=AQUA, alpha=0.75, label=f"candidate land ({len(cm_)} units, 1-5 MW)"),
                   Patch(facecolor="none", edgecolor=ORANGE, lw=1.4, label="10 lowest-LCOE units (numbered)"),
                   Line2D([], [], color="black", lw=0.6, ls="--", label="11 / 33 kV line (OSM)"), bua_patch],
          loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=2, fontsize=8, frameon=False)
ax = axs[2]
basemap(ax, "3  Agrivoltaics screen: farmland grade of developable land")
agv_cols = ["#b2182b", "#f4a582", "#4393c3", "#92c5de"]
ax.imshow(np.ma.masked_equal(agv, 0), cmap=ListedColormap(agv_cols),
          norm=BoundaryNorm([0.5, 1.5, 2.5, 3.5, 4.5], 4), extent=E, interpolation="nearest")
ax.legend(handles=[Patch(color=c, label=f"{AGRIVOLTAIC_CLASSES[i + 1]}  ({list(agv_ha.values())[i]:,.0f} ha)")
                   for i, c in enumerate(agv_cols)], loc="upper center", bbox_to_anchor=(0.5, -0.1),
          fontsize=8, frameon=False)
furniture(ax)
fig.tight_layout(); save(fig, "wiltshire_applications.png")

# Figure 3: supply curve
fig, ax = plt.subplots(figsize=(9, 4.8))
ax.grid(axis="y", color=GRID, lw=0.6); ax.set_axisbelow(True)
x = np.r_[0, S.cum_mw.to_numpy()]
y = np.r_[S.lcoe_usd_kwh.iloc[0], S.lcoe_usd_kwh.to_numpy()]
ax.step(x, y, where="pre", color=BLUE, lw=2, label="all candidate units")
sh = S[S.shortlist].sort_values("cum_mw")
ax.scatter((sh.cum_mw_start + sh.cum_mw) / 2, sh.lcoe_usd_kwh, s=46, color=ORANGE, edgecolor="white", lw=1.2,
           zorder=4, label="shortlisted unit (number = shortlist position)")
for k_, (_, s_) in enumerate(sh.iterrows()):
    ax.annotate(str(int(s_.shortlist_pos)), ((s_.cum_mw_start + s_.cum_mw) / 2, s_.lcoe_usd_kwh),
                xytext=(0, 10 if k_ % 2 == 0 else -14), textcoords="offset points", ha="center", fontsize=7.5,
                color=INK)
ax.set_xlim(0, S.cum_mw.max() * 1.01)
ax.set_ylim(S.lcoe_usd_kwh.min() * 0.97, np.percentile(S.lcoe_usd_kwh, 99) * 1.02)
ax.set_xlabel("cumulative capacity (MWp), cheapest units first")
ax.set_ylabel("LCOE incl. grid connection ($/kWh)")
ax.set_title("Supply curve of candidate units (illustrative costs; y axis does not start at zero)", loc="left")
ax.legend(loc="upper left", frameon=False)
save(fig, "wiltshire_supply_curve.png")

# Figure 4: parish totals
fig, axs = plt.subplots(1, 2, figsize=(15, 6.4), gridspec_kw={"width_ratios": [1.05, 1]})
ax = axs[0]
basemap(ax, "Technical potential by parish (MWp per km2 of parish)")
pz = to_km(par.merge(Z, on="zone_id"))
pz["mw_per_km2"] = pz.technical_mw / (pz.zone_ha / 100)
pz.plot(ax=ax, column="mw_per_km2", cmap="Blues", alpha=0.85, edgecolor="white", lw=0.8, legend=True,
        legend_kwds={"shrink": 0.7, "label": "MWp per km2"})
furniture(ax)
ax = axs[1]
top = Z.head(15).iloc[::-1]
ax.barh(top.zone, top.technical_mw, color=BLUE, alpha=0.45, height=0.7, label="all candidate units")
ax.barh(top.zone, top.shortlist_mw, color=BLUE, height=0.7, label="of which shortlisted")
for yy, (mw, gwh) in enumerate(zip(top.technical_mw, top.technical_gwh_yr)):
    ax.text(mw, yy, f"  {mw:,.0f} MW, {gwh:,.0f} GWh/yr", va="center", fontsize=8, color=INK)
ax.set_xlabel("technical potential (MWp)"); ax.grid(axis="x", color=GRID, lw=0.6); ax.set_axisbelow(True)
ax.set_xlim(0, top.technical_mw.max() * 1.4)
ax.set_title("Top 15 parishes by technical potential", loc="left")
ax.legend(loc="lower right", frameon=False)
fig.tight_layout(); save(fig, "wiltshire_parish_totals.png")

# Figure 5: AHP sensitivity
fig, axs = plt.subplots(1, 2, figsize=(15, 6.6), gridspec_kw={"width_ratios": [1.05, 1]})
ax = axs[0]
basemap(ax, f"How often each unit is shortlisted across {len(W)} perturbed AHP judgement sets")
im = ax.imshow(np.ma.masked_where(~(freq > 0), freq), cmap="magma_r", vmin=0, vmax=1, extent=E,
               interpolation="nearest")
fig.colorbar(im, ax=ax, shrink=0.7, label="share of samples in which the unit is shortlisted")
sl.boundary.plot(ax=ax, color=AQUA, lw=1.5)
numbered(ax, sl, "shortlist_pos", AQUA)
furniture(ax)
ax.legend(handles=[Line2D([], [], color=AQUA, lw=1.5, label="base-case shortlist")], loc="upper left",
          fontsize=8, framealpha=0.85)
ax = axs[1]
cand = U[U.shortlist | (U.share_in_top >= 0.05)].sort_values("share_in_top", ascending=False).head(20).iloc[::-1]
yy = np.arange(len(cand))
ax.barh(yy, cand.share_in_top, color=np.where(cand.shortlist, ORANGE, BLUE), height=0.65)
for k_, (sh, pos) in enumerate(zip(cand.share_in_top, cand.shortlist_pos)):
    ax.text(sh, k_, f" {sh:.0%}", va="center", fontsize=8, color=INK)
ax.set_yticks(yy, [f"#{p_} in base case, unit {u}" if p_ else f"not shortlisted, unit {u}"
                   for u, p_ in zip(cand.unit_id, cand.shortlist_pos)], fontsize=8)
ax.set_xlim(0, 1.12); ax.set_xlabel("share of perturbed judgement sets in which the unit is shortlisted")
ax.grid(axis="x", color=GRID, lw=0.6); ax.set_axisbelow(True)
ax.set_title("Units most often shortlisted", loc="left")
ax.legend(handles=[Patch(color=ORANGE, label="on the base-case shortlist"),
                   Patch(color=BLUE, label="not on it")], loc="lower right", frameon=False)
fig.tight_layout(); save(fig, "wiltshire_ahp_sensitivity.png")

# Figure 6: where real farms sit on the suitability scale
fig, ax = plt.subplots(figsize=(9, 3.6))
pct = ground.percentile.dropna().sort_values()
ax.hist(pct, bins=np.arange(0, 101, 10), color=BLUE, rwidth=0.9,
        label=f"{len(pct)} built or consented ground-mount sites (REPD)")
bins = np.arange(0, 101, 10)
expected = np.histogram(bg_pct, bins)[0] / len(bg_pct) * len(pct)
ax.step(bins, np.r_[expected[0], expected], where="pre", color=ORANGE, lw=1.8, ls="--",
        label="expected if sites were random developable points (same 100 m rule)")
ax.set_xlabel("suitability percentile among all developable cells (100 = best)")
ax.set_ylabel("number of sites"); ax.set_xlim(0, 100)
ax.set_title("Where real solar farms sit on the AHP score (best cell within 100 m of each REPD point)",
             loc="left")
ax.legend(frameon=False, loc="upper left"); ax.grid(axis="y", color=GRID, lw=0.6); ax.set_axisbelow(True)
save(fig, "wiltshire_existing_farms.png")

print("wrote", sorted(p.name for p in OUT.iterdir()))
