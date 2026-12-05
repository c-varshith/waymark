import json
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient

import api.main as api
from tests.test_websocket import wait_snapshot

ROOT = Path(__file__).resolve().parents[1]


def setup(monkeypatch, enabled):
    monkeypatch.setenv('WAYMARK_NO_WEATHER_REFRESH', '1')
    monkeypatch.setenv('WAYMARK_WEATHER_SOURCE', f'replay_shifted:{ROOT / "summaries/open_meteo_raw_response.json"}')
    monkeypatch.delenv('WAYMARK_MODE', raising=False)
    if enabled:
        monkeypatch.setenv('WAYMARK_DEV', '1')
    else:
        monkeypatch.delenv('WAYMARK_DEV', raising=False)
    state = api.State()
    monkeypatch.setattr(api, 'STATE', state)
    return state


def test_disabled_tick_is_404_even_for_invalid_input(monkeypatch):
    state = setup(monkeypatch, False)
    with TestClient(api.app) as client:
        wait_snapshot(state)
        assert client.post('/api/dev/tick?hours=bad').status_code == 404
        assert client.post('/api/dev/tick').status_code == 404


def test_tick_reuses_scoring_and_publishes(monkeypatch):
    state = setup(monkeypatch, True)
    with TestClient(api.app) as client:
        wait_snapshot(state)
        now = pd.Timestamp.now(tz='UTC').floor('h')
        frame = state.weather.frame.copy()
        frame.loc[frame.hour_utc == now, 'precip'] = 0.0
        frame.loc[frame.hour_utc == now + pd.Timedelta(hours=1), 'precip'] = 20.0
        frame.loc[frame.hour_utc == now + pd.Timedelta(hours=1), 'temp'] += 10.0
        state.weather.frame = frame
        client.portal.call(state.worker.score_once)
        before_id = state.worker.snapshot_id
        expected_frame = frame.copy()
        expected_frame['hour_utc'] -= pd.Timedelta(hours=1)
        expected = state.worker.score_at(now, expected_frame)
        with client.websocket_connect('/ws/risk') as ws:
            initial = ws.receive_json()
            r = client.post('/api/dev/tick')
            assert r.status_code == 200, r.text
            assert r.json()['snapshot_id'] == before_id + 1
            assert r.json()['weather'] == {'source': 'replay_shifted', 'is_live': False}
            for _ in range(5):
                message = ws.receive_json()
                if message.get('snapshot_id') == before_id + 1:
                    break
            assert message['type'] == 'snapshot' and message['snapshot_id'] == before_id + 1
            assert message['scores']['mode'] == 'live'
            assert message['scores']['weather']['source'] == 'replay_shifted'
            assert message['scores']['weather']['is_live'] is False
            assert [x['risk_index'] for x in message['scores']['scores']] == [x['risk_index'] for x in expected['scores']]
            events = client.get('/api/changes').json()['events']
            produced = [e for e in events if e['snapshot_id'] == before_id + 1]
            assert {e['id'] for e in produced} == set(message['changes_summary']['event_ids'])
            if not produced:
                assert message['changes_summary']['newly_flagged'] == 0
                assert message['changes_summary']['cleared'] == 0
        assert client.post('/api/dev/tick?hours=0').status_code == 422
        assert client.post('/api/dev/tick?hours=25').status_code == 422
        assert client.post('/api/dev/tick?hours=no').status_code == 422
        response = client.post('/api/dev/tick?hours=2')
        assert response.status_code == 200 and response.json()['hours'] == 2
        assert state.weather.replay_offset_hours == 3


def test_tick_rejects_live_weather(monkeypatch):
    state = setup(monkeypatch, True)
    with TestClient(api.app) as client:
        wait_snapshot(state)
        state.weather.is_live = True
        assert client.post('/api/dev/tick').status_code == 409


def test_replay_offset_survives_reload(monkeypatch):
    state = setup(monkeypatch, True)
    state.weather.advance_replay(1)
    now = pd.Timestamp.now(tz='UTC').floor('h')
    before = state.weather.frame.loc[state.weather.frame.hour_utc == now, 'temp'].iloc[0]
    state.weather._load_replay()
    assert state.weather.replay_offset_hours == 1
    assert state.weather.frame.loc[state.weather.frame.hour_utc == now, 'temp'].iloc[0] == before
