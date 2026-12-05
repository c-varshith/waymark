"""Loads and validates every input. Used by training and evaluation."""
from __future__ import annotations
import h3
import numpy as np
import pandas as pd
from common.config import PROC, load_region
from common.features import hourly_table, utc, ROAD
from common.sampling import split_bounds, hour_grid

CELL_FILES = ["cells_houston.parquet", "cells_train.parquet"]


def synthetic_cells(r: dict, seed: int = 0) -> pd.DataFrame:
    w, s, e, n = r["bbox"]
    poly = h3.LatLngPoly([(s, w), (s, e), (n, e), (n, w)])
    cells = sorted(h3.polygon_to_cells(poly, r["h3_res"]))
    rng = np.random.default_rng(seed)
    ll = [h3.cell_to_latlng(c) for c in cells]
    return pd.DataFrame({
        "cell": cells, "lat": [a for a, _ in ll], "lon": [b for _, b in ll],
        "road_km": rng.gamma(2.0, 0.4, len(cells)),
        "major_road_km": rng.gamma(1.0, 0.15, len(cells)),
        "junction_count": rng.poisson(6, len(cells)),
    })


def validate_cells(cells: pd.DataFrame) -> None:
    need = {"cell", *ROAD}
    assert need <= set(cells.columns), f"cells missing columns: {need - set(cells.columns)}"
    assert cells["cell"].is_unique, "duplicate cells"
    assert not cells[ROAD].isna().any().any(), "NaN in road features"
    assert (cells[ROAD] >= 0).all().all(), "negative road features"


def load_inputs(region: str = "houston", synthetic: bool = False, log=print) -> dict:
    r = load_region(region)
    bounds = split_bounds(r["train_start_utc"])
    weather = pd.read_parquet(PROC / "weather_houston.parquet")
    hourly = hourly_table(weather, r["tz"], r["lat"], r["lon"])
    # every hour in every split window must exist in the hourly table
    have = pd.DatetimeIndex(hourly["hour_utc"])
    for sp in ("train", "val", "test"):
        missing = hour_grid(bounds, sp).difference(have)
        assert len(missing) == 0, f"{sp}: {len(missing)} hours missing from weather"

    cell_path = next((PROC / f for f in CELL_FILES if (PROC / f).exists()), None)
    cells_source = "real"
    if synthetic or cell_path is None:
        cells, cells_source = synthetic_cells(r), "SYNTHETIC"
    else:
        cells = pd.read_parquet(cell_path)
    validate_cells(cells)

    crashes = pd.read_parquet(PROC / "crashes_houston.parquet", columns=["id", "hour_utc", "lat", "lon"])
    assert crashes["id"].is_unique
    crashes["hour_utc"] = utc(crashes["hour_utc"])
    cc_path = PROC / "crash_cells.parquet"
    if cc_path.exists() and cells_source == "real":
        cc = pd.read_parquet(cc_path)[["id", "cell"]]
        n0 = len(crashes)
        crashes = crashes.merge(cc, on="id", how="inner", validate="1:1")
        pos_source = "road_snapped"
        log(f"crashes: {n0} -> {len(crashes)} after crash_cells join (rest were not snapped to a road cell)")
    else:
        crashes["cell"] = [h3.latlng_to_cell(a, b, r["h3_res"]) for a, b in zip(crashes.lat, crashes.lon)]
        pos_source = "h3_proxy"
        log("WARNING: using H3 proxy for crash cells; dry run only")
    return {"region": r, "bounds": bounds, "hourly": hourly, "cells": cells, "crashes": crashes,
            "cell_ids": cells["cell"].to_numpy(), "cells_source": cells_source,
            "positives_source": pos_source, "cell_path": str(cell_path)}
