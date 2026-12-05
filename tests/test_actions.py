import os
import re
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
import api.main as api
from tests.test_websocket import state, wait_snapshot

ROLE = {'X-Demo-Role': 'authority'}
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def db(monkeypatch, tmp_path):
    path = tmp_path / 'actions.db'
    monkeypatch.setenv('WAYMARK_ACTION_DB', str(path))
    return path


def payload(client):
    cell = client.get('/api/cells').json()['features'][0]['properties']['cell']
    return {'cell': cell, 'area_label': 'North district', 'category': 'signage',
            'title': 'Review signs', 'description': 'Review condition', 'owner': 'Team',
            'priority': 'medium', 'due_date': '2027-01-31', 'progress': 0, 'is_demo': False}


def test_action_lifecycle_public_audit_and_score_stability(state, db):
    with TestClient(api.app) as client:
        wait_snapshot(state)
        before = client.get('/api/scores').json()
        data = payload(client)
        assert client.post('/api/actions', json=data).json()['detail'] == 'authority_role_required'
        assert client.get('/api/actions').status_code == 403
        created = client.post('/api/actions', json=data, headers=ROLE)
        assert created.status_code == 201, created.text
        action = created.json()['action']; action_id = action['id']
        assert action['risk_index_at_creation'] == next(r['risk_index'] for r in before['scores'] if r['cell'] == data['cell'])
        assert action['snapshot_hour_utc'] == before['hour_utc']
        assert 'not authentication' in created.json()['notice']
        assert client.get(f'/api/actions/{action_id}', headers=ROLE).json()['action'] == action
        assert len(client.get('/api/actions', headers=ROLE).json()['actions']) == 1
        path = f'/api/actions/{action_id}'
        assert client.patch(path, json={'status':'completed'}, headers=ROLE).json()['detail'] == 'illegal_transition'
        assert client.patch(path, json={'status':'in_progress'}, headers=ROLE).status_code == 200
        assert client.patch(path, json={'status':'completed'}, headers=ROLE).json()['detail'] == 'note_required'
        assert client.patch(path, json={'status':'completed', 'completion_note':'Inspected', 'progress':80}, headers=ROLE).status_code == 200
        after = client.get('/api/scores').json()
        assert after['snapshot_id'] == before['snapshot_id'] and after['scores'] == before['scores']
        assert client.patch(path, json={'status':'verified'}, headers=ROLE).json()['detail'] == 'note_required'
        assert client.patch(path, json={'status':'verified', 'reviewer_note':'Reviewed'}, headers=ROLE).status_code == 200
        assert client.patch(path, json={'status':'in_progress'}, headers=ROLE).json()['detail'] == 'note_required'
        assert client.patch(path, json={'status':'in_progress', 'reopen_reason':'Follow-up'}, headers=ROLE).status_code == 200
        assert client.patch(path, json={'status':'completed', 'exception_reason':'Not applicable'}, headers=ROLE).status_code == 200
        assert client.patch(path, json={'status':'verified', 'reviewer_note':'Reviewed again'}, headers=ROLE).status_code == 200
        public = client.get('/api/public/actions').json()
        row = public['actions'][0]
        assert set(row) == {'id','area_label','category','stage','progress','last_update','is_demo'}
        assert row['id'] == f'WM-{action_id:04d}' and row['stage'] == 'Verified'
        assert not re.search(r'(?i)[0-9a-f]{15}', str(public))
        assert not ({'cell','description','owner','completion_note','reviewer_note','coordinates'} & set(row))
        assert client.get('/api/actions/999999', headers=ROLE).json()['detail'] == 'action_not_found'
        assert client.patch('/api/actions/999999', headers=ROLE, json={'title':'x'}).json()['detail'] == 'action_not_found'
    with sqlite3.connect(db) as con:
        assert con.execute('SELECT COUNT(*) FROM audit WHERE action_id=?', (action_id,)).fetchone()[0] == 7
        assert con.execute('SELECT COUNT(*) FROM action_updates WHERE action_id=?', (action_id,)).fetchone()[0] == 6
        assert con.execute('PRAGMA journal_mode').fetchone()[0] == 'wal'
    with TestClient(api.app) as client:
        assert client.get(path, headers=ROLE).json()['action']['status'] == 'verified'


@pytest.mark.parametrize('field,value', [('title','x'*81), ('description','x'*501), ('progress',101),
 ('progress',-1), ('category','bad'), ('priority','urgent'), ('due_date','tomorrow'),
 ('area_label','Near 89446c06923ffff'), ('area_label','29.7604, -95.3698'),
 ('area_label','29.7604 -95.3698'), ('area_label','29, -95')])
def test_validation_and_public_location_rejection(state, db, field, value):
    with TestClient(api.app) as client:
        data = payload(client); data[field] = value
        assert client.post('/api/actions', json=data, headers=ROLE).status_code == 422
        data = payload(client)
        action = client.post('/api/actions', json=data, headers=ROLE).json()['action']
        assert client.patch(f"/api/actions/{action['id']}", json={field:value}, headers=ROLE).status_code == 422


def test_stale_and_missing_score_store_null(state, db):
    with TestClient(api.app) as client:
        wait_snapshot(state)
        data = payload(client)
        state.weather.fetched_at = time.time() - 1900
        row = client.post('/api/actions', json=data, headers=ROLE).json()['action']
        assert row['risk_index_at_creation'] is None and row['snapshot_hour_utc'] is None
        state.weather.fetched_at = time.time()
        snapshot = dict(state.worker.snapshot)
        snapshot['scores'] = tuple({**dict(r), 'risk_index':None} if r['cell'] == data['cell'] else r for r in snapshot['scores'])
        state.worker.snapshot = snapshot
        row = client.post('/api/actions', json=data, headers=ROLE).json()['action']
        assert row['risk_index_at_creation'] is None and row['snapshot_hour_utc'] is None


def test_audit_failure_rolls_back(state, db):
    with TestClient(api.app) as client:
        row = client.post('/api/actions', json=payload(client), headers=ROLE).json()['action']
        with sqlite3.connect(db) as con:
            con.execute("CREATE TRIGGER reject_audit BEFORE INSERT ON audit BEGIN SELECT RAISE(ABORT,'no audit'); END")
        with pytest.raises(sqlite3.IntegrityError):
            client.patch(f"/api/actions/{row['id']}", json={'title':'Changed'}, headers=ROLE)
        with sqlite3.connect(db) as con:
            assert con.execute('SELECT title FROM actions WHERE id=?', (row['id'],)).fetchone()[0] == row['title']
            assert con.execute('SELECT COUNT(*) FROM action_updates').fetchone()[0] == 0


def test_seed_reset_preserves_real_actions(state, db):
    with TestClient(api.app) as client:
        real = client.post('/api/actions', json=payload(client), headers=ROLE).json()['action']
    for _ in range(2):
        run = subprocess.run([sys.executable, 'scripts/seed_demo.py', '--reset'], cwd=ROOT,
                             env=os.environ.copy(), text=True, capture_output=True, check=True)
        assert 'Demo actions created: 5' in run.stdout
    with sqlite3.connect(db) as con:
        assert con.execute('SELECT COUNT(*) FROM actions WHERE is_demo=0 AND id=?', (real['id'],)).fetchone()[0] == 1
        assert con.execute('SELECT COUNT(*) FROM actions WHERE is_demo=1').fetchone()[0] == 5
        assert {r[0] for r in con.execute('SELECT status FROM actions WHERE is_demo=1')} == {'open','in_progress','completed','verified'}
