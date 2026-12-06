"""Write results as standard GIS files and draw quick maps.

Rasters go to Cloud-Optimized-style GeoTIFF (tiled, compressed, overviews) through
rasterio; vectors go to GeoPackage, GeoParquet, FlatGeobuf or GeoJSON through geopandas.
These open directly in ArcGIS Pro, QGIS and GeoLibre, and in Python with rasterio,
rioxarray, geopandas or xarray. Install with ``pip install ".[gis]"``.
"""
from __future__ import annotations

import pathlib

import numpy as np

VECTOR_DRIVERS = {".gpkg": "GPKG", ".fgb": "FlatGeobuf", ".geojson": "GeoJSON", ".json": "GeoJSON",
                  ".shp": "ESRI Shapefile"}


def grid_transform(x_min: float, y_max: float, res_x: float, res_y: float | None = None):
    """Affine transform for a north-up grid whose top-left corner is (x_min, y_max)."""
    from rasterio.transform import from_origin
    return from_origin(x_min, y_max, res_x, res_y or res_x)


def write_geotiff(path, data, transform, crs, nodata=None, band_names=None, tags=None,
                  overviews=True, **creation) -> pathlib.Path:
    """Write a 2-D array or a (bands, rows, cols) stack as a tiled, compressed GeoTIFF.

    Extra keyword arguments are passed to rasterio as creation options (e.g. ``predictor=3``
    for smaller float files)."""
    import rasterio
    from rasterio.enums import Resampling
    arr = np.asarray(data)
    if arr.ndim == 2:
        arr = arr[None]
    if arr.dtype == bool:
        arr = arr.astype("uint8")
    if arr.dtype == np.float64:
        arr = arr.astype("float32")
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    rows, cols = arr.shape[1:]
    block = 256 if min(rows, cols) >= 256 else 16 * max(1, min(rows, cols) // 16)
    profile = dict(driver="GTiff", height=rows, width=cols, count=arr.shape[0], dtype=arr.dtype,
                   crs=crs, transform=transform, compress="deflate", tiled=block >= 16,
                   blockxsize=max(block, 16), blockysize=max(block, 16))
    if nodata is not None:
        profile["nodata"] = nodata
    profile.update(creation)
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(arr)
        for i, name in enumerate(band_names or [], start=1):
            dst.set_band_description(i, name)
        if tags:
            dst.update_tags(**{k: str(v) for k, v in tags.items()})
        if overviews and min(rows, cols) >= 64:
            dst.build_overviews([2, 4], Resampling.average)
    return path


def write_vector(gdf, path, layer: str | None = None) -> pathlib.Path:
    """Write a GeoDataFrame; format from the suffix (.gpkg, .parquet, .fgb, .geojson, .shp)."""
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix == ".parquet":
        gdf.to_parquet(path)
    else:
        kw = {"driver": VECTOR_DRIVERS[path.suffix]}
        if layer and path.suffix == ".gpkg":
            kw["layer"] = layer
        gdf.to_file(path, **kw)
    return path


def points(df, x="lon", y="lat", crs="EPSG:4326"):
    import geopandas as gpd
    return gpd.GeoDataFrame(df.copy(), geometry=gpd.points_from_xy(df[x], df[y]), crs=crs)


def cells(df, transform, crs, row="row", col="col"):
    """Grid cells (row, col) as square polygons in the raster's CRS."""
    import geopandas as gpd
    from shapely.geometry import box
    a = transform
    geoms = [box(a.c + c * a.a, a.f + (r + 1) * a.e, a.c + (c + 1) * a.a, a.f + r * a.e)
             for r, c in zip(df[row], df[col])]
    return gpd.GeoDataFrame(df.copy(), geometry=geoms, crs=crs)


def extent(transform, shape):
    """matplotlib ``extent`` (left, right, bottom, top) for an array drawn with imshow."""
    rows, cols = shape[-2:]
    a = transform
    return (a.c, a.c + cols * a.a, a.f + rows * a.e, a.f)


def map_panel(ax, data, transform, title="", cmap="viridis", label="", vmin=None, vmax=None,
              km=True):
    """imshow a georeferenced array with map coordinates (km if the CRS is metric)."""
    ext = extent(transform, np.shape(data))
    if km:
        ext = tuple(v / 1000 for v in ext)
    im = ax.imshow(data, extent=ext, cmap=cmap, vmin=vmin, vmax=vmax, interpolation="nearest")
    ax.set_title(title, fontsize=10)
    ax.set_xlabel("easting (km)" if km else "x"); ax.set_ylabel("northing (km)" if km else "y")
    if label:
        import matplotlib.pyplot as plt
        plt.colorbar(im, ax=ax, shrink=0.75, label=label)
    return im


def polygons_from_labels(labels, transform, crs, names: dict | None = None, min_pixels: int = 1,
                         background: int = 0):
    """Vectorise a class raster into polygons (one per connected patch) with area in m²."""
    import geopandas as gpd
    from rasterio import features
    from shapely.geometry import shape
    arr = np.asarray(labels).astype("int32")
    rows = []
    for geom, val in features.shapes(arr, mask=arr != background, transform=transform):
        g = shape(geom)
        if g.area >= min_pixels * abs(transform.a * transform.e):
            rows.append({"class_id": int(val), "class": (names or {}).get(int(val), str(int(val))),
                         "area_m2": g.area, "geometry": g})
    return gpd.GeoDataFrame(rows, geometry="geometry", crs=crs) if rows else \
        gpd.GeoDataFrame({"class_id": [], "class": [], "area_m2": []}, geometry=[], crs=crs)


def read_raster(path, band: int = 1):
    """Read one band as float array (nodata -> NaN). Returns (array, transform, crs)."""
    import rasterio
    with rasterio.open(path) as src:
        arr = src.read(band).astype("float64")
        if src.nodata is not None and not np.isnan(src.nodata):
            arr[arr == src.nodata] = np.nan
        return arr, src.transform, src.crs


def resample_mean(arr, factor: int):
    """Block-average a grid by an integer factor (NaN-aware). Use with ``transform * scale(factor)``."""
    a = np.asarray(arr, float)
    r, c = (a.shape[0] // factor) * factor, (a.shape[1] // factor) * factor
    blocks = a[:r, :c].reshape(r // factor, factor, c // factor, factor)
    with np.errstate(invalid="ignore"):
        return np.nanmean(blocks, axis=(1, 3))


def rasterize(gdf, transform, shape, values=None, fill=0, all_touched=False, dtype="int32"):
    """Burn vector features into a grid aligned with ``transform``.

    ``values`` may be a column name or a constant (default 1). Later features overwrite
    earlier ones where they overlap.
    """
    from rasterio import features
    if gdf is None or len(gdf) == 0:
        return np.full(shape, fill, dtype=dtype)
    vals = gdf[values] if isinstance(values, str) else [1 if values is None else values] * len(gdf)
    shapes = ((g, v) for g, v in zip(gdf.geometry, vals) if g is not None and not g.is_empty)
    return features.rasterize(shapes, out_shape=shape, transform=transform, fill=fill,
                              all_touched=all_touched, dtype=dtype)


def distance_to(gdf, transform, shape, all_touched=True, pad_m: float = 0.0):
    """Euclidean distance (km) from every cell centre to the nearest feature (lines, points or areas).

    Computed on the grid, so it is accurate to about half a cell. Cells are assumed square
    and the CRS metric. ``pad_m`` extends the grid on every side before burning the features,
    so that lines or towns just outside the study area still count (otherwise cells near the
    edge look farther from the network than they are). Returns +inf if ``gdf`` is empty.
    """
    from rasterio.transform import Affine
    from scipy import ndimage
    p = int(np.ceil(pad_m / abs(transform.a))) if pad_m else 0
    t = transform @ Affine.translation(-p, -p)
    big = (shape[0] + 2 * p, shape[1] + 2 * p)
    burned = rasterize(gdf, t, big, all_touched=all_touched).astype(bool)
    if not burned.any():
        return np.full(shape, np.inf)
    d = ndimage.distance_transform_edt(~burned) * abs(transform.a) / 1000.0
    return d[p:p + shape[0], p:p + shape[1]]


def add_scalebar(ax, length_km: float, units_per_km: float = 1.0, loc=(0.05, 0.05), color="black"):
    """Draw a simple scale bar in axes-fraction position ``loc`` on a map in metric units."""
    x0, x1 = ax.get_xlim(); y0, y1 = ax.get_ylim()
    x = x0 + loc[0] * (x1 - x0); y = y0 + loc[1] * (y1 - y0)
    L = length_km * units_per_km
    ax.plot([x, x + L], [y, y], color=color, lw=3, solid_capstyle="butt")
    label = f"{length_km:g} km" if length_km >= 1 else f"{length_km * 1000:g} m"
    ax.text(x + L / 2, y + 0.02 * (y1 - y0), label, ha="center", va="bottom", fontsize=8, color=color,
            bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.75))


def add_north_arrow(ax, loc=(0.95, 0.88), color="black"):
    """North arrow for a north-up map (axes-fraction position)."""
    ax.annotate("N", xy=(loc[0], loc[1] + 0.07), xytext=(loc[0], loc[1]), xycoords="axes fraction",
                ha="center", va="center", fontsize=9, fontweight="bold", color=color,
                arrowprops=dict(arrowstyle="-|>", color=color, lw=1.2))
