import copy
import numpy as np
import pytest
from fastapi.testclient import TestClient
from tests.test_websocket import state, wait_snapshot
import api.main as api


def test_scenario_profile_presets_and_isolation(state):
    with TestClient(api.app) as client:
        wait_snapshot(state)
        before = client.get('/api/scores').json()
        snapshot = state.worker.snapshot
        feed = copy.deepcopy(list(state.worker.feed.events))
        requests = state.weather.request_count
        response = client.get('/api/scenario/profile')
        assert response.status_code == 200, response.text
        profile = response.json()
        assert profile['replay_date_local'] == '2026-12-04'
        rows = profile['hours']
        assert len(rows) == 24 and {r['hour_local'] for r in rows} == set(range(24))
        assert profile['weather']['source'] == 'scenario_replay'
        assert profile['weather']['is_live'] is False
        presets = client.get('/api/scenario/presets').json()['presets']
        assert [p['id'] for p in presets] == ['quietest', 'morning_rush', 'midday', 'evening_rush', 'late_night', 'peak_flagged']
        assert presets[0]['flagged_count'] == min(x['flagged_count'] for x in rows)
        assert presets[-1]['flagged_count'] == max(x['flagged_count'] for x in rows)
        assert [p['hour_local'] for p in presets[1:5]] == [8, 12, 17, 23]
        for p in (presets[0], presets[-1]):
            tied = [r for r in rows if r['flagged_count'] == p['flagged_count']]
            assert p['care_gap_count'] == max(r['care_gap_count'] for r in tied)
        hour = rows[8]['hour_utc']
        data = client.get('/api/scores', params={'at': hour}).json()
        gaps = client.get('/api/care-gaps', params={'at': hour}).json()
        explanation = client.get('/api/explain/' + data['scores'][0]['cell'], params={'at': hour}).json()
        assert data['mode'] == gaps['mode'] == explanation['mode'] == 'scenario'
        assert data['snapshot_id'] is None and gaps['snapshot_id'] is None
        assert data['scenario_hour_utc'] == gaps['scenario_hour_utc'] == hour
        assert all(x['weather']['source'] == 'scenario_replay' and x['weather']['is_live'] is False
                   and x['weather']['stale'] is False and x['weather']['age_seconds'] is None
                   for x in (data, gaps, explanation))
        assert explanation['risk_index'] == data['scores'][0]['risk_index']
        assert explanation['flagged'] == data['scores'][0]['flagged']
        direct = state.worker.score_at(api.pd.Timestamp(hour), state.scenario.frame)
        assert [dict(row) for row in direct['scores']] == data['scores']
        assert gaps['care_gap_count'] == rows[8]['care_gap_count']
        assert state.worker.snapshot is snapshot
        assert list(state.worker.feed.events) == feed
        assert state.weather.request_count == requests
        after = client.get('/api/scores').json()
        assert after['snapshot_id'] == before['snapshot_id']
        assert after['scores'] == before['scores']
        assert after['weather']['fetched_at_utc'] == before['weather']['fetched_at_utc']
        assert before['weather']['source'] == 'replay_shifted' and before['weather']['is_live'] is False
        assert api._snapshot_message()['scores']['mode'] == 'live'


@pytest.mark.parametrize('path', ['/api/scores', '/api/care-gaps', '/api/explain/89446c06923ffff'])
def test_scenario_timestamp_errors_and_flooring(state, path):
    with TestClient(api.app) as client:
        wait_snapshot(state)
        r = client.get(path, params={'at': 'not-a-date'})
        assert r.status_code == 422 and r.json()['detail'] == 'bad_timestamp'
        r = client.get(path, params={'at': '2020-01-01T00:00:00Z'})
        assert r.status_code == 422 and r.json()['detail'] == 'hour_not_available'
        hour = min(api._scenario().hours)
        r = client.get(path, params={'at': (hour + api.pd.Timedelta(minutes=43)).isoformat()})
        assert r.status_code == 200
        assert r.json()['mode'] == 'scenario'
