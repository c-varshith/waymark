import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import api.main as api
from api.scoring_worker import build_features
from common.features import FEATURES
from common.scoring import risk_percentile
from tests.test_websocket import state, wait_snapshot


def test_twenty_live_explanations_match_model_and_worker(state):
    with TestClient(api.app) as client:
        wait_snapshot(state)
        scores = client.get('/api/scores').json()
        selected = np.random.default_rng(42).choice(len(scores['scores']), 20, replace=False)
        for i in selected:
            row = scores['scores'][i]
            result = client.get('/api/explain/' + row['cell'])
            assert result.status_code == 200, result.text
            body = result.json()
            assert body['mode'] == 'live' and body['weather']['is_live'] is False
            assert body['risk_index'] == row['risk_index'] and body['flagged'] == row['flagged']
            assert len(body['contributions']) == 13
            assert [abs(x['contribution']) for x in body['contributions']] == sorted(
                (abs(x['contribution']) for x in body['contributions']), reverse=True)
            assert all('cause' not in p['text'].lower() and 'because' not in p['text'].lower() for p in body['prompts'])
            hour = pd.Timestamp(scores['hour_utc'])
            weather = state.weather.frame[state.weather.frame.hour_utc == hour]
            features = build_features(state.worker.cells, weather,
                pd.DataFrame({'cell': [row['cell']], 'hour_utc': [hour]}))[FEATURES]
            margin = float(state.booster.predict(features, raw_score=True, num_threads=1)[0])
            assert abs(body['baseline'] + sum(c['contribution'] for c in body['contributions']) - margin) < 1e-6
            assert abs(body['raw_score'] - margin) < 1e-6
            transformed = 1 / (1 + np.exp(-margin))
            normal = state.booster.predict(features, num_threads=1)
            assert abs(transformed - normal[0]) < 1e-15
            assert risk_percentile(state.ref, normal)[0] == row['risk_index']
            assert 'probability' not in str(body).lower()


def test_cache_errors_stale_and_snapshot_changes(state, monkeypatch):
    with TestClient(api.app) as client:
        wait_snapshot(state)
        row = client.get('/api/scores').json()['scores'][0]
        path = '/api/explain/' + row['cell']
        assert client.get('/api/explain/unknown').json()['detail'] == 'cell_not_found'
        r = client.get(path + '?at=2026-01-01T00:00:00Z')
        assert r.status_code == 422 and r.json()['detail'] == 'scenario_not_available'
        first = client.get(path)
        assert first.status_code == 200
        def fail(*args, **kwargs):
            pytest.fail('repeat call recomputed contributions')
        monkeypatch.setattr(state.booster, 'predict', fail)
        assert client.get(path).json() == first.json()
        monkeypatch.setattr(state.weather, 'is_stale', lambda: True)
        stale = client.get(path)
        assert stale.status_code == 200 and stale.json()['flagged'] is None
        assert stale.json()['weather']['stale'] is True


def test_fixture_refused(state, monkeypatch):
    monkeypatch.setenv('WAYMARK_MODE', 'fixture')
    with TestClient(api.app) as client:
        cell = api._read_cells().iloc[0]['cell']
        assert client.get('/api/explain/' + cell).status_code == 503
