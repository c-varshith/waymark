"""Demo action ledger; the role switch is not authentication."""
from __future__ import annotations

import json
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from common.config import ROOT

router = APIRouter()
NOTICE = 'Demo role switch only; not authentication.'
Category = Literal['signage', 'lighting', 'road_surface', 'junction_review', 'drainage', 'speed_management', 'other']
Priority = Literal['low', 'medium', 'high']
Status = Literal['open', 'in_progress', 'completed', 'verified']
CELL_ID = re.compile(r'(?i)[0-9a-f]{15}')
COORDS = re.compile(r'(?<![\d.])[+-]?\d{1,3}(?:\.\d+)?(?:\s*[,;/]\s*|\s+)[+-]?\d{1,3}(?:\.\d+)?(?![\d.])')


def _area(value):
    if value is not None and (CELL_ID.search(value) or COORDS.search(value)):
        raise ValueError('area label cannot contain a cell identifier or coordinates')
    return value


class ActionCreate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    cell: str
    area_label: str = Field(min_length=1, max_length=120)
    category: Category
    title: str = Field(min_length=1, max_length=80)
    description: str = Field(default='', max_length=500)
    owner: str | None = None
    priority: Priority = 'medium'
    due_date: date | None = None
    progress: int = Field(default=0, ge=0, le=100, strict=True)
    is_demo: bool = False
    _check_area = field_validator('area_label')(_area)


class ActionPatch(BaseModel):
    model_config = ConfigDict(extra='forbid')
    area_label: str | None = Field(default=None, min_length=1, max_length=120)
    category: Category | None = None
    title: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    owner: str | None = None
    priority: Priority | None = None
    due_date: date | None = None
    progress: int | None = Field(default=None, ge=0, le=100, strict=True)
    status: Status | None = None
    completion_note: str | None = None
    exception_reason: str | None = None
    reviewer_note: str | None = None
    reopen_reason: str | None = None
    _check_area = field_validator('area_label')(_area)


def db_path():
    return Path(os.environ.get('WAYMARK_ACTION_DB', str(ROOT / 'data/app/waymark.db')))


def connect():
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    db.execute('PRAGMA journal_mode=WAL')
    db.executescript('''
    CREATE TABLE IF NOT EXISTS actions (
      id INTEGER PRIMARY KEY AUTOINCREMENT, cell TEXT NOT NULL, area_label TEXT NOT NULL,
      category TEXT NOT NULL, title TEXT NOT NULL, description TEXT NOT NULL,
      owner TEXT, priority TEXT NOT NULL, due_date TEXT, status TEXT NOT NULL,
      progress INTEGER NOT NULL, completion_note TEXT, exception_reason TEXT, reviewer_note TEXT,
      risk_index_at_creation REAL, snapshot_hour_utc TEXT, is_demo INTEGER NOT NULL,
      created_at TEXT NOT NULL, updated_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS action_updates (
      id INTEGER PRIMARY KEY AUTOINCREMENT, action_id INTEGER NOT NULL REFERENCES actions(id) ON DELETE CASCADE,
      changes TEXT NOT NULL, created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS audit (
      id INTEGER PRIMARY KEY AUTOINCREMENT, action_id INTEGER NOT NULL REFERENCES actions(id) ON DELETE CASCADE,
      event TEXT NOT NULL, created_at TEXT NOT NULL
    );
    ''')
    return db


@contextmanager
def database():
    db = connect()
    try:
        with db:
            yield db
    finally:
        db.close()


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def serial(row):
    obj = dict(row)
    obj['is_demo'] = bool(obj['is_demo'])
    return obj


def authority(x_demo_role: str | None = Header(default=None)):
    if x_demo_role != 'authority':
        raise HTTPException(403, detail='authority_role_required')


def _live_context(cell):
    import api.main as api
    worker = api.STATE.worker
    if os.environ.get('WAYMARK_MODE') == 'fixture' or not worker or not worker.snapshot or api.STATE.weather.is_stale():
        return None, None
    snapshot = worker.snapshot
    hour = snapshot['hour_utc']
    if hour != api.pd.Timestamp.now(tz='UTC').floor('h').isoformat():
        return None, None
    score = next((row['risk_index'] for row in snapshot['scores'] if row['cell'] == cell), None)
    return (None, None) if score is None or api.pd.isna(score) else (float(score), hour)


@router.post('/api/actions', dependencies=[Depends(authority)], status_code=201)
def create_action(data: ActionCreate):
    import api.main as api
    if data.cell not in set(api._read_cells()['cell']):
        raise HTTPException(404, detail='cell_not_found')
    score, hour = _live_context(data.cell)
    now = timestamp()
    values = data.model_dump(mode='json')
    with database() as db:
        cursor = db.execute('''INSERT INTO actions
          (cell,area_label,category,title,description,owner,priority,due_date,status,progress,
           risk_index_at_creation,snapshot_hour_utc,is_demo,created_at,updated_at)
          VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
          (values['cell'], values['area_label'], values['category'], values['title'], values['description'],
           values['owner'], values['priority'], values['due_date'], 'open', values['progress'],
           score, hour, int(values['is_demo']), now, now))
        action_id = cursor.lastrowid
        db.execute('INSERT INTO audit(action_id,event,created_at) VALUES (?,?,?)', (action_id, 'created', now))
        row = db.execute('SELECT * FROM actions WHERE id=?', (action_id,)).fetchone()
    return {'action': serial(row), 'notice': NOTICE}


@router.get('/api/actions', dependencies=[Depends(authority)])
def list_actions():
    with database() as db:
        rows = db.execute('SELECT * FROM actions ORDER BY id DESC').fetchall()
    return {'actions': [serial(row) for row in rows], 'notice': NOTICE}


def _fetch(db, action_id):
    row = db.execute('SELECT * FROM actions WHERE id=?', (action_id,)).fetchone()
    if row is None:
        raise HTTPException(404, detail='action_not_found')
    return row


@router.get('/api/actions/{action_id}', dependencies=[Depends(authority)])
def get_action(action_id: int):
    with database() as db:
        row = _fetch(db, action_id)
    return {'action': serial(row), 'notice': NOTICE}


@router.patch('/api/actions/{action_id}', dependencies=[Depends(authority)])
def patch_action(action_id: int, data: ActionPatch):
    changes = data.model_dump(exclude_unset=True, mode='json')
    required = {'area_label','category','title','description','priority','progress','status'}
    if any(k in changes and changes[k] is None for k in required):
        raise HTTPException(422, detail='null_not_allowed')
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        old = dict(_fetch(db, action_id))
        new_status = changes.get('status', old['status'])
        if new_status != old['status']:
            allowed = {'open': {'in_progress'}, 'in_progress': {'completed'},
                       'completed': {'verified', 'in_progress'}, 'verified': {'in_progress'}}
            if new_status not in allowed[old['status']]:
                raise HTTPException(409, detail='illegal_transition')
            nonempty = lambda v: isinstance(v, str) and bool(v.strip())
            if new_status == 'completed' and not (nonempty(changes.get('completion_note')) or nonempty(changes.get('exception_reason'))):
                raise HTTPException(422, detail='note_required')
            if new_status == 'verified' and not nonempty(changes.get('reviewer_note')):
                raise HTTPException(422, detail='note_required')
            if new_status == 'in_progress' and old['status'] in ('completed', 'verified') and not nonempty(changes.get('reopen_reason')):
                raise HTTPException(422, detail='note_required')
        if not changes:
            return {'action': serial(old), 'notice': NOTICE}
        now = timestamp()
        fields = {k: v for k, v in changes.items() if k != 'reopen_reason'}
        fields['updated_at'] = now
        # Column names are a fixed whitelist from ActionPatch, never user-supplied SQL.
        assignments = ','.join(f'{key}=?' for key in fields)
        db.execute(f'UPDATE actions SET {assignments} WHERE id=?', (*fields.values(), action_id))
        db.execute('INSERT INTO action_updates(action_id,changes,created_at) VALUES (?,?,?)',
                   (action_id, json.dumps(changes, sort_keys=True), now))
        db.execute('INSERT INTO audit(action_id,event,created_at) VALUES (?,?,?)', (action_id, 'updated', now))
        row = _fetch(db, action_id)
    return {'action': serial(row), 'notice': NOTICE}


@router.get('/api/public/actions')
def public_actions():
    labels = {'open': 'Open', 'in_progress': 'In progress', 'completed': 'Completed', 'verified': 'Verified'}
    with database() as db:
        rows = db.execute('SELECT id,area_label,category,status,progress,updated_at,is_demo FROM actions ORDER BY id DESC').fetchall()
    return {'actions': [{'id': f"WM-{row['id']:04d}", 'area_label': row['area_label'],
                         'category': row['category'], 'stage': labels[row['status']],
                         'progress': row['progress'], 'last_update': row['updated_at'][:10],
                         'is_demo': bool(row['is_demo'])} for row in rows]}
