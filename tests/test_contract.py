import json

import pytest
from fastapi.testclient import TestClient

from api.main import app
from scripts.save_contract import CONTRACT_DIR, capture_contracts

NAMES = ("health", "cells", "scores", "care_gaps", "hospitals", "snapshot_meta",
         "ws_snapshot", "ws_status", "ws_heartbeat", "scenario_profile", "scenario_presets",
         "scenario_scores", "scenario_care_gaps", "action_create", "action_get", "action_list",
         "action_patch", "action_public", "action_error", "model_card")


def key_shape(value):
    if isinstance(value, dict):
        return {k: key_shape(v) for k, v in value.items()}
    if isinstance(value, list):
        return [key_shape(value[0])] if value else []
    return None


@pytest.fixture(scope="module")
def actual():
    return capture_contracts()


@pytest.mark.parametrize("name", NAMES)
def test_saved_contract_key_sets(actual, name):
    saved = json.loads((CONTRACT_DIR / f"{name}.json").read_text())
    assert key_shape(actual[name]) == key_shape(saved)


def test_http_error_shape():
    response = TestClient(app).get("/api/no-such-endpoint")
    assert response.status_code == 404 and set(response.json()) == {"detail"}


def test_explain_contract_key_sets(actual):
    saved = json.loads((CONTRACT_DIR / "explain.json").read_text())
    current = actual["explain"]
    assert set(current) == set(saved)
    assert set(current["weather"]) == set(saved["weather"])
    assert len(saved["contributions"]) == len(current["contributions"]) == 13
    contribution_keys = set(saved["contributions"][0])
    for name in ("contributions", "top_positive", "top_negative"):
        assert all(set(row) == contribution_keys for row in current[name])
    assert all(set(row) == {"feature", "text"} for row in current["prompts"])


def test_scenario_explain_contract_key_sets(actual):
    saved = json.loads((CONTRACT_DIR / "scenario_explain.json").read_text())
    current = actual["scenario_explain"]
    assert set(current) == set(saved)
    assert set(current["weather"]) == set(saved["weather"])
    assert len(current["contributions"]) == len(saved["contributions"]) == 13
    assert all(set(row) == set(saved["contributions"][0]) for row in current["contributions"])


@pytest.mark.parametrize("name", ["report_live", "report_scenario"])
def test_report_contracts(actual, name):
    saved = json.loads((CONTRACT_DIR / f"{name}.json").read_text())
    current = actual[name]
    assert set(current) == set(saved)
    for key in ("centroid", "snapshot", "risk", "care", "drivers"):
        assert set(current[key]) == set(saved[key])
    assert set(current["snapshot"]["weather"]) == set(saved["snapshot"]["weather"])
    expected = (CONTRACT_DIR / f"{name}.md").read_text()
    headings = lambda text: [line for line in text.splitlines() if line.startswith("#")]
    assert headings(actual[name + "_md"]) == headings(expected)
