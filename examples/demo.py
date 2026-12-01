"""Demo: terrain → annual irradiation → PV yield/LCOE → AHP suitability → ML siting model.

    python examples/demo.py [--quick]
"""
import argparse
import pathlib

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from solarsiting import (ahp_weights, annual_poa_irradiation, fit_siting_model, hillshade, lcoe,
                         make_landscape, pv_yield, slope_aspect, weighted_overlay)

ap = argparse.ArgumentParser(); ap.add_argument("--quick", action="store_true")
args = ap.parse_args()
out = pathlib.Path("outputs"); out.mkdir(exist_ok=True)
LAT = 41.3  # Connecticut shoreline

L = make_landscape(80 if args.quick else 200, seed=4)
slope, aspect = slope_aspect(L["dem"], L["cellsize"])
poa = annual_poa_irradiation(slope, aspect, LAT, day_step=30 if args.quick else 7)
energy, cf = pv_yield(poa)
cost = lcoe(1100, energy)
print(f"POA irradiation: {np.nanmin(poa):.0f}–{np.nanmax(poa):.0f} kWh/m²/yr; "
      f"capacity factor {cf.min():.1%}–{cf.max():.1%}; LCOE ${cost.min():.3f}–{cost.max():.3f}/kWh")

# AHP: irradiation vs slope vs grid distance (row i is 'how much more important than' col j)
P = [[1, 3, 2], [1 / 3, 1, 1 / 2], [1 / 2, 2, 1]]
w, cr = ahp_weights(P)
print(f"AHP weights irradiation/slope/grid = {np.round(w, 2)}, consistency ratio = {cr:.3f}")
suit = weighted_overlay([poa, slope, L["dist_grid_km"]], w, [+1, -1, -1],
                        constraints=[L["protected"], slope > 12])

# 'Existing farms' drawn from a hidden preference model, then re-learned by ML
rng = np.random.default_rng(1)
logit = 0.04 * (poa - np.nanmean(poa)) - 0.35 * slope - 0.8 * L["dist_grid_km"] - 3 * L["protected"]
present = rng.random(poa.shape) < 1 / (1 + np.exp(-(logit - 2)))
X = np.column_stack([poa.ravel(), slope.ravel(), L["dist_grid_km"].ravel(), L["protected"].ravel()])
model, auc, imp = fit_siting_model(X, present.ravel(), ["irradiation", "slope", "dist_grid", "protected"])
prob = model.predict_proba(X)[:, 1].reshape(poa.shape)
print(f"ML siting model AUC = {auc:.3f}; permutation importance: "
      + ", ".join(f"{k}={v:.3f}" for k, v in imp.items()))

fig, ax = plt.subplots(1, 4, figsize=(17, 4.5))
for a, (im, t, cm) in zip(ax, [(hillshade(L["dem"]), "Terrain (hillshade)", "gray"),
                               (poa, "Annual POA irradiation (kWh/m²)", "inferno"),
                               (suit, "AHP suitability (excl. protected / steep)", "viridis"),
                               (prob, "ML siting probability", "magma")]):
    h = a.imshow(im, cmap=cm); a.set_title(t, fontsize=10); a.axis("off")
    if cm != "gray": fig.colorbar(h, ax=a, shrink=.75)
fig.tight_layout(); fig.savefig(out / "solar_siting.png", dpi=120)
print("saved", out / "solar_siting.png")
