import numpy as np
from solarsiting import (ahp_weights, annual_poa_irradiation, lcoe, pv_yield, slope_aspect,
                         solar_position, weighted_overlay)


def test_aspect_convention():
    rows = np.arange(50)[:, None] * np.ones((1, 50))
    s, a = slope_aspect(1000 - rows * 5, 30)   # elevation falls toward the south
    assert np.allclose(a[5:-5, 5:-5], 180)
    s, a = slope_aspect(np.ones((1, 1)) * np.arange(50)[None] * 5 * np.ones((50, 1)), 30)  # rises to east
    assert np.allclose(a[5:-5, 5:-5], 270)


def test_solar_noon_is_south_and_zenith():
    z, az = solar_position(41.3, 172, 12)  # summer solstice
    assert abs(az - 180) < 1e-6 and abs(z - (41.3 - 23.45)) < 0.5


def test_south_slope_beats_north_slope():
    poa = annual_poa_irradiation(np.array([25.0, 25.0, 0.0]), np.array([180.0, 0.0, np.nan]), 41.3,
                                 day_step=15, hour_step=1)
    assert poa[0] > poa[2] > poa[1]
    assert 1000 < poa[2] < 1700          # plausible all-sky mid-latitude horizontal total


def test_energy_and_lcoe():
    e, cf = pv_yield(np.array([1500.0]))
    assert abs(e[0] - 1200) < 1e-9 and 0.13 < cf[0] < 0.14
    assert lcoe(1100, e)[0] < lcoe(1100, e / 2)[0]


def test_ahp_consistency():
    w, cr = ahp_weights([[1, 2, 4], [0.5, 1, 2], [0.25, 0.5, 1]])
    assert np.allclose(w, [4 / 7, 2 / 7, 1 / 7], atol=1e-6) and cr < 1e-6


def test_overlay_constraints():
    s = weighted_overlay([np.arange(4.0)], [1.0], [+1], constraints=[np.array([0, 0, 0, 1], bool)])
    assert np.isnan(s[3]) and s[2] > s[0]


def test_rooftop_gable_roofs():
    from solarsiting import rooftop_potential
    dsm = np.zeros((40, 60)); ids = np.zeros((40, 60), int)
    r = np.arange(10, 30)
    ridge = 6 - 0.6 * np.abs(r - 19.5)            # E-W ridge: north and south planes, ~31° pitch
    dsm[10:30, 5:25] = ridge[:, None]; ids[10:30, 5:25] = 1
    dsm[10:30, 35:55] = 3.0; ids[10:30, 35:55] = 2  # flat roof
    t, ok = rooftop_potential(dsm, ids, cellsize=1.0, day_step=30, hour_step=1)
    assert 0.35 < t.loc[1, "usable_m2"] / t.loc[1, "roof_m2"] < 0.65   # south plane only
    assert t.loc[2, "usable_m2"] / t.loc[2, "roof_m2"] > 0.8
    assert t.loc[1, "mean_poa_kwh_m2"] > t.loc[2, "mean_poa_kwh_m2"]   # tilted south beats flat
