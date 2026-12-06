"""Download the real-data sample for the Wiltshire case study into data/wiltshire/.

    python scripts/fetch_wiltshire_data.py

You do not need to run this: the files it writes are already in the repository.
It is here so the sample can be rebuilt, moved to another area (edit BBOX and
ROOF_BBOX, British National Grid metres) or refreshed when the sources update.

Every source is an ArcGIS REST service hosted on arcgis.com. Licences are listed in
data/wiltshire/README.md. Needs only the standard library, rasterio and geopandas.
"""
from __future__ import annotations

import json
import pathlib
import urllib.parse
import urllib.request

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from shapely.geometry import box

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "wiltshire"
CRS = "EPSG:27700"                                    # British National Grid
BBOX = (380_000, 152_000, 396_000, 168_000)           # 16 x 16 km around Trowbridge and Melksham
DTM_RES = 25                                          # metres
MARGIN = 3_000                                        # context layers (lines, towns) reach 3 km beyond BBOX
CONTEXT_BBOX = (BBOX[0] - MARGIN, BBOX[1] - MARGIN, BBOX[2] + MARGIN, BBOX[3] + MARGIN)
ROOF_BBOX = (390_750, 161_850, 391_350, 162_450)      # 600 x 600 m at Bowerhill, Melksham

EA = "https://utility.arcgis.com/usrsvcs/servers/{}/rest/services/LIDAR/{}/ImageServer/exportImage"
EA_DTM = EA.format("f9c4694d7d5140638536c4afe4119e6d", "LIDAR_Composite_1m_DTM")
EA_DSM = EA.format("5b0eefaf165d46699a2e844c4d074971", "LIDAR_Composite_1m_FZ_DSM")
NE = "https://services.arcgis.com/JJzESW51TqeY9uat/arcgis/rest/services/{}/FeatureServer/0"
ONS = "https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/{}/FeatureServer/0"
LAYERS = {   # layer name: (url, fields to keep)
    "sssi": (NE.format("SSSI_England"), ["NAME", "REF_CODE"]),
    "aonb": (NE.format("Areas_of_Outstanding_Natural_Beauty_England"), ["NAME", "CODE"]),
    "ancient_woodland": (NE.format("Ancient_Woodland_England"), ["NAME", "THEMNAME", "STATUS"]),
    "alc_provisional": (NE.format("Provisional Agricultural Land Classification (ALC) (England)"), ["ALC_GRADE"]),
    "woodland_nfi": ("https://services2.arcgis.com/mHXjwgl3OARRqqD4/arcgis/rest/services/"
                     "National_Forest_Inventory_England_2025/FeatureServer/0", ["CATEGORY", "IFT_IOA"]),
    "built_up_areas": (ONS.format("main_ONS_BUA_2024_EW_V2"), ["BUA24CD", "BUA24NM"]),
    "parishes": (ONS.format("Parishes_and_Non_Civil_Parished_Areas_December_2023_Boundaries_EW_BGC"),
                 ["PARNCP23CD", "PARNCP23NM"]),
}
OSM_POWER = ("https://services-eu1.arcgis.com/zci5bUiJ8olAal7N/arcgis/rest/services/"
             "OpenStreetMap_Power_Lines_for_Europe/FeatureServer/0")
REPD = ("https://services1.arcgis.com/SfF67lOzKAmtSACX/arcgis/rest/services/"
        "Renewable_Energy_Planning_Database/FeatureServer/1")
OS_BUILDINGS = ("https://services.arcgis.com/qHLhLQrcvEnxjtPr/arcgis/rest/services/"
                "OS_OpenMap_Local_Buildings/FeatureServer/1")


def _get(url, params, timeout=300):
    return urllib.request.urlopen(url.replace(" ", "%20") + "?" + urllib.parse.urlencode(params), timeout=timeout)


def query(url, bbox, fields="*", where="1=1"):
    """All features of a FeatureServer layer intersecting bbox, as a GeoDataFrame in BNG."""
    feats, offset = [], 0
    while True:
        params = {"where": where, "geometry": ",".join(map(str, bbox)), "geometryType": "esriGeometryEnvelope",
                  "inSR": 27700, "outSR": 27700, "spatialRel": "esriSpatialRelIntersects",
                  "outFields": fields if isinstance(fields, str) else ",".join(fields), "f": "geojson",
                  "resultOffset": offset, "resultRecordCount": 1000}
        page = json.load(_get(url + "/query", params))
        got = page.get("features", [])
        feats += got
        more = page.get("exceededTransferLimit") or page.get("properties", {}).get("exceededTransferLimit")
        if not got or not more:
            break
        offset += len(got)
    gdf = gpd.GeoDataFrame.from_features(feats, crs=CRS)
    return gdf.set_crs(CRS, allow_override=True)


def clip(gdf, bbox):
    gdf = gdf.copy()
    gdf["geometry"] = gdf.geometry.make_valid()
    out = gdf.clip(box(*bbox))
    out = out[~out.geometry.is_empty]
    if out.geom_type.str.contains("Polygon|GeometryCollection").any():   # keep areas only
        out = out.explode(index_parts=False)
        out = out[out.geom_type == "Polygon"]
    for col in out.columns:
        if out[col].dtype == object or str(out[col].dtype).startswith("str"):
            out[col] = out[col].astype(str).str.strip().replace({"None": None})
    return out.reset_index(drop=True)


def export_image(url, bbox, res, path, decimals=2):
    w, h = int((bbox[2] - bbox[0]) / res), int((bbox[3] - bbox[1]) / res)
    params = {"bbox": ",".join(map(str, bbox)), "bboxSR": 27700, "imageSR": 27700, "size": f"{w},{h}",
              "format": "tiff", "pixelType": "F32", "noData": -9999, "f": "image",
              "interpolation": "RSP_BilinearInterpolation" if res > 1 else "RSP_NearestNeighbor"}
    tmp = path.with_suffix(".raw.tif")
    tmp.write_bytes(_get(url, params).read())
    with rasterio.open(tmp) as src:
        arr, profile = src.read(1), src.profile
    tmp.unlink()
    arr = np.where(arr <= -9999, np.nan, np.round(arr, decimals)).astype("float32")
    profile.update(driver="GTiff", dtype="float32", nodata=np.nan, compress="deflate", predictor=3,
                   tiled=True, blockxsize=256, blockysize=256)
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(arr, 1)
        dst.update_tags(source="Environment Agency LIDAR Composite 2025 (OGL v3)",
                        attribution="© Environment Agency copyright and/or database right 2025")
    print(path.name, arr.shape, f"{np.nanmin(arr):.1f}-{np.nanmax(arr):.1f} m")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    export_image(EA_DTM, BBOX, DTM_RES, OUT / "dtm_25m.tif")

    gpkg = OUT / "constraints.gpkg"
    gpkg.unlink(missing_ok=True)
    for name, (url, fields) in LAYERS.items():
        bb = CONTEXT_BBOX if name == "built_up_areas" else BBOX
        gdf = clip(query(url, bb, fields), bb)[fields + ["geometry"]]
        gdf.to_file(gpkg, layer=name, driver="GPKG")
        print(name, len(gdf))

    power = query(OSM_POWER, CONTEXT_BBOX, ["osm_id", "power", "voltage", "name", "operator", "line", "cables"],
                  where="power IN ('line','minor_line','cable')")
    power = clip(power, CONTEXT_BBOX)
    power["voltage_kv"] = pd.to_numeric(power["voltage"].astype(str).str.split(";").str[0],
                                        errors="coerce") / 1000
    power.to_file(OUT / "power_lines_osm.gpkg", layer="power_lines", driver="GPKG")
    print("power_lines", len(power))

    repd = query(REPD, BBOX, ["Ref_ID", "Site_Name", "Installed_Capacity__MWelec_", "Development_Status__short_",
                              "Mounting_Type_for_Solar", "Planning_Authority", "Operational"],
                 where="Technology_Type='Solar Photovoltaics'")
    repd = repd.rename(columns={"Installed_Capacity__MWelec_": "capacity_mw", "Development_Status__short_": "status",
                                "Mounting_Type_for_Solar": "mounting", "Operational": "operational_date"})
    for col in ["Site_Name", "mounting", "status"]:
        repd[col] = repd[col].astype(str).str.strip().replace({"None": None})
    repd.to_file(OUT / "solar_farms_repd.gpkg", layer="repd_solar", driver="GPKG")
    print("repd_solar", len(repd))

    roof = OUT / "rooftop"
    roof.mkdir(exist_ok=True)
    export_image(EA_DSM, ROOF_BBOX, 1, roof / "dsm_1m.tif")
    export_image(EA_DTM, ROOF_BBOX, 1, roof / "dtm_1m.tif")
    bld = query(OS_BUILDINGS, ROOF_BBOX, ["ID", "FEATCODE"])
    bld = bld[bld.within(box(*ROOF_BBOX))].reset_index(drop=True)     # whole buildings only
    bld.insert(0, "building_id", np.arange(1, len(bld) + 1))
    bld[["building_id", "ID", "geometry"]].rename(columns={"ID": "os_id"}).to_file(
        roof / "buildings_os.gpkg", layer="buildings", driver="GPKG")
    print("buildings", len(bld))


if __name__ == "__main__":
    main()
