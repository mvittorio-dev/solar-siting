"""Screening rules for three planning questions, plus candidate-site units and site tables.

* utility-scale ground mount: developable land cut into candidate units, ranked by suitability
  or by LCOE including the grid connection;
* community solar: small units close to a settlement and to the distribution network;
* agrivoltaics: where farmland quality argues for dual use rather than panels alone.

The rules are deliberately explicit and simple so that a planner can read and change them.
They screen; they do not replace a site visit, a landscape assessment or a grid study.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import ndimage

# Provisional Agricultural Land Classification (England) grades -> numeric grade.
# Grades 1, 2 and 3a are "best and most versatile" (BMV) land in English planning policy;
# the provisional maps do not split grade 3 into 3a and 3b.
ALC_CODES = {"Grade 1": 1, "Grade 2": 2, "Grade 3": 3, "Grade 4": 4, "Grade 5": 5,
             "Non Agricultural": 6, "Urban": 7}

AGRIVOLTAIC_CLASSES = {
    1: "Grade 1-2 (BMV): dual use only, if at all",
    2: "Grade 3 (3a/3b unknown): survey, dual use preferred",
    3: "Grade 4-5: conventional ground mount",
    4: "Non-agricultural: conventional ground mount",
}


def developable(slope_deg, exclusions, max_slope=10.0, min_density=None, density=None):
    """True where no exclusion applies, the slope is at most ``max_slope`` and (optionally)
    the terrain allows at least ``min_density`` MW/ha."""
    ok = np.asarray(slope_deg) <= max_slope
    for e in exclusions:
        ok &= ~np.asarray(e, bool)
    if min_density is not None and density is not None:
        ok &= np.asarray(density) >= min_density
    return ok


def candidate_units(mask, block_px: int, min_px: int = 1):
    """Cut a developable mask into candidate site units.

    The mask is split by a regular grid of ``block_px`` cells (a stand-in for field or
    parcel boundaries when none are available); each connected piece with at least
    ``min_px`` cells becomes one unit. Returns an int label grid (0 = no unit).
    """
    mask = np.asarray(mask, bool)
    labels = np.zeros(mask.shape, np.int32)
    struct = np.ones((3, 3), bool)
    nxt = 1
    for r0 in range(0, mask.shape[0], block_px):
        for c0 in range(0, mask.shape[1], block_px):
            win = (slice(r0, r0 + block_px), slice(c0, c0 + block_px))
            sub, k = ndimage.label(mask[win], structure=struct)
            if k == 0:
                continue
            sizes = np.bincount(sub.ravel(), minlength=k + 1)
            keep = np.flatnonzero(sizes >= min_px)
            keep = keep[keep > 0]
            remap = np.zeros(k + 1, np.int32)
            remap[keep] = np.arange(nxt, nxt + len(keep))
            labels[win] = remap[sub]
            nxt += len(keep)
    return labels


def unit_table(labels, layers: dict, cell_area_m2: float, sums: tuple = ()):
    """One row per unit: area (ha) and the mean of each layer (or the sum for names in ``sums``)."""
    ids = np.arange(1, int(labels.max()) + 1)
    df = pd.DataFrame({"unit_id": ids})
    df["hectares"] = ndimage.sum(np.ones_like(labels), labels, ids) * cell_area_m2 / 1e4
    for name, arr in layers.items():
        arr = np.nan_to_num(np.asarray(arr, float))
        f = ndimage.sum if name in sums else ndimage.mean
        df[name] = f(arr, labels, ids)
    return df


def community_solar_mask(developable_mask, dist_settlement_km, dist_distribution_km,
                         max_settlement_km=2.0, max_line_km=0.5):
    """Land near a settlement (members and bill savings are local) and near an 11-33 kV line
    (cheap distribution connection)."""
    return (np.asarray(developable_mask, bool) & (np.asarray(dist_settlement_km) <= max_settlement_km)
            & (np.asarray(dist_distribution_km) <= max_line_km))


def agrivoltaic_classes(alc_grade, developable_mask):
    """Classify developable land by farmland quality (see ``AGRIVOLTAIC_CLASSES``); 0 = not developable."""
    g = np.asarray(alc_grade)
    out = np.zeros(g.shape, np.int8)
    dev = np.asarray(developable_mask, bool)
    out[dev & np.isin(g, [1, 2])] = 1
    out[dev & (g == 3)] = 2
    out[dev & np.isin(g, [4, 5])] = 3
    out[dev & (g == 6)] = 4
    return out


def select_shortlist(scores, xy=None, k=10, min_sep=0.0):
    """Indices of the ``k`` best units (highest score), skipping any unit closer than ``min_sep``
    (same units as ``xy``) to one already chosen, so the shortlist names distinct places rather
    than neighbouring blocks of the same field. Returns indices in rank order."""
    order = np.argsort(-np.asarray(scores, float), kind="stable")
    if xy is None or min_sep <= 0:
        return order[:k]
    xy = np.asarray(xy, float)
    chosen = []
    for i in order:
        if all(np.hypot(*(xy[i] - xy[j])) >= min_sep for j in chosen):
            chosen.append(i)
            if len(chosen) == k:
                break
    return np.array(chosen, int)


def supply_curve(sites: pd.DataFrame, mw="mw", cost="lcoe"):
    """Sites sorted from cheapest to dearest with cumulative capacity: the supply curve."""
    s = sites.dropna(subset=[cost]).sort_values(cost).reset_index(drop=True)
    s["cum_mw"] = s[mw].cumsum()
    s["cum_mw_start"] = s["cum_mw"] - s[mw]
    return s


def zone_totals(zone_labels, values: dict, names: dict | None = None):
    """Sum each value grid within each zone (int labels, 0 = outside). Returns a DataFrame."""
    z = np.asarray(zone_labels).ravel()
    n = int(z.max()) + 1
    out = pd.DataFrame({"zone_id": np.arange(n)})
    for k, v in values.items():
        out[k] = np.bincount(z, weights=np.nan_to_num(np.asarray(v, float)).ravel(), minlength=n)
    out = out[out.zone_id > 0]
    if names:
        out.insert(1, "zone", out.zone_id.map(names))
    return out.reset_index(drop=True)
