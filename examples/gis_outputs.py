"""Write the solar-siting results as GIS files and draw a map.

    python examples/gis_outputs.py            # files in docs/sample_outputs, map in docs/figures
    python examples/gis_outputs.py --quick    # small run into a temp folder

Outputs (synthetic terrain on a 30 m grid, placed in UTM zone 18N near the Connecticut shore):
  solar.tif               bands: dem, slope_deg, poa_kwh_m2, capacity_factor, lcoe_usd_kwh,
                          ahp_suitability, ml_probability
  candidate_sites.gpkg    contiguous areas in the top 10% of suitability, with mean yield,
                          LCOE and area in hectares
"""
import argparse
import pathlib
import tempfile

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("--quick", action="store_true", help="small run into a temp folder (CI)")
args = ap.parse_args()
ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = pathlib.Path(tempfile.mkdtemp()) if args.quick else ROOT / "docs" / "sample_outputs"
FIG = OUT if args.quick else ROOT / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)
TAGS = {"synthetic": "true", "source": ROOT.name, "note": "synthetic demo data with a made-up location"}

import pandas as pd
from scipy import ndimage

from solarsiting import (ahp_weights, annual_poa_irradiation, fit_siting_model, hillshade, lcoe,
                         make_landscape, pv_yield, slope_aspect, weighted_overlay)
from solarsiting.geoout import grid_transform, map_panel, polygons_from_labels, write_geotiff, write_vector

CRS, X0, Y0 = "EPSG:32618", 690_000.0, 4_580_000.0
LAT = 41.3
L = make_landscape(80 if args.quick else 200, seed=4)
cell = L["cellsize"]
slope, aspect = slope_aspect(L["dem"], cell)
poa = annual_poa_irradiation(slope, aspect, LAT, day_step=30 if args.quick else 7)
energy, cf = pv_yield(poa)
cost = lcoe(1100, energy)
w, _ = ahp_weights([[1, 3, 2], [1 / 3, 1, 1 / 2], [1 / 2, 2, 1]])
suit = weighted_overlay([poa, slope, L["dist_grid_km"]], w, [+1, -1, -1], constraints=[L["protected"], slope > 12])
rng = np.random.default_rng(1)
logit = 0.04 * (poa - np.nanmean(poa)) - 0.35 * slope - 0.8 * L["dist_grid_km"] - 3 * L["protected"]
present = rng.random(poa.shape) < 1 / (1 + np.exp(-(logit - 2)))
X = np.column_stack([poa.ravel(), slope.ravel(), L["dist_grid_km"].ravel(), L["protected"].ravel()])
model, *_ = fit_siting_model(X, present.ravel(), ["irradiation", "slope", "dist_grid", "protected"])
prob = model.predict_proba(X)[:, 1].reshape(poa.shape)

T = grid_transform(X0, Y0, cell)
write_geotiff(OUT / "solar.tif", np.stack([L["dem"], slope, poa, cf, cost, suit, prob]).astype("float32"), T, CRS,
              band_names=["dem", "slope_deg", "poa_kwh_m2", "capacity_factor", "lcoe_usd_kwh",
                          "ahp_suitability", "ml_probability"], nodata=np.nan, tags=TAGS)
top = np.nan_to_num(suit) >= np.nanquantile(suit, 0.9)
lab, nlab = ndimage.label(top)
sites = polygons_from_labels(lab, T, CRS, min_pixels=10)
stats = pd.DataFrame({"class_id": np.arange(1, nlab + 1),
                      "mean_poa_kwh_m2": ndimage.mean(poa, lab, range(1, nlab + 1)),
                      "mean_lcoe_usd_kwh": ndimage.mean(cost, lab, range(1, nlab + 1)),
                      "mean_suitability": ndimage.mean(np.nan_to_num(suit), lab, range(1, nlab + 1))})
sites = sites.merge(stats, on="class_id").rename(columns={"class_id": "site_id"}).drop(columns="class")
sites["hectares"] = sites.area_m2 / 1e4
write_vector(sites.round(4), OUT / "candidate_sites.gpkg", "candidate_sites")
print(f"{len(sites)} candidate areas, {sites.hectares.sum():.0f} ha")

fig, ax = plt.subplots(1, 3, figsize=(17, 5.2))
ext = tuple(v / 1000 for v in (X0, X0 + poa.shape[1] * cell, Y0 - poa.shape[0] * cell, Y0))
ax[0].imshow(hillshade(L["dem"]), cmap="gray", extent=ext)
ax[0].imshow(poa, cmap="inferno", alpha=0.55, extent=ext); ax[0].set_title("Annual irradiation over hillshade", fontsize=10)
map_panel(ax[1], suit, T, "AHP suitability (protected and steep land excluded)", "viridis", "suitability")
sk = sites.set_geometry(sites.affine_transform([1e-3, 0, 0, 1e-3, 0, 0]))
sk.boundary.plot(ax=ax[1], color="white", lw=0.8)
map_panel(ax[2], cost, T, "LCOE ($/kWh) with candidate sites", "RdYlGn_r", "$/kWh")
sk.boundary.plot(ax=ax[2], color="black", lw=0.8)
for a in ax[:1]:
    a.set_xlabel("easting (km)"); a.set_ylabel("northing (km)")
fig.suptitle("Synthetic terrain, 30 m grid, UTM 18N. Outlined: top-10% suitability areas", fontsize=10)
fig.tight_layout(); fig.savefig(FIG / "solar_sites_map.png", dpi=120)
print("wrote", sorted(p.name for p in OUT.iterdir()))
