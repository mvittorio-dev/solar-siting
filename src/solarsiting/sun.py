"""Solar geometry and clear-sky plane-of-array irradiation for every DEM cell.

Deliberately dependency-free so it runs anywhere; for bankable studies, swap in
measured/typical-year data (NSRDB, PVGIS) via ``ghi``/``dhi`` arrays or use
``pvlib`` (optional extra).
"""
import numpy as np


def solar_position(lat_deg, day_of_year, solar_hour):
    """Return (zenith_deg, azimuth_deg clockwise from north). Cooper declination, solar time."""
    lat = np.radians(lat_deg)
    decl = np.radians(23.45) * np.sin(2 * np.pi * (284 + np.asarray(day_of_year)) / 365)
    omega = np.radians(15 * (np.asarray(solar_hour) - 12))
    cosz = np.sin(lat) * np.sin(decl) + np.cos(lat) * np.cos(decl) * np.cos(omega)
    zen = np.degrees(np.arccos(np.clip(cosz, -1, 1)))
    az = np.degrees(np.arctan2(np.sin(omega),
                               np.cos(omega) * np.sin(lat) - np.tan(decl) * np.cos(lat))) + 180
    return zen, az % 360


def clearsky_ghi(zenith_deg):
    """Haurwitz (1945) clear-sky global horizontal irradiance, W/m²."""
    cz = np.cos(np.radians(zenith_deg))
    return np.where(cz > 0.01, 1098 * cz * np.exp(-0.057 / np.maximum(cz, 0.01)), 0.0)


def annual_poa_irradiation(slope_deg, aspect_deg, lat_deg, clearness=0.65, diffuse_frac=0.25,
                           albedo=0.2, day_step=7, hour_step=0.5):
    """Annual plane-of-array irradiation (kWh/m²/yr) for surfaces with given slope/aspect.

    Ground-mounted panels on a slope: by default the panel tilt equals the terrain
    slope, which is the right quantity for *terrain screening*. Isotropic-sky
    transposition (Liu & Jordan). ``clearness`` scales clear-sky to all-sky
    (≈0.55–0.75 for mid-latitudes; calibrate with NSRDB/PVGIS).
    """
    beta = np.radians(np.asarray(slope_deg, float))
    gamma = np.radians(np.nan_to_num(np.asarray(aspect_deg, float), nan=180.0))
    total = np.zeros(np.broadcast(beta, gamma).shape)
    for doy in np.arange(1, 366, day_step):
        for hr in np.arange(4, 20, hour_step):
            zen, az = solar_position(lat_deg, doy, hr)
            if zen >= 89:
                continue
            ghi = clearness * clearsky_ghi(zen)
            dhi = diffuse_frac * ghi
            dni = (ghi - dhi) / np.cos(np.radians(zen))
            z, a = np.radians(zen), np.radians(az)
            cos_inc = np.cos(z) * np.cos(beta) + np.sin(z) * np.sin(beta) * np.cos(a - gamma)
            poa = dni * np.clip(cos_inc, 0, None) + dhi * (1 + np.cos(beta)) / 2 \
                + ghi * albedo * (1 - np.cos(beta)) / 2
            total += poa * hour_step * day_step
    return total / 1000.0
