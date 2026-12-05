"""Phase 2 cell build: road features per H3 res-9 cell, one code path for all cities.

Usage: python pipeline/roads_cells.py houston data/processed/houston_roads.graphml
Decisions (apply identically to every city):
  - undirected graph, two-way streets counted once
  - edges clipped to the region bbox before splitting by cell
  - service roads count toward road_km, not major_road_km or junction_count
"""
import json
import sys

import geopandas as gpd
import h3
import osmnx as ox
import pandas as pd
from shapely.geometry import Polygon, box

MAJOR = {"motorway", "trunk", "primary", "secondary",
         "motorway_link", "trunk_link", "primary_link", "secondary_link"}
EXCLUDE_SERVICE_FROM_JUNCTIONS = True
RES = 9


def first(v):
    return v[0] if isinstance(v, list) else v


def build(city, graphml_path, regions_path="config/regions.json"):
    cfg = json.load(open(regions_path))[city]
    w, s, e, n = cfg["bbox"]
    G = ox.load_graphml(graphml_path)
    Gu = ox.convert.to_undirected(G)  # two-way streets once
    nodes, edges = ox.graph_to_gdfs(Gu)
    edges = edges.reset_index(drop=True)
    edges["hw"] = edges["highway"].map(first)

    # clip to bbox in lon/lat, then project to metric CRS
    bb = box(w, s, e, n)
    edges["geometry"] = edges.geometry.intersection(bb)
    edges = edges[~edges.geometry.is_empty].copy()
    crs_m = edges.estimate_utm_crs()
    edges = edges.to_crs(crs_m)

    # H3 cells covering the box, as metric polygons
    poly = h3.LatLngPoly([(s, w), (s, e), (n, e), (n, w)])
    cells = sorted(h3.h3shape_to_cells(poly, RES))
    cg = gpd.GeoDataFrame(
        {"cell": cells},
        geometry=[Polygon([(lng, lat) for lat, lng in h3.cell_to_boundary(c)])
                  for c in cells],
        crs="EPSG:4326").to_crs(crs_m)

    # split road lines by cell and measure length
    pieces = gpd.overlay(edges[["hw", "geometry"]], cg, how="intersection",
                         keep_geom_type=True)
    pieces["km"] = pieces.length / 1000
    pieces["major"] = pieces["hw"].isin(MAJOR)
    road = pieces.groupby("cell")["km"].sum().rename("road_km")
    major = pieces[pieces.major].groupby("cell")["km"].sum().rename("major_road_km")

    # junctions: nodes with street_count >= 3, inside box
    Gj = Gu.copy()
    if EXCLUDE_SERVICE_FROM_JUNCTIONS:
        drop = [(u, v, k) for u, v, k, d in Gj.edges(keys=True, data=True)
                if first(d.get("highway")) == "service"]
        Gj.remove_edges_from(drop)
    sc = pd.Series(dict(Gj.degree()))
    jn = nodes.loc[sc[sc >= 3].index]
    jn = jn[(jn.x >= w) & (jn.x <= e) & (jn.y >= s) & (jn.y <= n)]
    jcell = [h3.latlng_to_cell(y, x, RES) for x, y in zip(jn.x, jn.y)]
    junc = pd.Series(jcell).value_counts().rename("junction_count")

    df = pd.concat([road, major, junc], axis=1).fillna(0).reset_index(names="cell")
    df = df[df.road_km > 0]  # road cells only
    df["junction_count"] = df.junction_count.astype(int)
    ll = [h3.cell_to_latlng(c) for c in df.cell]
    df["lat"], df["lon"] = [p[0] for p in ll], [p[1] for p in ll]
    df["city"] = city

    # exit checks
    assert df.cell.is_unique, "duplicate cells"
    assert (df[["road_km", "major_road_km", "junction_count"]] >= 0).all().all()
    assert (df.major_road_km <= df.road_km + 1e-9).all()
    print({"cells": len(df), "road_km_sum": round(df.road_km.sum(), 1),
           "major_km_sum": round(df.major_road_km.sum(), 1),
           "junctions": int(df.junction_count.sum())})
    return df


def to_geojson(df, path):
    feats = []
    for r in df.itertuples():
        ring = [[lng, lat] for lat, lng in h3.cell_to_boundary(r.cell)]
        ring.append(ring[0])  # closed [lon, lat] ring
        feats.append({"type": "Feature",
                      "properties": {"cell": r.cell, "road_km": r.road_km,
                                     "major_road_km": r.major_road_km,
                                     "junction_count": r.junction_count,
                                     "mode": "live"},
                      "geometry": {"type": "Polygon", "coordinates": [ring]}})
    json.dump({"type": "FeatureCollection", "features": feats}, open(path, "w"))


if __name__ == "__main__":
    city, gml = sys.argv[1], sys.argv[2]
    out = build(city, gml)
    name = "cells_train" if city == "houston" else f"cells_{city}"
    out.to_parquet(f"data/processed/{name}.parquet", index=False)
    to_geojson(out, f"data/processed/{name}.geojson")
