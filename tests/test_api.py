import hashlib
import json
import shutil
import time
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import api.main as api
from api.weather import ATTRIBUTION, WeatherClient, parse_payload

ROOT = Path(__file__).resolve().parents[1]
RAW = json.loads((ROOT / "summaries/open_meteo_raw_response.json").read_text())


@pytest.fixture
def app_state(monkeypatch):
    monkeypatch.setenv("WAYMARK_NO_WEATHER_REFRESH", "1")
    state = api.State()
    state.weather = WeatherClient()
    state.weather.frame = parse_payload(RAW)
    # The saved response is a fixture and may no longer cover the current hour.
    current = pd.Timestamp.now(tz="UTC").floor("h")
    if current not in set(state.weather.frame.hour_utc):
        row = state.weather.frame.iloc[[0]].copy()
        row["hour_utc"] = current
        state.weather.frame = pd.concat([state.weather.frame, row], ignore_index=True)
    state.weather.fetched_at = time.time()
    monkeypatch.setattr(api, "STATE", state)
    return state


def test_health_attribution(app_state):
    with TestClient(api.app) as client:
        response = client.get("/api/health")
        assert response.status_code == 200
        assert ATTRIBUTION in response.json()["attributions"]


def test_health_shows_rate_limit_details(app_state):
    app_state.weather.rate_limit = {"reason": "Daily API request limit exceeded."}
    app_state.weather.next_attempt_at = time.time() + 600
    with TestClient(api.app) as client:
        weather = client.get("/api/health").json()["weather"]
        assert weather["last_429_reason"] == "Daily API request limit exceeded."
        assert weather["rate_limited_until_utc"] is not None


def test_health_degraded_without_scoring_snapshot(app_state, monkeypatch):
    monkeypatch.setenv("WAYMARK_MODE", "fixture")
    with TestClient(api.app) as client:
        body = client.get("/api/health").json()
        assert body["status"] == "degraded"
        assert body["last_scored_at_utc"] is None


def test_health_degraded_on_worker_error(app_state):
    from types import SimpleNamespace
    app_state.booster = object()
    app_state.worker = SimpleNamespace(snapshot={"scored_at_utc": "example"}, last_error="failed")
    assert api.health()["status"] == "degraded"


def test_release_threshold_hash():
    from api.constants import THRESHOLD_SHA256
    from common.scoring import sha256
    assert sha256(ROOT / "models/houston/threshold.json") == THRESHOLD_SHA256


def test_cells_are_closed_lon_lat_polygons(app_state):
    with TestClient(api.app) as client:
        response = client.get("/api/cells")
    assert response.status_code == 200
    data = response.json()
    assert data["type"] == "FeatureCollection" and len(data["features"]) == 846
    for feature in data["features"]:
        assert feature["geometry"]["type"] == "Polygon"
        ring = feature["geometry"]["coordinates"][0]
        assert ring[0] == ring[-1]
        assert all(-95.5 < lon < -95.2 and 29.6 < lat < 29.9 for lon, lat in ring)


def test_fixture_scores(app_state, monkeypatch):
    monkeypatch.setenv("WAYMARK_MODE", "fixture")
    with TestClient(api.app) as client:
        response = client.get("/api/scores")
    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "fixture" and len(body["scores"]) == 846 and body["threshold"] == 95


def test_missing_weather_returns_503(app_state):
    app_state.weather = WeatherClient()
    with TestClient(api.app) as client:
        assert client.get("/api/scores").status_code == 503


def test_missing_model_returns_503(app_state, monkeypatch, tmp_path):
    directory = tmp_path / "model"
    shutil.copytree(api.MODEL_DIR, directory)
    (directory / "model.txt").unlink()
    monkeypatch.setattr(api, "MODEL_DIR", directory)
    with TestClient(api.app) as client:
        assert client.get("/api/scores").status_code == 503


def test_hash_mismatch_refuses_startup(app_state, monkeypatch, tmp_path):
    directory = tmp_path / "model"
    shutil.copytree(api.MODEL_DIR, directory)
    with (directory / "model.txt").open("a") as f:
        f.write("\ncorrupted\n")
    monkeypatch.setattr(api, "MODEL_DIR", directory)
    with pytest.raises(RuntimeError, match="hash mismatch"):
        with TestClient(api.app):
            pass


def test_feature_mismatch_refuses_startup(app_state, monkeypatch, tmp_path):
    directory = tmp_path / "model"
    shutil.copytree(api.MODEL_DIR, directory)
    schema_path = directory / "feature_schema.json"
    schema = json.loads(schema_path.read_text())
    schema["features"][0] = "incorrect_feature"
    schema_path.write_text(json.dumps(schema))
    manifest_path = directory / "artifact_manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["sha256"]["feature_schema.json"] = hashlib.sha256(schema_path.read_bytes()).hexdigest()
    manifest_path.write_text(json.dumps(manifest))
    monkeypatch.setattr(api, "MODEL_DIR", directory)
    with pytest.raises(RuntimeError, match="feature schema differs"):
        with TestClient(api.app):
            pass
