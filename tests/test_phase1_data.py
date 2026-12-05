"""Phase 1 exit checks.  Run:  pytest tests/test_phase1_data.py -v"""
import json
import math

import h3
import numpy as np
import osmnx as ox
import pandas as pd
import pytest

from common.config import PROCESSED, ROOT, load_region

REGION = load_region("houston")
W, S, E, N = REGION["bbox"]
HW, HS, HE, HN = REGION["hospital_bbox"]
TMC = (29.7075, -95.4010)  # Texas Medical Center, approximate


def need(path):
    if not path.exists():
        pytest.fail(f"missing {path.relative_to(ROOT)}: run the step that creates it")
    return path


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(a))


def test_region_config():
    assert W < E and S < N, "bbox must be [west, south, east, north]"
    assert HW < W and HS < S and HE > E and HN > N, "hospital_bbox must contain bbox with a margin"
    assert REGION["h3_res"] == 9


@pytest.mark.full_data('data/processed/crashes_houston.parquet')
def test_crashes():
    df = pd.read_parquet(need(PROCESSED / "crashes_houston.parquet"))
    assert {"id", "start_time_local", "hour_utc", "lat", "lon", "city", "timezone"} <= set(df.columns)
    assert str(df["hour_utc"].dt.tz) == "UTC"
    assert df["hour_utc"].notna().all()
    assert (df["hour_utc"].dt.minute == 0).all() and (df["hour_utc"].dt.second == 0).all()
    assert df["id"].is_unique
    assert df["lon"].between(W, E).all() and df["lat"].between(S, N).all()
    assert df["hour_utc"].dt.year.between(2016, 2023).all()
    cells = [h3.latlng_to_cell(a, b, REGION["h3_res"]) for a, b in zip(df["lat"], df["lon"])]
    n_pos = len(pd.DataFrame({"c": cells, "h": df["hour_utc"].to_numpy()}).drop_duplicates())
    assert n_pos >= 5_000, f"only {n_pos} positive cell-hours: widen the box (plan floor is 5,000)"


def test_weather():
    w = pd.read_parquet(need(PROCESSED / "weather_houston.parquet"))
    full = pd.date_range("2016-01-01 00:00", "2022-12-31 23:00", freq="h", tz="UTC")
    assert len(w) == len(full) == 61_368
    assert w["hour_utc"].is_unique and w["hour_utc"].is_monotonic_increasing
    assert (pd.DatetimeIndex(w["hour_utc"]) == full).all()
    assert list(w.columns) == ["hour_utc", "temp", "humidity", "precip", "cloud", "wind"]
    assert not w.drop(columns="hour_utc").isna().any().any()


@pytest.mark.full_data('data/processed/houston_roads.graphml')
def test_roads():
    G = ox.load_graphml(need(PROCESSED / "houston_roads.graphml"))
    assert G.number_of_edges() >= 3_000
    margin = 0.05  # complete_ways keeps ways that cross the box edge
    for _, d in G.nodes(data=True):
        assert W - margin <= d["x"] <= E + margin and S - margin <= d["y"] <= N + margin


def test_hospitals():
    h = pd.read_parquet(need(PROCESSED / "hospitals_houston.parquet"))
    assert {"osm_id", "name", "lat", "lon", "emergency"} <= set(h.columns)
    assert len(h) >= 10
    assert h["osm_id"].is_unique
    assert h[["lat", "lon"]].notna().all().all()
    assert h["lon"].between(HW, HE).all() and h["lat"].between(HS, HN).all()
    assert h["emergency"].notna().all()  # values are OSM's own (yes/no/other) or "unknown"; counts are in hospitals_audit.json
    near = sum(haversine_km(TMC[0], TMC[1], a, b) < 3 for a, b in zip(h["lat"], h["lon"]))
    assert near >= 2, f"only {near} hospitals within 3 km of the Texas Medical Center: check the margin"


def test_manifest():
    m = json.loads(need(ROOT / "data_manifest.json").read_text())

    def shas(node):
        if isinstance(node, dict):
            for k, v in node.items():
                if k == "sha256":
                    yield v
                else:
                    yield from shas(v)
        elif isinstance(node, list):
            for v in node:
                yield from shas(v)

    found = list(shas(m))
    assert found and all(isinstance(s, str) and len(s) == 64 for s in found)
    for name, ds in m["datasets"].items():
        assert ds["audit"] is not None, f"{name}: no audit in manifest"
        assert ds["processed_file"] is not None, f"{name}: no processed file in manifest"
