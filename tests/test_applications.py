import pathlib

import numpy as np
import pandas as pd
import pytest

from solarsiting import (agrivoltaic_classes, ahp_weights, candidate_units, capacity_density_mw_ha,
                         community_solar_mask, developable, lcoe, perturb_judgements, rooftop_potential,
                         row_gcr, shortlist_stability, site_lcoe, supply_curve, unit_table,
                         winter_noon_elevation, zone_totals)
from solarsiting.screening import select_shortlist

DATA = pathlib.Path(__file__).resolve().parents[1] / "data" / "wiltshire"


def test_row_gcr_flat_matches_geometry():
    h, b = 15.0, 30.0
    expected = 1 / (np.sin(np.radians(b)) / np.tan(np.radians(h)) + np.cos(np.radians(b)))
    assert np.isclose(row_gcr(0.0, np.nan, b, h), expected)
    south, flat, north = row_gcr([5.0, 0.0, 5.0], [180.0, np.nan, 0.0], b, h)
    assert south > flat > north > 0
    assert row_gcr(20.0, 0.0, b, h) == 0.0            # steep north slope: rows cannot avoid shading
    assert np.isclose(winter_noon_elevation(51.5), 15.05)
    assert 0.4 < capacity_density_mw_ha(expected) < 0.7


def test_site_lcoe_connection_and_size():
    base = site_lcoe(10_000, 1000, 0, line_cost_per_km=0, connection_fixed=0, opex_per_kw_yr=20,
                     rate=0.06, years=25, degradation=0.005, capex_per_kw=1100)
    assert np.isclose(base, lcoe(1100, 1000, 20, 0.06, 25, 0.005))
    near, far = site_lcoe(10_000, 1000, [0.5, 5.0])
    small, large = site_lcoe([1_000, 20_000], 1000, 1.0)
    assert far > near and small > large


def test_candidate_units_split_by_block_and_size():
    mask = np.zeros((20, 20), bool); mask[2:18, 2:18] = True; mask[0, 19] = True
    lab = candidate_units(mask, block_px=10, min_px=5)
    assert lab.max() == 4                              # one patch cut into 4 blocks; the 1-cell speck dropped
    assert lab[0, 19] == 0 and (lab[mask] > 0).sum() == 16 * 16
    t = unit_table(lab, {"v": np.ones((20, 20)), "mw": np.full((20, 20), 0.5)}, 100.0, sums=("mw",))
    assert np.allclose(t.hectares, 64 * 100 / 1e4) and np.allclose(t.mw, 32)


def test_select_shortlist_spacing():
    scores = [0.9, 0.89, 0.5, 0.4]
    xy = [[0, 0], [0.1, 0], [5, 0], [10, 0]]
    assert list(select_shortlist(scores, k=2)) == [0, 1]
    assert list(select_shortlist(scores, xy, k=2, min_sep=1.0)) == [0, 2]


def test_perturbed_judgements_are_consistent():
    P = [[1, 2, 4], [1 / 2, 1, 2], [1 / 4, 1 / 2, 1]]
    W = perturb_judgements(P, n=100, steps=1, seed=0)
    assert len(W) == 100 and np.allclose(W.sum(1), 1)
    for w in W[:10]:
        assert w.argmax() == 0 or w[0] > 0.3
    W0 = perturb_judgements(P, n=5, steps=0)
    assert np.allclose(W0, ahp_weights(P)[0])


def test_shortlist_stability_dominant_unit_always_in():
    units = np.zeros((10, 30), int)
    for k in range(3):
        units[:, k * 10:(k + 1) * 10] = k + 1
    good = np.tile(np.r_[np.full(10, 1.0), np.full(10, 0.5), np.full(10, 0.0)], (10, 1))
    noise = np.tile(np.r_[np.full(10, 0.0), np.full(10, 0.6), np.full(10, 1.0)], (10, 1))
    W = np.array([[0.9, 0.1], [0.7, 0.3], [0.6, 0.4]])
    table, freq = shortlist_stability([good, noise], [+1, +1], W, units, top_k=1, base_weights=[0.9, 0.1])
    assert table.loc[0, "share_in_top"] == 1.0 and table.loc[0, "base_shortlist_pos"] == 1
    assert freq[0, 0] == 1.0 and freq[0, 25] == 0.0


def test_screens_and_totals():
    dev = developable(np.array([2.0, 2.0, 15.0, 2.0]), [np.array([0, 1, 0, 0], bool)], max_slope=10)
    assert dev.tolist() == [True, False, False, True]
    comm = community_solar_mask(dev, np.array([0.5, 0.5, 0.5, 3.0]), np.array([0.1, 0.1, 0.1, 0.1]))
    assert comm.tolist() == [True, False, False, False]
    agv = agrivoltaic_classes(np.array([1, 3, 4, 6]), np.ones(4, bool))
    assert agv.tolist() == [1, 2, 3, 4]
    z = zone_totals(np.array([[1, 1], [2, 0]]), {"mw": np.array([[1.0, 2.0], [5.0, 9.0]])}, {1: "a", 2: "b"})
    assert z.set_index("zone").mw.to_dict() == {"a": 3.0, "b": 5.0}
    s = supply_curve(pd.DataFrame({"mw": [5, 10, 1], "lcoe": [0.09, 0.07, np.nan]}))
    assert s.lcoe.is_monotonic_increasing and s.cum_mw.tolist() == [10, 15]


def test_rooftop_edge_buffer_shrinks_usable_area():
    dsm = np.full((30, 30), 3.95); ids = np.zeros((30, 30), int)    # low parapet: edges look usable
    dsm[5:25, 5:25] = 4.0; ids[5:25, 5:25] = 1
    t0, _ = rooftop_potential(dsm, ids, day_step=60, hour_step=2)
    t1, _ = rooftop_potential(dsm, ids, day_step=60, hour_step=2, edge_px=1)
    assert t0.loc[1, "usable_m2"] == 20 * 20 and t1.loc[1, "usable_m2"] == 18 * 18


def test_distance_to_sees_features_beyond_the_grid():
    pytest.importorskip("rasterio"); gpd = pytest.importorskip("geopandas")
    from shapely.geometry import LineString
    from solarsiting.geoout import distance_to, grid_transform
    T = grid_transform(0, 1000, 100)                                 # 10 x 10 cells of 100 m
    line = gpd.GeoDataFrame(geometry=[LineString([(1500, 0), (1500, 1000)])], crs="EPSG:27700")
    assert np.isinf(distance_to(line, T, (10, 10))).all()
    d = distance_to(line, T, (10, 10), pad_m=1000)
    assert np.isclose(d[0, -1], 0.6) and np.isclose(d[0, 0], 1.5)


def test_bundled_wiltshire_data():
    gpd = pytest.importorskip("geopandas"); pytest.importorskip("rasterio")
    from solarsiting.geoout import read_raster
    dtm, T, crs = read_raster(DATA / "dtm_25m.tif")
    assert crs.to_epsg() == 27700 and dtm.shape == (640, 640) and T.a == 25
    assert 0 < np.nanmin(dtm) and np.nanmax(dtm) < 300
    layers = set(gpd.list_layers(DATA / "constraints.gpkg").name)
    assert {"sssi", "aonb", "ancient_woodland", "alc_provisional", "woodland_nfi", "built_up_areas",
            "parishes"} <= layers
    assert len(gpd.read_file(DATA / "power_lines_osm.gpkg")) > 100
    assert (gpd.read_file(DATA / "solar_farms_repd.gpkg").crs.to_epsg()) == 27700
