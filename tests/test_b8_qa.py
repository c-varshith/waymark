import time
from fastapi.testclient import TestClient
import api.main as api
from tests.test_websocket import state, wait_snapshot
from tests.test_actions import ROLE, payload


def test_stale_surfaces_have_no_current_flags(state):
    with TestClient(api.app) as client:
        wait_snapshot(state)
        live = client.get('/api/scores').json()
        cell = live['scores'][0]['cell']
        before = client.get('/api/changes').json()['events']
        state.weather.fetched_at = time.time() - 1900
        scores = client.get('/api/scores').json()
        care = client.get('/api/care-gaps').json()
        explanation = client.get('/api/explain/' + cell).json()
        report = client.get('/api/report/' + cell).json()
        assert all(r['flagged'] is None for r in scores['scores'])
        assert scores['flagged_count'] is None
        assert all(r['flagged'] is None and r['care_gap'] is None for r in care['cells'])
        assert care['care_gap_count'] is None
        assert explanation['flagged'] is None
        assert report['risk']['flagged'] is None and report['care']['care_gap'] is None
        with client.websocket_connect('/ws/risk') as ws:
            status = ws.receive_json()
            assert status['type'] == 'status' and status['state'] == 'degraded' and 'scores' not in status
        client.portal.call(state.worker.score_once)
        after = client.get('/api/changes').json()['events']
        assert after == before and all('flagged' not in event for event in after)


def test_restart_preserves_actions_and_clears_change_feed(state, monkeypatch, tmp_path):
    monkeypatch.setenv('WAYMARK_ACTION_DB', str(tmp_path / 'actions.db'))
    with TestClient(api.app) as client:
        wait_snapshot(state)
        created = client.post('/api/actions', json=payload(client), headers=ROLE).json()['action']
        state.worker.feed.events.append({'id': 1, 'kind': 'newly_flagged'})
        assert len(client.get('/api/changes').json()['events']) == 1
    new_state = api.State()
    monkeypatch.setattr(api, 'STATE', new_state)
    with TestClient(api.app) as client:
        wait_snapshot(new_state)
        assert client.get(f"/api/actions/{created['id']}", headers=ROLE).json()['action'] == created
        assert any(row['id'] == f"WM-{created['id']:04d}" for row in client.get('/api/public/actions').json()['actions'])
        assert client.get('/api/changes').json()['events'] == []
