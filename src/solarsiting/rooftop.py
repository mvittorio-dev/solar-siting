"""Rooftop solar potential from a surface model (LiDAR DSM) and building footprints.

Per building: usable roof area (excludes steep and north-facing planes and small
fragments), annual irradiation on each usable cell, installable capacity and yield.
Same physics as the ground-mount screening, applied at roof scale.
"""
import numpy as np
import pandas as pd
from scipy import ndimage

from .sun import annual_poa_irradiation
from .terrain import slope_aspect


def rooftop_potential(dsm, building_ids, cellsize=1.0, lat_deg=41.3, max_slope=60, north_slope_limit=10,
                      min_cluster_m2=8.0, min_poa=800.0, gcr=0.7, module_w_m2=200.0, performance_ratio=0.8,
                      edge_px=0, return_poa=False, **sun_kwargs):
    """dsm: elevation grid (m); building_ids: int grid (0 = not a roof).

    ``edge_px`` drops that many cells along every footprint edge, where slopes computed from
    a real DSM mix roof and ground (walls, eaves, footprint misregistration).
    Returns DataFrame per building: roof_m2, usable_m2, mean_poa, kwp, kwh_yr, and the usable
    mask (plus the per-cell POA grid if ``return_poa``)."""
    slope, aspect = slope_aspect(dsm, cellsize)
    roof = building_ids > 0
    if edge_px:
        size = 2 * edge_px + 1
        interior = (ndimage.minimum_filter(building_ids, size) == building_ids) & \
                   (ndimage.maximum_filter(building_ids, size) == building_ids)
    else:
        interior = roof
    north = (aspect >= 315) | (aspect <= 45)
    ok = roof & interior & (slope <= max_slope) & ~(north & (slope > north_slope_limit))
    poa = annual_poa_irradiation(slope, aspect, lat_deg, **sun_kwargs)
    ok &= poa >= min_poa
    lab, n = ndimage.label(ok)                       # drop tiny fragments (chimneys, dormers)
    sizes = ndimage.sum(np.ones_like(lab), lab, np.arange(1, n + 1)) * cellsize ** 2
    ok &= np.isin(lab, np.flatnonzero(sizes >= min_cluster_m2) + 1)
    rows = []
    for b in np.unique(building_ids[roof]):
        m = building_ids == b; u = m & ok
        usable = u.sum() * cellsize ** 2
        kwp = usable * gcr * module_w_m2 / 1000
        mean_poa = float(poa[u].mean()) if u.any() else 0.0
        rows.append({"building": int(b), "roof_m2": m.sum() * cellsize ** 2, "usable_m2": usable,
                     "mean_poa_kwh_m2": mean_poa, "kwp": kwp, "kwh_yr": kwp * mean_poa * performance_ratio})
    table = pd.DataFrame(rows).set_index("building")
    return (table, ok, poa) if return_poa else (table, ok)
