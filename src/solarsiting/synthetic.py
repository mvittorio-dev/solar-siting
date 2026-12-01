"""Synthetic landscape for demos: DEM, grid lines, protected areas, existing solar farms."""
import numpy as np
from scipy import ndimage


def make_landscape(n=200, cellsize=30.0, seed=0):
    rng = np.random.default_rng(seed)
    dem = ndimage.gaussian_filter(rng.normal(size=(n, n)), n / 12)
    dem = 150 + 400 * (dem - dem.min()) / (np.ptp(dem) + 1e-12)
    grid = np.zeros((n, n), bool); grid[n // 3, :] = True; grid[:, int(n * .7)] = True
    dist_grid_km = ndimage.distance_transform_edt(~grid) * cellsize / 1000
    eco = ndimage.gaussian_filter(rng.normal(size=(n, n)), n / 15)
    protected = eco > eco.std()          # ~16 % of the area
    return {"dem": dem, "cellsize": cellsize, "dist_grid_km": dist_grid_km,
            "protected": protected}
