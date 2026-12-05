"""WAYMARK Houston API. Run: python -m api.main (binds 127.0.0.1:8000 only).

Fixture scores are available only with WAYMARK_MODE=fixture.
Startup refuses to run on an artifact hash or feature mismatch (load_artifacts raises RuntimeError and
is deliberately not caught). Missing files do not stop startup; the affected endpoints return 503.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager

import h3
import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException

from api.weather import ATTRIBUTION as WEATHER_ATTRIBUTION, CACHE_PATH, WeatherClient
from api.scoring_worker import ScoringWorker
from common.config import PROCESSED, ROOT, load_region
from common.scoring import load_artifacts, sha256

log = logging.getLogger("waymark.api")
MODEL_DIR = ROOT / "models" / "houston"
CELLS_PATH = PROCESSED / "cells_train.parquet"
OSM_ATTRIBUTION = "Road and hospital data \u00a9 OpenStreetMap contributors (ODbL 1.0)"
ATTRIBUTIONS = [WEATHER_ATTRIBUTION, OSM_ATTRIBUTION]
CELL_COLS = ["cell", "road_km", "major_road_km", "junction_count", "lat", "lon"]
FIXTURE_SEED = 42


class State:
    def __init__(self):
        self.booster = self.ref = self.schema = self.manifest = None
        self.threshold: float | None = None
        self.artifact_error: str | None = None
        self.cells_geojson: dict | None = None
        self.weather = WeatherClient(cache_path=CACHE_PATH, source=os.environ.get("WAYMARK_WEATHER_SOURCE", "live"))
        self.worker = None
        self.budget = None


STATE = State()


def _load_model() -> None:
    try:
        STATE.booster, STATE.ref, STATE.schema, STATE.manifest = load_artifacts(MODEL_DIR)
        threshold_data = json.loads((MODEL_DIR / "threshold.json").read_text())
        STATE.threshold = float(threshold_data["threshold"])
        STATE.budget = threshold_data.get("alert_cells_per_hour_max", 50)
        log.warning("threshold.json sha256=%s", sha256(MODEL_DIR / "threshold.json"))
        STATE.artifact_error = None
    except FileNotFoundError as e:   # missing file: start, serve 503. RuntimeError (mismatch) propagates.
        STATE.booster = STATE.ref = STATE.schema = STATE.manifest = STATE.threshold = None
        STATE.artifact_error = f"missing artifact: {e}"
        log.error(STATE.artifact_error)


@asynccontextmanager
async def lifespan(app: FastAPI):
    _load_model()
    tasks = []
    if os.environ.get("WAYMARK_NO_WEATHER_REFRESH") != "1":
        tasks.append(asyncio.create_task(STATE.weather.run_forever()))
    if STATE.booster is not None and os.environ.get("WAYMARK_MODE") != "fixture":
        STATE.worker = ScoringWorker(STATE.booster, STATE.ref, STATE.schema, STATE.manifest,
                                     STATE.threshold, STATE.budget, _read_cells(), STATE.weather)
        tasks.append(asyncio.create_task(STATE.worker.run_forever()))
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


app = FastAPI(title="WAYMARK Houston API", version="7a", lifespan=lifespan)


def _need_model() -> None:
    if STATE.booster is None or STATE.ref is None or STATE.threshold is None:
        raise HTTPException(503, detail=f"model not available: {STATE.artifact_error or 'not loaded'}")


def _need_weather() -> None:
    if not STATE.weather.available():
        raise HTTPException(503, detail="weather not available yet (no successful Open-Meteo fetch)")
    now = pd.Timestamp.now(tz="UTC").floor("h")
    if now not in set(STATE.weather.frame["hour_utc"]):
        raise HTTPException(503, detail="weather data does not cover the current hour")


def _read_cells() -> pd.DataFrame:
    if not CELLS_PATH.exists():
        raise HTTPException(503, detail=f"cell table not found: {CELLS_PATH.relative_to(ROOT)}")
    df = pd.read_parquet(CELLS_PATH)
    missing = set(CELL_COLS) - set(df.columns)
    if missing or not df["cell"].is_unique:
        raise HTTPException(503, detail=f"cell table invalid (missing={sorted(missing)})")
    return df[CELL_COLS]


def _cells_geojson() -> dict:
    if STATE.cells_geojson is None:
        feats = []
        for row in _read_cells().itertuples(index=False):
            ring = [[lng, lat] for lat, lng in h3.cell_to_boundary(row.cell)]
            ring.append(ring[0])
            feats.append({
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [ring]},
                "properties": {"cell": row.cell, "road_km": row.road_km, "major_road_km": row.major_road_km,
                               "junction_count": int(row.junction_count), "lat": row.lat, "lon": row.lon},
            })
        STATE.cells_geojson = {"type": "FeatureCollection", "features": feats}
    return STATE.cells_geojson


@app.get("/api/health")
def health():
    w = STATE.weather.status()
    worker_ready = STATE.worker is not None and STATE.worker.snapshot is not None and STATE.worker.last_error is None
    ok = STATE.booster is not None and w["available"] and not w["stale"] and CELLS_PATH.exists() and worker_ready
    return {
        "status": "ok" if ok else "degraded",
        "mode": "fixture" if os.environ.get("WAYMARK_MODE") == "fixture" else "live",
        "region": "houston",
        "tz": load_region("houston")["tz"],
        "model_loaded": STATE.booster is not None,
        "artifact_error": STATE.artifact_error,
        "cells_available": CELLS_PATH.exists(),
        "weather": w,
        "last_scored_at_utc": STATE.worker.snapshot["scored_at_utc"] if STATE.worker and STATE.worker.snapshot else None,
        "worker_last_error": STATE.worker.last_error if STATE.worker else None,
        "attributions": ATTRIBUTIONS,
    }


@app.get("/api/cells")
def cells():
    return _cells_geojson()


@app.get("/api/scores")
def scores():
    """Live relative indices, or explicitly enabled fixture data."""
    _need_model()
    _need_weather()
    if os.environ.get("WAYMARK_MODE") != "fixture":
        worker = STATE.worker
        snapshot = worker.snapshot if worker else None
        if snapshot is None or snapshot["hour_utc"] != pd.Timestamp.now(tz="UTC").floor("h").isoformat():
            raise HTTPException(503, detail="no score snapshot for the current hour")
        weather = STATE.weather.status()
        stale = weather["stale"]
        return {"mode": "live", "region": "houston", "hour_utc": snapshot["hour_utc"],
                "scored_at_utc": snapshot["scored_at_utc"], "threshold": snapshot["threshold"],
                "flagged_count": None if stale else snapshot["flagged_count"],
                "weather": {"stale": stale, "age_seconds": weather["age_seconds"],
                            "fetched_at_utc": weather["fetched_at_utc"],
                            "source": weather["source"], "is_live": weather["is_live"],
                            "out_of_range": list(snapshot["weather_out_of_range"])},
                "model": {"git_commit": STATE.manifest["git_commit"], "sha256": STATE.manifest["sha256"]},
                "attributions": ATTRIBUTIONS,
                "scores": [{**dict(score), "flagged": None if stale else score["flagged"]}
                           for score in snapshot["scores"]]}
    df = _read_cells().sort_values("cell")
    rng = np.random.default_rng(FIXTURE_SEED)
    risk = np.round(rng.uniform(0, 100, len(df)), 1)
    hour = pd.Timestamp.now(tz="UTC").floor("h")
    w = STATE.weather.status()
    return {
        "mode": "fixture",
        "note": "Fixture data. Values are seeded random numbers, not model predictions.",
        "region": "houston",
        "hour_utc": hour.isoformat(),
        "threshold": STATE.threshold,
        "weather_stale": w["stale"],
        "attributions": ATTRIBUTIONS,
        "scores": [{"cell": c, "risk_index": float(r), "flagged": bool(r >= STATE.threshold)}
                   for c, r in zip(df["cell"], risk)],
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
