import hashlib
import json
import shutil

import pytest
from fastapi.testclient import TestClient
import api.main as api
import api.hosting as hosting
import api.scenario as scenario
from tests.test_websocket import state, wait_snapshot


def test_model_card_and_recorded_facts(state):
    with TestClient(api.app) as client:
        wait_snapshot(state)
        response = client.get('/api/model/card')
        assert response.status_code == 200
        card = response.json()
        assert card['model_type'] == 'LightGBM' and card['model_version'] == state.manifest['sha256']['model.txt'][:8]
        assert len(card['features']) == 13 and card['cell_count'] == 846 and card['threshold'] == 95
        assert card['test_results']['scorers']['Full model'] == {'pr_auc': 0.002272, 'roc_auc': 0.753343, 'top_5_capture': 0.237843, 'top_10_capture': 0.388259}
        assert card['care']['hospitals_used'] == 28 and card['care']['hospital_table_rows'] == 29
        assert card['care']['d75_km'] == 3.563 and card['care']['maximum_distance_km'] == 5.3
        assert [x['distance_m'] for x in card['care']['close_pairs']] == [87.5, 86.6]
        manual = card['care']['manual_hospital']
        assert manual['osm_id'] == 'manual_texas_childrens_tmc' and manual['emergency'] == 'yes'
        assert manual['lat'] == 29.708001 and manual['lon'] == -95.401458
        assert card['replay_date_local'] == '2026-12-04'
        assert len(card['data_sources']) == 4 and len(card['limits']) == 7
        assert 'not authentication' in card['demo_role_notice']


def test_pinned_fixture_hash_and_missing_day_refuse_startup(state, monkeypatch, tmp_path):
    fixture = scenario.REPLAY_PATH
    manifest = json.loads((scenario.ROOT / 'data_manifest.json').read_text())
    assert hashlib.sha256(fixture.read_bytes()).hexdigest() == manifest['datasets']['weather']['scenario_replay_fixture']['sha256']
    invalid = tmp_path / 'missing-day.json'
    obj = json.loads(fixture.read_text())
    keep = [i for i, hour in enumerate(obj['hourly']['time']) if not hour.startswith('2026-12-04')]
    for key, values in obj['hourly'].items():
        obj['hourly'][key] = [values[i] for i in keep]
    invalid.write_text(json.dumps(obj))
    monkeypatch.setattr(scenario, 'REPLAY_PATH', invalid)
    with pytest.raises(RuntimeError, match='pinned scenario day missing or incomplete'):
        with TestClient(api.app):
            pass
    tampered = tmp_path / 'tampered.json'
    changed = json.loads(fixture.read_text())
    changed['hourly']['temperature_2m'][0] += 0.1
    tampered.write_text(json.dumps(changed))
    monkeypatch.setattr(scenario, 'REPLAY_PATH', tampered)
    with pytest.raises(RuntimeError, match='pinned scenario fixture hash mismatch'):
        with TestClient(api.app):
            pass
    monkeypatch.setattr(scenario, 'REPLAY_PATH', tmp_path / 'not-found.json')
    with pytest.raises(RuntimeError, match='pinned scenario weather unavailable'):
        with TestClient(api.app):
            pass


def test_hosting_with_stub_and_reserved_routes(state, monkeypatch, tmp_path):
    stub = tmp_path / 'dist'
    stub.mkdir()
    (stub / 'index.html').write_text('<html>temporary stub</html>')
    (stub / 'app.js').write_text('/* stub */')
    monkeypatch.setattr(hosting, 'STATIC_DIR', stub)
    with TestClient(api.app) as client:
        wait_snapshot(state)
        assert 'temporary stub' in client.get('/').text
        assert 'temporary stub' in client.get('/inspect/cell').text
        assert 'stub' in client.get('/app.js').text
        assert client.get('/missing.js').status_code == 404
        assert client.get('/api/no-such-endpoint').status_code == 404
        assert client.get('/api/model/card').status_code == 200
        with client.websocket_connect('/ws/risk', headers={'origin': 'http://127.0.0.1:8000'}) as ws:
            assert ws.receive_json()['type'] == 'snapshot'
    monkeypatch.setattr(hosting, 'STATIC_DIR', tmp_path / 'missing')
    with TestClient(api.app) as client:
        assert client.get('/').json()['detail'] == 'Frontend is not built.'
