"""solarsiting — terrain-aware solar resource and siting suitability."""
from .terrain import slope_aspect, hillshade
from .sun import solar_position, clearsky_ghi, annual_poa_irradiation
from .energy import (capacity_density_mw_ha, lcoe, pv_yield, row_gcr, site_lcoe,
                     winter_noon_elevation)
from .suitability import ahp_weights, weighted_overlay, fit_siting_model
from .synthetic import make_landscape
from .rooftop import rooftop_potential
from .screening import (agrivoltaic_classes, candidate_units, community_solar_mask, developable,
                        supply_curve, unit_table, zone_totals)
from .sensitivity import perturb_judgements, shortlist_stability

__all__ = ["slope_aspect", "hillshade", "solar_position", "clearsky_ghi",
           "annual_poa_irradiation", "pv_yield", "lcoe", "ahp_weights",
           "weighted_overlay", "fit_siting_model", "make_landscape", "rooftop_potential",
           "row_gcr", "capacity_density_mw_ha", "site_lcoe", "winter_noon_elevation",
           "developable", "candidate_units", "unit_table", "community_solar_mask",
           "agrivoltaic_classes", "supply_curve", "zone_totals", "perturb_judgements",
           "shortlist_stability"]
__version__ = "0.2.0"
