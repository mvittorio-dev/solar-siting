"""solarsiting — terrain-aware solar resource and siting suitability."""
from .terrain import slope_aspect, hillshade
from .sun import solar_position, clearsky_ghi, annual_poa_irradiation
from .energy import pv_yield, lcoe
from .suitability import ahp_weights, weighted_overlay, fit_siting_model
from .synthetic import make_landscape
from .rooftop import rooftop_potential

__all__ = ["slope_aspect", "hillshade", "solar_position", "clearsky_ghi",
           "annual_poa_irradiation", "pv_yield", "lcoe", "ahp_weights",
           "weighted_overlay", "fit_siting_model", "make_landscape", "rooftop_potential"]
__version__ = "0.1.0"
