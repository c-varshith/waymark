"""Phase 1 — roads: build the Houston drive graph from the osmium extract and audit it.

Run from the repo root:  python -m pipeline.roads
"""
from __future__ import annotations

import json
import sys
from collections import Counter

import networkx as nx
import osmnx as ox

from common.config import PROCESSED, RAW, load_region
from common.osm import osm_snapshot

SRC = RAW / "osm" / "houston_roads.osm"
PBF = RAW / "osm" / "texas-latest.osm.pbf"
OUT = PROCESSED / "houston_roads.graphml"
AUDIT = PROCESSED / "roads_audit.json"
MIN_EDGES = 3_000  # sanity floor for a 10 x 10 km box; far below a real city grid
NON_DRIVE_SERVICE = {"alley", "driveway", "emergency_access", "parking", "parking_aisle", "private"}


def values(v) -> set:
    return set(v) if isinstance(v, list) else {v}


def main() -> int:
    region = load_region("houston")
    west, south, east, north = region["bbox"]
    if not SRC.exists():
        sys.exit(f"{SRC} not found: run  bash scripts/osm_extract.sh")

    ox.settings.useful_tags_way = sorted(set(ox.settings.useful_tags_way) | {"service", "motor_vehicle", "motorcar"})
    G = ox.graph_from_xml(str(SRC), bidirectional=False, simplify=True, retain_all=True)
    raw_nodes, raw_edges = G.number_of_nodes(), G.number_of_edges()

    drop = [
        (u, v, k) for u, v, k, d in G.edges(keys=True, data=True)
        if values(d.get("service")) & NON_DRIVE_SERVICE
        or "no" in values(d.get("motor_vehicle"))
        or "no" in values(d.get("motorcar"))
    ]
    G.remove_edges_from(drop)
    G.remove_nodes_from(list(nx.isolates(G)))
    nx.set_node_attributes(G, ox.stats.count_streets_per_node(G), "street_count")

    nodes, edges = G.number_of_nodes(), G.number_of_edges()
    directed_km = sum(d.get("length", 0.0) for _, _, d in G.edges(data=True)) / 1000
    xs = [d["x"] for _, d in G.nodes(data=True)]
    ys = [d["y"] for _, d in G.nodes(data=True)]
    outside = sum(not (west <= x <= east and south <= y <= north) for x, y in zip(xs, ys))
    junctions = sum(1 for _, d in G.nodes(data=True) if d.get("street_count", 0) >= 3)
    classes = Counter(
        (d["highway"] if isinstance(d.get("highway"), str) else (d.get("highway") or ["unknown"])[0])
        for _, _, d in G.edges(data=True)
    )

    PROCESSED.mkdir(parents=True, exist_ok=True)
    ox.save_graphml(G, OUT)
    audit = {
        "source_file": SRC.name,
        "osm_snapshot_utc": osm_snapshot(PBF),
        "nodes_before_filter": raw_nodes, "edges_before_filter": raw_edges,
        "edges_dropped_non_driving": len(drop),
        "nodes": nodes, "edges": edges,
        "directed_edge_km": round(directed_km, 1),
        "note": "two-way streets appear as two directed edges; Phase 2 must count them once",
        "junction_nodes_street_count_ge_3": junctions,
        "nodes_outside_box": outside,
        "bounds_lon_lat": [min(xs), min(ys), max(xs), max(ys)],
        "highway_classes": dict(classes.most_common()),
    }
    AUDIT.write_text(json.dumps(audit, indent=2))
    print(json.dumps({k: v for k, v in audit.items() if k != "highway_classes"}, indent=2))
    print("highway classes:", dict(classes.most_common()))
    if edges < MIN_EDGES:
        print(f"FAIL: only {edges} edges (floor {MIN_EDGES}); check the box and the extract")
        return 1
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
