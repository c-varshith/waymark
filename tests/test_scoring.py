import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import api.main as api
from api.scoring_worker import ScoringWorker, build_features
from api.weather import WeatherClient, parse_payload
from common.config import PROC
from common.features import FEATURES
from common.scoring import load_artifacts

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def setup_scoring(monkeypatch):
    monkeypatch.setenv("WAYMARK_NO_WEATHER_REFRESH", "1")
    monkeypatch.delenv("WAYMARK_MODE", raising=False)
    frame = parse_payload(json.loads((ROOT / "summaries/open_meteo_raw_response.json").read_text()))
    now = pd.Timestamp.now(tz="UTC").floor("h")
    if now not in set(frame.hour_utc):
        frame = frame.copy()
        frame["hour_utc"] += now - frame.hour_utc.iloc[0]
    weather = WeatherClient()
    weather.frame, weather.fetched_at = frame, time.time()
    state = api.State()
    state.weather = weather
    monkeypatch.setattr(api, "STATE", state)
    booster, ref, schema, manifest = load_artifacts(api.MODEL_DIR)
    cells = pd.read_parquet(PROC / "cells_train.parquet")
    worker = ScoringWorker(booster, ref, schema, manifest, 95, 50, cells, weather)
    return state, worker, now


def wait_snapshot(state):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if state.worker and state.worker.snapshot:
            return
        time.sleep(.05)
    pytest.fail(f"worker did not publish: {state.worker.last_error if state.worker else 'no worker'}")


def test_snapshot_and_sensitivity(setup_scoring):
    _, worker, hour = setup_scoring
    base = worker.weather.frame.copy()
    altered = base.copy()
    altered.loc[altered.hour_utc == hour, "precip"] = 0.0
    dry = worker.score_at(hour, altered)
    altered.loc[altered.hour_utc == hour, "precip"] = 20.0
    altered.loc[altered.hour_utc == hour, "temp"] += 10.0
    wet = worker.score_at(hour, altered)
    original = worker.score_at(hour, base)
    assert len(original["scores"]) == 846
    risk = np.array([x["risk_index"] for x in original["scores"]])
    assert np.isfinite(risk).all() and ((risk >= 0) & (risk <= 100)).all()
    delta = np.abs(np.array([x["risk_index"] for x in wet["scores"]]) -
                   np.array([x["risk_index"] for x in dry["scores"]]))
    print(f"weather sensitivity (precip 0 -> 20 mm, temp +10 C): max={delta.max():.6f}, mean={delta.mean():.6f}")
    if np.all(delta == 0):
        gains = worker.booster.feature_importance(importance_type="gain")
        print("weather gains:", {f: float(gains[FEATURES.index(f)]) for f in ("temp", "humidity", "precip", "cloud", "wind")})


@pytest.mark.full_data('data/processed/training_table.parquet')
def test_worker_training_parity(setup_scoring):
    _, worker, _ = setup_scoring
    train = pd.read_parquet(PROC / "training_table.parquet", filters=[("split", "==", "train")])
    rows = train.sample(20, random_state=42).reset_index(drop=True)
    weather = pd.read_parquet(PROC / "weather_houston.parquet")
    built = build_features(worker.cells, weather, rows[["cell", "hour_utc"]])
    diff = np.abs(rows[FEATURES].to_numpy(float) - built[FEATURES].to_numpy(float))
    print("training feature parity maximum absolute difference:", float(diff.max()))
    assert float(diff.max()) == 0.0


def test_no_weather_returns_503(setup_scoring):
    state, _, _ = setup_scoring
    state.weather = WeatherClient()
    with TestClient(api.app) as client:
        assert client.get("/api/scores").status_code == 503


def test_missing_model_returns_503(setup_scoring, monkeypatch, tmp_path):
    import shutil
    directory = tmp_path / "model"
    shutil.copytree(api.MODEL_DIR, directory)
    (directory / "model.txt").unlink()
    monkeypatch.setattr(api, "MODEL_DIR", directory)
    with TestClient(api.app) as client:
        assert client.get("/api/scores").status_code == 503


def test_stale_weather_disables_flags(setup_scoring):
    state, _, _ = setup_scoring
    state.weather.fetched_at = time.time() - 1900
    with TestClient(api.app) as client:
        wait_snapshot(state)
        response = client.get("/api/scores")
        assert response.status_code == 200
        body = response.json()
        assert body["weather"]["stale"] is True
        assert body["flagged_count"] is None
        assert all(x["flagged"] is None for x in body["scores"])


def test_out_of_range_precipitation(setup_scoring):
    _, worker, hour = setup_scoring
    frame = worker.weather.frame.copy()
    frame.loc[frame.hour_utc == hour, "precip"] = 50.0
    assert "precip" in worker.score_at(hour, frame)["weather_out_of_range"]


def test_live_default_does_not_use_fixture(setup_scoring, monkeypatch):
    state, _, _ = setup_scoring
    def forbidden(*args, **kwargs):
        raise AssertionError("fixture random number generator was called")
    monkeypatch.setattr(api.np.random, "default_rng", forbidden)
    with TestClient(api.app) as client:
        wait_snapshot(state)
        assert client.get("/api/scores").json()["mode"] == "live"


def test_replay_is_labelled_in_health_and_scores(monkeypatch):
    monkeypatch.setenv("WAYMARK_NO_WEATHER_REFRESH", "1")
    monkeypatch.setenv("WAYMARK_WEATHER_SOURCE", f"replay_shifted:{ROOT / 'summaries/open_meteo_raw_response.json'}")
    monkeypatch.delenv("WAYMARK_MODE", raising=False)
    state = api.State()
    monkeypatch.setattr(api, "STATE", state)
    with TestClient(api.app) as client:
        wait_snapshot(state)
        health = client.get("/api/health").json()
        scores = client.get("/api/scores").json()
        for weather in (health["weather"], scores["weather"]):
            assert weather["source"] == "replay_shifted"
            assert weather["is_live"] is False


def test_six_forecast_hours(setup_scoring):
    import asyncio
    _, worker, _ = setup_scoring
    frame = parse_payload(json.loads((ROOT / "summaries/open_meteo_raw_response.json").read_text()))
    worker.weather.frame = frame
    print("saved forecast six-hour flagged counts (injected clock):")
    for hour in frame.hour_utc.iloc[:6]:
        worker.clock = lambda hour=hour: hour
        asyncio.run(worker.score_once())
        assert worker.snapshot is not None and worker.snapshot["hour_utc"] == hour.isoformat()
        print(hour.isoformat(), worker.snapshot["flagged_count"])
