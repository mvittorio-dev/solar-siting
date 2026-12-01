"""Terrain derivatives from a DEM (Horn, 1981). Rows run north→south, columns west→east."""
import numpy as np


def slope_aspect(dem, cellsize=30.0):
    """Return (slope_deg, aspect_deg). Aspect = downslope azimuth, clockwise from north
    (0 = N-facing, 180 = S-facing). Flat cells get aspect NaN."""
    z = np.pad(np.asarray(dem, float), 1, mode="edge")
    a, b, c = z[:-2, :-2], z[:-2, 1:-1], z[:-2, 2:]
    d, f = z[1:-1, :-2], z[1:-1, 2:]
    g, h, i = z[2:, :-2], z[2:, 1:-1], z[2:, 2:]
    dzdx = ((c + 2 * f + i) - (a + 2 * d + g)) / (8 * cellsize)      # +east
    dzdn = ((a + 2 * b + c) - (g + 2 * h + i)) / (8 * cellsize)      # +north
    slope = np.degrees(np.arctan(np.hypot(dzdx, dzdn)))
    aspect = np.degrees(np.arctan2(-dzdx, -dzdn)) % 360
    aspect[slope < 1e-6] = np.nan
    return slope, aspect


def hillshade(dem, cellsize=30.0, sun_az=315, sun_alt=45):
    s, a = slope_aspect(dem, cellsize)
    s, a = np.radians(s), np.radians(np.nan_to_num(a))
    z = np.radians(90 - sun_alt)
    hs = np.cos(z) * np.cos(s) + np.sin(z) * np.sin(s) * np.cos(np.radians(sun_az) - a)
    return np.clip(hs, 0, 1)
