"""PV energy yield and levelised cost of electricity."""
import numpy as np


def pv_yield(poa_kwh_m2, capacity_kw=1.0, performance_ratio=0.8):
    """Annual AC energy (kWh) = POA (kWh/m²) / 1 kW/m² STC × kWp × PR.
    Returns (energy_kwh, capacity_factor)."""
    e = np.asarray(poa_kwh_m2) * capacity_kw * performance_ratio
    return e, e / (capacity_kw * 8760)


def lcoe(capex_per_kw, energy_kwh_per_kw, opex_per_kw_yr=20.0, rate=0.06, years=25, degradation=0.005):
    """Levelised cost of electricity ($/kWh) for 1 kW of capacity."""
    t = np.arange(1, years + 1)
    disc = (1 + rate) ** -t
    energy = np.asarray(energy_kwh_per_kw)[..., None] * (1 - degradation) ** (t - 1)
    return (capex_per_kw + (opex_per_kw_yr * disc).sum()) / (energy * disc).sum(-1)


def winter_noon_elevation(lat_deg):
    """Sun elevation (deg) at solar noon on the winter solstice: a common row-spacing design point."""
    return 90.0 - abs(lat_deg) - 23.45


def row_gcr(slope_deg, aspect_deg, tilt_deg=30.0, sun_elev_deg=15.0, max_gcr=0.7):
    """Plan-view ground coverage ratio of south-facing fixed-tilt rows on sloping ground.

    Rows are spaced so that the top edge of one row does not shade the foot of the next
    row when the sun is due south at ``sun_elev_deg``. Only the north-south component of
    the terrain slope matters: ground falling to the south lets rows sit closer, ground
    falling to the north pushes them apart. Returns module area / plan area (0 where
    rows cannot avoid shading at the design sun angle, capped at ``max_gcr`` for access).
    For an equator-facing layout in the southern hemisphere, pass aspect + 180.
    """
    slope = np.radians(np.asarray(slope_deg, float))
    aspect = np.radians(np.nan_to_num(np.asarray(aspect_deg, float), nan=180.0))
    alpha = np.arctan(np.tan(slope) * -np.cos(aspect))     # ground rise toward north (+ on S-facing)
    beta, h = np.radians(tilt_deg), np.radians(sun_elev_deg)
    denom = np.tan(alpha) + np.tan(h)
    with np.errstate(divide="ignore", invalid="ignore"):
        pitch = (np.sin(beta) + np.cos(beta) * np.tan(h)) / denom   # horizontal pitch per unit module length
        gcr = np.where(denom > 1e-6, 1.0 / pitch, 0.0)
    return np.clip(gcr, 0.0, max_gcr)


def capacity_density_mw_ha(gcr, module_w_m2=210.0, packing=0.7):
    """MWp per hectare of plan area: GCR x module power density x share of land usable for rows
    (``packing`` leaves room for access tracks, inverters, fences and margins)."""
    return np.asarray(gcr) * module_w_m2 * 1e4 * packing / 1e6


def site_lcoe(capacity_kw, energy_kwh_per_kw, dist_km, capex_per_kw=800.0, line_cost_per_km=200_000.0,
              connection_fixed=500_000.0, land_ha=0.0, land_cost_per_ha_yr=0.0, opex_per_kw_yr=15.0,
              rate=0.06, years=30, degradation=0.004):
    """LCOE ($/kWh) of whole sites, including the grid connection and land lease.

    The connection (a line of ``dist_km`` plus a fixed substation/bay cost) is spread over the
    site's capacity, so small sites far from the network pay much more per kWh. All arguments
    broadcast, so this works on a table of candidate sites.
    """
    cap = np.maximum(np.asarray(capacity_kw, float), 1e-9)
    capex = capex_per_kw + (line_cost_per_km * np.asarray(dist_km) + connection_fixed) / cap
    opex = opex_per_kw_yr + land_cost_per_ha_yr * np.asarray(land_ha) / cap
    t = np.arange(1, years + 1)
    disc = (1 + rate) ** -t
    pv_opex = np.asarray(opex)[..., None] * disc
    energy = np.asarray(energy_kwh_per_kw, float)[..., None] * (1 - degradation) ** (t - 1) * disc
    return (capex + pv_opex.sum(-1)) / energy.sum(-1)
