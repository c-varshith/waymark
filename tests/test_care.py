import json
import shutil
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import api.main as api
from common.care import care_gap, d75, haversine_km, nearest_hospital, priority
from common.config import PROC
from common.scoring import sha256

ROOT = Path(__file__).resolve().parents[1]


def inputs():
    cells = pd.read_parquet(PROC / "cells_train.parquet")
    hospitals = pd.read_parquet(PROC / "hospitals_houston.parquet")
    exclusions = json.loads((ROOT / "config/hospital_exclusions.json").read_text())
    return cells, hospitals[~hospitals.osm_id.isin([x["osm_id"] for x in exclusions])].reset_index(drop=True)


def test_one_degree():
    assert abs(haversine_km(0, 0, 1, 0) - 111.2) < .2


def test_balltree_matches_all_brute_force():
    cells, hospitals = inputs()
    actual = nearest_hospital(cells, hospitals).hospital_km.to_numpy()
    expected = np.array([np.min(haversine_km(row.lat, row.lon, hospitals.lat.to_numpy(), hospitals.lon.to_numpy()))
                         for row in cells.itertuples()])
    difference = float(np.max(np.abs(actual - expected)))
    print("BallTree max absolute difference km:", difference)
    assert difference < 1e-6


def test_empty_and_boundaries():
    cells, hospitals = inputs()
    for empty in (None, hospitals.iloc[:0]):
        got = nearest_hospital(cells.iloc[:2], empty)
        assert got.hospital_km.isna().all() and got.hospital_id.isna().all()
        assert (got.status == "unavailable").all()
    assert d75([]) is None and d75([1, 2, 3, 4]) == 3.25
    assert care_gap(95, 95, 2, 2) is True
    assert care_gap(94, 95, 2, 2) is False
    assert care_gap(None, 95, 2, 2) is None
    assert care_gap(95, None, 2, 2) is None
    assert care_gap(95, 95, None, 2) is None
    assert care_gap(95, 95, 2, None) is None
    assert priority(50, 10) == .5 and priority(50, 20) == .5
    assert priority(None, 10) is None and priority(50, None) is None


def test_exclusion_and_source_hash():
    _, hospitals = inputs()
    params = json.loads((PROC / "care_params.json").read_text())
    assert len(hospitals) == 28
    assert "n12164878341" not in set(hospitals.osm_id)
    assert sha256(PROC / "hospitals_houston.parquet") == params["hospitals_sha256"]


@pytest.fixture
def replay_state(monkeypatch):
    monkeypatch.setenv("WAYMARK_NO_WEATHER_REFRESH", "1")
    monkeypatch.setenv("WAYMARK_WEATHER_SOURCE", f"replay_shifted:{ROOT / 'summaries/open_meteo_raw_response.json'}")
    monkeypatch.delenv("WAYMARK_MODE", raising=False)
    state = api.State()
    monkeypatch.setattr(api, "STATE", state)
    return state


def wait_snapshot(state):
    end = time.monotonic() + 10
    while time.monotonic() < end:
        if state.worker and state.worker.snapshot:
            return
        time.sleep(.05)
    pytest.fail("snapshot not available")


def test_endpoints_share_snapshot_and_replay(replay_state):
    with TestClient(api.app) as client:
        wait_snapshot(replay_state)
        hospital = client.get("/api/hospitals")
        scores = client.get("/api/scores")
        gaps = client.get("/api/care-gaps")
        assert hospital.status_code == scores.status_code == gaps.status_code == 200
        h, s, g = hospital.json(), scores.json(), gaps.json()
        assert h["count"] == 28 and len(h["hospitals"]) == 28
        assert all(x["emergency_capability"] == "unverified" for x in h["hospitals"])
        assert len(g["cells"]) == 846 and g["hour_utc"] == s["hour_utc"]
        assert g["mode"] == "live" and g["weather"]["source"] == "replay_shifted"
        assert g["weather"]["is_live"] is False
        assert g["note"] == "Planning view - not dispatch. Straight-line distances."
        assert all(x["hospital_km"] > 0 for x in g["cells"])


def test_stale_care_gap_is_null(replay_state):
    with TestClient(api.app) as client:
        wait_snapshot(replay_state)
        replay_state.weather.fetched_at = time.time() - 1900
        data = client.get("/api/care-gaps").json()
        assert data["weather_stale"] is True and data["care_gap_count"] is None
        assert all(x["flagged"] is None and x["care_gap"] is None and x["priority"] is not None for x in data["cells"])


def test_missing_care_or_weather_returns_503(replay_state, monkeypatch, tmp_path):
    monkeypatch.setattr(api, "CARE_PATH", tmp_path / "absent.parquet")
    with TestClient(api.app) as client:
        assert client.get("/api/hospitals").status_code == 503
        assert client.get("/api/care-gaps").status_code == 503


def test_missing_model_and_weather_return_503(replay_state, monkeypatch, tmp_path):
    model = tmp_path / "model"
    shutil.copytree(api.MODEL_DIR, model)
    (model / "model.txt").unlink()
    monkeypatch.setattr(api, "MODEL_DIR", model)
    with TestClient(api.app) as client:
        assert client.get("/api/care-gaps").status_code == 503
    monkeypatch.setattr(api, "MODEL_DIR", ROOT / "models/houston")
    replay_state.weather.frame = None
    with TestClient(api.app) as client:
        assert client.get("/api/care-gaps").status_code == 503


def test_startup_rejects_hospital_hash_mismatch(replay_state, monkeypatch, tmp_path):
    copy = tmp_path / "hospitals.parquet"
    shutil.copy2(api.HOSPITALS_PATH, copy)
    with copy.open("ab") as f:
        f.write(b"changed")
    monkeypatch.setattr(api, "HOSPITALS_PATH", copy)
    with pytest.raises(RuntimeError, match="hospital source hash mismatch"):
        with TestClient(api.app):
            pass
