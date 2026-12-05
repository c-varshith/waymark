"""Assign each Houston crash to an H3 res-9 road cell via a 100 m road snap.

Usage: python pipeline/crash_cells.py data/processed/houston_roads.graphml [cells_path]
Reads  data/processed/crashes_houston.parquet (id, lat, lon, ...) read-only.
Writes data/processed/crash_cells.parquet (id, cell) and prints the drop log.
"""
import json
import sys

import geopandas as gpd
import h3
import osmnx as ox
import pandas as pd
import shapely
from shapely.geometry import box

SNAP_M = 100
RES = 9


def main(graphml, cells_path="data/processed/cells_train.parquet"):
    w, s, e, n = json.load(open("config/regions.json"))["houston"]["bbox"]
    cells = pd.read_parquet(cells_path)
    valid = set(cells.cell)

    cr = pd.read_parquet("data/processed/crashes_houston.parquet",
                         columns=["id", "lat", "lon"])
    log = {"crashes_in": len(cr)}
    cr = cr[(cr.lon >= w) & (cr.lon <= e) & (cr.lat >= s) & (cr.lat <= n)]
    log["after_box_filter"] = len(cr)
    log["dropped_outside_box"] = log["crashes_in"] - len(cr)

    G = ox.convert.to_undirected(ox.load_graphml(graphml))
    _, edges = ox.graph_to_gdfs(G)
    edges = edges.reset_index(drop=True)[["geometry"]]
    edges["geometry"] = edges.geometry.intersection(box(w, s, e, n))
    edges = edges[~edges.geometry.is_empty]
    crs_m = edges.estimate_utm_crs()
    edges = edges.to_crs(crs_m).reset_index(drop=True)

    pts = gpd.GeoDataFrame(cr, geometry=gpd.points_from_xy(cr.lon, cr.lat),
                           crs="EPSG:4326").to_crs(crs_m)
    j = gpd.sjoin_nearest(pts, edges, how="left", max_distance=SNAP_M,
                          distance_col="snap_m")
    j = j.sort_values("snap_m").drop_duplicates("id", keep="first")
    log["dropped_no_road_within_100m"] = int(j.index_right.isna().sum())
    j = j[j.index_right.notna()].copy()

    # snapped point on the nearest line, back to lon/lat, then to a cell
    lines = edges.geometry.loc[j.index_right.astype(int)].to_numpy()
    sp = shapely.line_interpolate_point(lines, shapely.line_locate_point(lines, j.geometry.to_numpy()))
    sp = gpd.GeoSeries(sp, crs=crs_m).to_crs("EPSG:4326")
    j["cell"] = [h3.latlng_to_cell(y, x, RES) for x, y in zip(sp.x, sp.y)]
    raw = [h3.latlng_to_cell(a, b, RES) for a, b in zip(j.lat, j.lon)]
    log["snapped_to_different_cell"] = int((j.cell.to_numpy() != pd.Series(raw).to_numpy()).sum())

    keep = j.cell.isin(valid)
    log["dropped_cell_not_in_table"] = int((~keep).sum())
    out = j.loc[keep, ["id", "cell"]].reset_index(drop=True)
    log["kept"] = len(out)
    log["retention_pct"] = round(100 * len(out) / log["crashes_in"], 1)
    assert out.id.is_unique
    out.to_parquet("data/processed/crash_cells.parquet", index=False)
    print(log)


if __name__ == "__main__":
    main(*sys.argv[1:])
