import pandas as pd
from fastapi.testclient import TestClient
import api.main as api
from api.changes import ChangeFeed
from tests.test_websocket import wait_snapshot
from pathlib import Path


def snap(num, rows):
    return {'snapshot_id': num, 'hour_utc': '2026-01-01T00:00:00Z', 'scores': tuple(rows)}


def test_changes_and_stale():
    care = pd.DataFrame([{'cell': 'a', 'hospital_name': 'H', 'hospital_km': 4.0},
                         {'cell': 'b', 'hospital_name': 'H', 'hospital_km': 1.0}])
    feed = ChangeFeed()
    feed.update(snap(1, [{'cell':'a','risk_index':90,'flagged':False}, {'cell':'b','risk_index':99,'flagged':True}]), care, 3, False)
    feed.update(snap(2, [{'cell':'a','risk_index':96,'flagged':True}, {'cell':'b','risk_index':94,'flagged':False}]), care, 3, False)
    assert {x['kind'] for x in feed.events} == {'newly_flagged', 'cleared', 'care_gap_opened', 'riser'}
    assert feed.summary['flagged_delta'] == 0 and feed.summary['care_gap_delta'] == 1
    assert feed.page(1)[0]['id'] == feed.events[-1]['id']
    assert all(e['id'] > 1 for e in feed.page(50, 1))
    before = len(feed.events)
    feed.update(snap(3, []), care, 3, True)
    assert len(feed.events) == before and feed.previous is None


def test_riser_limit_retention_and_null_reset():
    feed = ChangeFeed()
    care = pd.DataFrame([{'cell': str(i), 'hospital_name': 'H', 'hospital_km': 4.0} for i in range(8)])
    def rows(risk, flag):
        return [{'cell': str(i), 'risk_index': risk + i, 'flagged': flag} for i in range(8)]
    feed.update(snap(1, rows(80, False)), care, 3, False)
    feed.update(snap(2, rows(90, True)), care, 3, False)
    assert sum(e['kind'] == 'riser' for e in feed.events) == 5
    feed.update(snap(3, rows(80, False)), care, 3, False)
    assert sum(e['kind'] == 'care_gap_closed' for e in feed.events) == 8
    before = len(feed.events)
    feed.update(snap(4, [{'cell':'0','risk_index':None,'flagged':False}]), care, 3, False)
    assert len(feed.events) == before and feed.previous is None
    for i in range(5, 35):
        feed.update(snap(i, rows(90 if i % 2 else 80, bool(i % 2))), care, 3, False)
    assert len(feed.events) == 200 and feed.events[0]['id'] > 1


def test_http_etag_changes_and_ws(monkeypatch):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.setenv('WAYMARK_NO_WEATHER_REFRESH', '1')
    monkeypatch.setenv('WAYMARK_WEATHER_SOURCE', f'replay_shifted:{root / "summaries/open_meteo_raw_response.json"}')
    monkeypatch.delenv('WAYMARK_MODE', raising=False)
    state = api.State()
    monkeypatch.setattr(api, 'STATE', state)
    with TestClient(api.app) as client:
        wait_snapshot(state)
        for path in ('/api/scores', '/api/care-gaps'):
            response = client.get(path)
            assert response.status_code == 200
            assert client.get(path, headers={'If-None-Match': response.headers['etag']}).status_code == 304
        assert client.get('/api/changes?since_id=0&limit=5').json() == {'events': []}
        assert 'next_score_utc' in client.get('/api/snapshot/meta').json()
        with client.websocket_connect('/ws/risk') as ws:
            message = ws.receive_json()
            assert message['type'] == 'snapshot' and 'changes_summary' in message
