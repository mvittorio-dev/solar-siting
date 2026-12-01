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
