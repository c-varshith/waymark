"""WAYMARK Houston API. Run: python -m api.main (binds 127.0.0.1:8000 only).

Fixture scores are available only with WAYMARK_MODE=fixture.
Startup refuses to run on an artifact hash or feature mismatch (load_artifacts raises RuntimeError and
is deliberately not caught). Missing files do not stop startup; the affected endpoints return 503.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager

import h3
import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect, Request
from fastapi.responses import JSONResponse, PlainTextResponse, Response

from api.weather import ATTRIBUTION as WEATHER_ATTRIBUTION, CACHE_PATH, WeatherClient
from api.scoring_worker import ScoringWorker, build_features
from api.scenario import REPLAY_DATE_LOCAL, SCENARIO_WEATHER, Scenario, load_pinned_weather
from api.model_card import card as build_model_card
from api.hosting import SiteFiles
from api.prompts import LABELS, PROMPTS
from api.limits import LIMITS
from api.report import render_markdown
from api.actions import router as actions_router
from common.features import FEATURES
from api.ws_hub import SnapshotHub
from common.config import PROCESSED, ROOT, load_region
from common.scoring import load_artifacts, sha256, risk_percentile
from common.care import care_gap, priority

log = logging.getLogger("waymark.api")
MODEL_DIR = ROOT / "models" / "houston"
CELLS_PATH = PROCESSED / "cells_train.parquet"
HOSPITALS_PATH = PROCESSED / "hospitals_houston.parquet"
CARE_PATH = PROCESSED / "care_cells.parquet"
CARE_PARAMS_PATH = PROCESSED / "care_params.json"
EXCLUSIONS_PATH = ROOT / "config" / "hospital_exclusions.json"
CARE_NOTE = "Planning view - not dispatch. Straight-line distances."
OSM_ATTRIBUTION = "Road and hospital data \u00a9 OpenStreetMap contributors (ODbL 1.0)"
ATTRIBUTIONS = [WEATHER_ATTRIBUTION, OSM_ATTRIBUTION]
CELL_COLS = ["cell", "road_km", "major_road_km", "junction_count", "lat", "lon"]
FIXTURE_SEED = 42


class State:
    def __init__(self):
        self.booster = self.ref = self.schema = self.manifest = None
        self.threshold: float | None = None
        self.artifact_error: str | None = None
        self.cells_geojson: dict | None = None
        self.weather = WeatherClient(cache_path=CACHE_PATH, source=os.environ.get("WAYMARK_WEATHER_SOURCE", "live"))
        self.worker = None
        self.budget = None
        self.hospitals = self.care_cells = self.care_params = None
        self.care_error = None
        self.hub = SnapshotHub()
        self.explain_cache = {}
        self.scenario = None


STATE = State()


def _load_model() -> None:
    try:
        STATE.booster, STATE.ref, STATE.schema, STATE.manifest = load_artifacts(MODEL_DIR)
        threshold_data = json.loads((MODEL_DIR / "threshold.json").read_text())
        STATE.threshold = float(threshold_data["threshold"])
        STATE.budget = threshold_data.get("alert_cells_per_hour_max", 50)
        log.warning("threshold.json sha256=%s", sha256(MODEL_DIR / "threshold.json"))
        STATE.artifact_error = None
    except FileNotFoundError as e:   # missing file: start, serve 503. RuntimeError (mismatch) propagates.
        STATE.booster = STATE.ref = STATE.schema = STATE.manifest = STATE.threshold = None
        STATE.artifact_error = f"missing artifact: {e}"
        log.error(STATE.artifact_error)


def _load_care() -> None:
    STATE.hospitals = STATE.care_cells = STATE.care_params = None
    try:
        params = json.loads(CARE_PARAMS_PATH.read_text())
        if sha256(HOSPITALS_PATH) != params["hospitals_sha256"]:
            raise RuntimeError("hospital source hash mismatch")
        exclusions = json.loads(EXCLUSIONS_PATH.read_text())
        if exclusions != params["exclusions"]:
            raise RuntimeError("hospital exclusions differ from fixed care parameters")
        hospitals = pd.read_parquet(HOSPITALS_PATH)
        hospitals = hospitals[~hospitals.osm_id.isin([x["osm_id"] for x in exclusions])].copy()
        cells = pd.read_parquet(CARE_PATH)
        if len(hospitals) != params["n_hospitals_used"] or not cells.cell.is_unique:
            raise RuntimeError("care data do not match fixed parameters")
        if set(cells.cell) != set(_read_cells().cell):
            raise RuntimeError("care cells differ from scoring cells")
        STATE.hospitals, STATE.care_cells, STATE.care_params = hospitals, cells, params
        STATE.care_error = None
        log.warning("care hospitals used: %d", len(hospitals))
    except FileNotFoundError as e:
        STATE.care_error = f"care data missing: {e}"
        log.error(STATE.care_error)


@asynccontextmanager
async def lifespan(app: FastAPI):
    load_pinned_weather()
    _load_model()
    _load_care()
    tasks = []
    if os.environ.get("WAYMARK_NO_WEATHER_REFRESH") != "1":
        tasks.append(asyncio.create_task(STATE.weather.run_forever()))
    if STATE.booster is not None and os.environ.get("WAYMARK_MODE") != "fixture":
        STATE.worker = ScoringWorker(STATE.booster, STATE.ref, STATE.schema, STATE.manifest,
                                     STATE.threshold, STATE.budget, _read_cells(), STATE.weather,
                                     on_snapshot=_publish_snapshot, care_cells=STATE.care_cells,
                                     d75=STATE.care_params['d75_km'] if STATE.care_params else None)
        tasks.append(asyncio.create_task(STATE.worker.run_forever()))
    tasks.append(asyncio.create_task(_watch_status()))
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


app = FastAPI(title="WAYMARK Houston API", version="7a", lifespan=lifespan)
app.include_router(actions_router)


def _need_model() -> None:
    if STATE.booster is None or STATE.ref is None or STATE.threshold is None:
        raise HTTPException(503, detail=f"model not available: {STATE.artifact_error or 'not loaded'}")


def _need_weather() -> None:
    if not STATE.weather.available():
        raise HTTPException(503, detail="weather not available yet (no successful Open-Meteo fetch)")
    now = pd.Timestamp.now(tz="UTC").floor("h")
    if now not in set(STATE.weather.frame["hour_utc"]):
        raise HTTPException(503, detail="weather data does not cover the current hour")


def _read_cells() -> pd.DataFrame:
    if not CELLS_PATH.exists():
        raise HTTPException(503, detail=f"cell table not found: {CELLS_PATH.relative_to(ROOT)}")
    df = pd.read_parquet(CELLS_PATH)
    missing = set(CELL_COLS) - set(df.columns)
    if missing or not df["cell"].is_unique:
        raise HTTPException(503, detail=f"cell table invalid (missing={sorted(missing)})")
    return df[CELL_COLS]


def _cells_geojson() -> dict:
    if STATE.cells_geojson is None:
        feats = []
        for row in _read_cells().itertuples(index=False):
            ring = [[lng, lat] for lat, lng in h3.cell_to_boundary(row.cell)]
            ring.append(ring[0])
            feats.append({
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [ring]},
                "properties": {"cell": row.cell, "road_km": row.road_km, "major_road_km": row.major_road_km,
                               "junction_count": int(row.junction_count), "lat": row.lat, "lon": row.lon},
            })
        STATE.cells_geojson = {"type": "FeatureCollection", "features": feats}
    return STATE.cells_geojson


@app.get("/api/health")
def health():
    w = STATE.weather.status()
    worker_ready = STATE.worker is not None and STATE.worker.snapshot is not None and STATE.worker.last_error is None
    ok = STATE.booster is not None and w["available"] and not w["stale"] and CELLS_PATH.exists() and worker_ready
    return {
        "status": "ok" if ok else "degraded",
        "mode": "fixture" if os.environ.get("WAYMARK_MODE") == "fixture" else "live",
        "region": "houston",
        "tz": load_region("houston")["tz"],
        "model_loaded": STATE.booster is not None,
        "artifact_error": STATE.artifact_error,
        "cells_available": CELLS_PATH.exists(),
        "weather": w,
        "last_scored_at_utc": STATE.worker.snapshot["scored_at_utc"] if STATE.worker and STATE.worker.snapshot else None,
        "worker_last_error": STATE.worker.last_error if STATE.worker else None,
        "attributions": ATTRIBUTIONS,
    }


@app.get("/api/cells")
def cells():
    return _cells_geojson()


def scores():
    """Live relative indices, or explicitly enabled fixture data."""
    _need_model()
    _need_weather()
    if os.environ.get("WAYMARK_MODE") != "fixture":
        worker = STATE.worker
        snapshot = worker.snapshot if worker else None
        if snapshot is None or snapshot["hour_utc"] != pd.Timestamp.now(tz="UTC").floor("h").isoformat():
            raise HTTPException(503, detail="no score snapshot for the current hour")
        weather = STATE.weather.status()
        stale = weather["stale"]
        return {"mode": "live", "region": "houston", "hour_utc": snapshot["hour_utc"],
                "snapshot_id": snapshot["snapshot_id"],
                "scored_at_utc": snapshot["scored_at_utc"], "threshold": snapshot["threshold"],
                "flagged_count": None if stale else snapshot["flagged_count"],
                "weather": {"stale": stale, "age_seconds": weather["age_seconds"],
                            "fetched_at_utc": weather["fetched_at_utc"],
                            "source": weather["source"], "is_live": weather["is_live"],
                            "out_of_range": list(snapshot["weather_out_of_range"])},
                "model": {"git_commit": STATE.manifest["git_commit"], "sha256": STATE.manifest["sha256"]},
                "attributions": ATTRIBUTIONS,
                "scores": [{**dict(score), "flagged": None if stale else score["flagged"]}
                           for score in snapshot["scores"]]}
    df = _read_cells().sort_values("cell")
    rng = np.random.default_rng(FIXTURE_SEED)
    risk = np.round(rng.uniform(0, 100, len(df)), 1)
    hour = pd.Timestamp.now(tz="UTC").floor("h")
    w = STATE.weather.status()
    return {
        "mode": "fixture",
        "snapshot_id": None,
        "note": "Fixture data. Values are seeded random numbers, not model predictions.",
        "region": "houston",
        "hour_utc": hour.isoformat(),
        "threshold": STATE.threshold,
        "weather_stale": w["stale"],
        "attributions": ATTRIBUTIONS,
        "scores": [{"cell": c, "risk_index": float(r), "flagged": bool(r >= STATE.threshold)}
                   for c, r in zip(df["cell"], risk)],
    }


def _need_care():
    if STATE.hospitals is None or STATE.care_cells is None or STATE.care_params is None:
        raise HTTPException(503, detail=STATE.care_error or "care data unavailable")
    if not all(p.is_file() for p in (HOSPITALS_PATH, CARE_PATH, CARE_PARAMS_PATH, EXCLUSIONS_PATH)):
        raise HTTPException(503, detail="care data missing")


@app.get("/api/hospitals")
def hospitals():
    _need_care()
    items = [{"id": str(row.osm_id), "name": str(row.name), "lat": float(row.lat), "lon": float(row.lon),
              "emergency": str(row.emergency), "emergency_capability": "unverified"}
             for row in STATE.hospitals.itertuples(index=False)]
    return {"hospitals": items, "count": len(items), "osm_snapshot_utc": STATE.care_params["osm_snapshot_utc"],
            "note": CARE_NOTE, "attributions": [OSM_ATTRIBUTION]}


def care_gaps():
    _need_care()
    return _care_from_scores(scores())


def _conditional(payload, request):
    snapshot_id = payload.get('snapshot_id')
    if snapshot_id is None:
        return JSONResponse(payload)
    etag = f'"{snapshot_id}"'
    stale = payload.get('weather', {}).get('stale', False)
    if not stale and request.headers.get('if-none-match') in (etag, str(snapshot_id)):
        return Response(status_code=304, headers={'ETag': etag})
    return JSONResponse(payload, headers={'ETag': etag})


def _scenario():
    _need_model()
    if STATE.scenario is None:
        STATE.scenario = Scenario(STATE.booster, STATE.ref, STATE.schema, STATE.manifest,
                                  STATE.threshold, STATE.budget, _read_cells())
    return STATE.scenario


def _scenario_scores(at):
    scenario = _scenario()
    return scenario.scores(scenario.parse_hour(at), ATTRIBUTIONS)


@app.get('/api/model/card')
def model_card():
    _need_model()
    return build_model_card(STATE)


@app.get('/api/scenario/profile')
def scenario_profile():
    _need_care()
    scenario = _scenario()
    rows = []
    for hour in sorted(scenario.hours):
        data = scenario.scores(hour, ATTRIBUTIONS)
        care = _care_from_scores(data)
        local = hour.tz_convert(scenario.tz)
        rows.append({'hour_utc': hour.isoformat(), 'hour_local': local.hour,
                     'local_label': local.strftime('%Y-%m-%d %H:%M %Z'),
                     'flagged_count': data['flagged_count'], 'care_gap_count': care['care_gap_count'],
                     'max_risk': max(row['risk_index'] for row in data['scores'])})
    return {'mode': 'scenario', 'replay_date_local': REPLAY_DATE_LOCAL,
            'weather': dict(SCENARIO_WEATHER), 'hours': rows}


@app.get('/api/scenario/presets')
def scenario_presets():
    profile = scenario_profile()
    rows = profile['hours']
    quiet = min(rows, key=lambda row: (row['flagged_count'], -row['care_gap_count'], row['hour_utc']))
    peak = min(rows, key=lambda row: (-row['flagged_count'], -row['care_gap_count'], row['hour_utc']))
    picks = [('quietest', quiet), ('morning_rush', next(r for r in rows if r['hour_local'] == 8)),
             ('midday', next(r for r in rows if r['hour_local'] == 12)),
             ('evening_rush', next(r for r in rows if r['hour_local'] == 17)),
             ('late_night', next(r for r in rows if r['hour_local'] == 23)), ('peak_flagged', peak)]
    return {'mode': 'scenario', 'weather': profile['weather'],
            'presets': [{'id': name, **row} for name, row in picks]}


@app.get('/api/scores')
def scores_endpoint(request: Request):
    at = request.query_params.get('at')
    return _conditional(_scenario_scores(at) if at is not None else scores(), request)


@app.get('/api/care-gaps')
def care_gaps_endpoint(request: Request):
    at = request.query_params.get('at')
    if at is None:
        return _conditional(care_gaps(), request)
    _need_care()
    data = _scenario_scores(at)
    return _conditional({**_care_from_scores(data), 'scenario_hour_utc': data['hour_utc']}, request)


@app.get('/api/explain/{cell}')
def explain(cell: str, request: Request):
    at = request.query_params.get('at')
    if cell not in set(_read_cells()['cell']):
        raise HTTPException(404, detail='cell_not_found')
    data = _scenario_scores(at) if at is not None else scores()
    if data['mode'] not in ('live', 'scenario'):
        raise HTTPException(503, detail='live snapshot unavailable')
    snapshot = STATE.worker.snapshot if data['mode'] == 'live' else None
    if data['mode'] == 'live' and (snapshot is None or snapshot['snapshot_id'] != data['snapshot_id']):
        raise HTTPException(503, detail='snapshot changed; retry')
    entry = next(row for row in data['scores'] if row['cell'] == cell)
    hour = pd.Timestamp(data['hour_utc'])
    scenario = _scenario() if data['mode'] == 'scenario' else None
    weather = scenario.frame if scenario else STATE.weather.frame
    selected = weather[weather.hour_utc == hour].copy()
    if len(selected) != 1:
        raise HTTPException(503, detail='snapshot weather unavailable')
    keys = pd.DataFrame({'cell': [cell], 'hour_utc': [hour]})
    cells = scenario.inputs.cells if scenario else STATE.worker.cells
    frame = build_features(cells, selected, keys)[FEATURES]
    values = tuple(float(frame.iloc[0][feature]) for feature in FEATURES)
    model_hash = STATE.manifest['sha256']['model.txt']
    key = (cell, model_hash, data['hour_utc'], values)
    explain_cache = scenario.explain_cache if scenario else STATE.explain_cache
    cached = explain_cache.get(key)
    if cached is None:
        model = STATE.booster
        objective = model.dump_model()['objective']
        if objective != 'binary sigmoid:1':
            raise HTTPException(503, detail='unsupported model objective')
        parts = model.predict(frame, pred_contrib=True, num_threads=1)[0]
        baseline = float(parts[-1])
        margin = float(parts.sum())
        # Use the worker's prediction path to preserve exact reference tie handling.
        normal_output = model.predict(frame, num_threads=1)
        index = float(risk_percentile(STATE.ref, normal_output)[0])
        contributions = [
            {'feature': name, 'label': LABELS[name], 'value': value,
             'contribution': float(part), 'direction': 'raises' if part > 0 else 'lowers'}
            for name, value, part in zip(FEATURES, values, parts[:-1])
        ]
        contributions.sort(key=lambda row: abs(row['contribution']), reverse=True)
        cached = {'baseline': baseline, 'raw_score': margin, 'risk_index': index,
                  'contributions': contributions,
                  'top_positive': sorted((r for r in contributions if r['contribution'] > 0),
                                         key=lambda r: -r['contribution'])[:3],
                  'top_negative': sorted((r for r in contributions if r['contribution'] < 0),
                                         key=lambda r: r['contribution'])[:3],
                  'prompts': [{'feature': r['feature'], 'text': PROMPTS[r['feature']]}
                              for r in contributions[:3] if r['contribution'] > 0]}
        if len(explain_cache) >= 5000:
            explain_cache.clear()
        explain_cache[key] = cached
    if cached['risk_index'] != entry['risk_index'] or (snapshot is not None and STATE.worker.snapshot is not snapshot):
        raise HTTPException(503, detail='snapshot features changed; retry')
    return {'cell': cell, 'mode': data['mode'], 'model_version': model_hash[:8],
            'weather': data['weather'], 'risk_index': entry['risk_index'], 'flagged': entry['flagged'],
            'baseline': cached['baseline'], 'raw_score': cached['raw_score'],
            'unit': 'model units (log-odds)', 'contributions': cached['contributions'],
            'top_positive': cached['top_positive'], 'top_negative': cached['top_negative'],
            'prompts': cached['prompts'], 'caveat': 'Contributions describe the model, not proven causes.'}


@app.get('/api/report/{cell}')
def report(cell: str, request: Request):
    output_format = request.query_params.get('format', 'json')
    if output_format not in ('json', 'md'):
        raise HTTPException(422, detail='invalid_format')
    cells = _read_cells()
    matching = cells[cells.cell == cell]
    if matching.empty:
        raise HTTPException(404, detail='cell_not_found')
    _need_care()
    at = request.query_params.get('at')
    data = _scenario_scores(at) if at is not None else scores()
    if data['mode'] not in ('live', 'scenario'):
        raise HTTPException(503, detail='live snapshot unavailable')
    care = _care_from_scores(data)
    drivers = explain(cell, request)
    score = next(item for item in data['scores'] if item['cell'] == cell)
    distance = next(item for item in care['cells'] if item['cell'] == cell)
    if drivers['risk_index'] != score['risk_index'] or drivers['flagged'] != score['flagged']:
        raise HTTPException(503, detail='snapshot changed; retry')
    if data['mode'] == 'live' and (not STATE.worker or not STATE.worker.snapshot or
                                   STATE.worker.snapshot['snapshot_id'] != data['snapshot_id']):
        raise HTTPException(503, detail='snapshot changed; retry')
    local = pd.Timestamp(data['hour_utc']).tz_convert(load_region('houston')['tz'])
    if data['mode'] == 'scenario':
        label = f'scenario replay — {REPLAY_DATE_LOCAL}'
    elif not data['weather']['is_live']:
        label = 'replay weather'
    else:
        label = 'live weather'
    row = matching.iloc[0]
    payload = {
        'title': f'WAYMARK Houston cell report — {label}',
        'generated_at': pd.Timestamp.now(tz='UTC').isoformat(),
        'cell': cell, 'centroid': {'lat': float(row.lat), 'lon': float(row.lon)},
        'snapshot': {'mode': data['mode'], 'snapshot_id': data['snapshot_id'],
                     'hour_utc': data['hour_utc'], 'local_label': local.strftime('%Y-%m-%d %H:%M %Z'),
                     'weather': data['weather'],
                     'replay_date_local': REPLAY_DATE_LOCAL if data['mode'] == 'scenario' else None},
        'risk': {'index': score['risk_index'], 'flagged': score['flagged'], 'threshold': data['threshold'],
                 'rank': 1 + sum(other['risk_index'] > score['risk_index'] for other in data['scores']),
                 'of': len(data['scores'])},
        'care': {key: distance[key] for key in ('hospital_name', 'hospital_emergency', 'hospital_km', 'care_gap', 'priority')},
        'drivers': {'top_positive': drivers['top_positive'], 'top_negative': drivers['top_negative']},
        'prompts': drivers['prompts'], 'limits': list(LIMITS),
    }
    payload['care']['d75_km'] = care['d75_km']
    headers = {}
    if request.query_params.get('download') == '1':
        headers['Content-Disposition'] = f'attachment; filename="waymark-{cell}.{output_format}"'
    if output_format == 'md':
        return PlainTextResponse(render_markdown(payload), media_type='text/markdown', headers=headers)
    return JSONResponse(payload, headers=headers)


@app.get('/api/changes')
def changes(limit: int = 50, since_id: int | None = None):
    if not 1 <= limit <= 200 or (since_id is not None and since_id < 0):
        raise HTTPException(422, detail='invalid pagination')
    return {'events': STATE.worker.feed.page(limit, since_id) if STATE.worker else []}


@app.post('/api/dev/tick')
async def dev_tick(request: Request):
    if os.environ.get('WAYMARK_DEV') != '1':
        raise HTTPException(404, detail='Not Found')
    try:
        hours = int(request.query_params.get('hours', '1'))
    except ValueError:
        raise HTTPException(422, detail='hours must be an integer from 1 to 24')
    if not 1 <= hours <= 24:
        raise HTTPException(422, detail='hours must be an integer from 1 to 24')
    if os.environ.get('WAYMARK_MODE') == 'fixture' or STATE.worker is None:
        raise HTTPException(503, detail='live scoring worker unavailable')
    if STATE.weather.source != 'replay_shifted' or STATE.weather.is_live:
        raise HTTPException(409, detail='replayed weather required')
    if STATE.weather.is_stale():
        raise HTTPException(503, detail='replayed weather stale')
    previous_frame, previous_offset = STATE.weather.frame, STATE.weather.replay_offset_hours
    try:
        STATE.weather.advance_replay(hours)
    except ValueError as e:
        raise HTTPException(422, detail=str(e))
    previous_id = STATE.worker.snapshot_id
    await STATE.worker.score_once()
    if STATE.worker.snapshot_id == previous_id:
        STATE.weather.frame, STATE.weather.replay_offset_hours = previous_frame, previous_offset
        raise HTTPException(503, detail=STATE.worker.last_error or 'scoring unavailable')
    return {'mode': 'live', 'snapshot_id': STATE.worker.snapshot_id, 'hours': hours,
            'weather': {'source': STATE.weather.source, 'is_live': STATE.weather.is_live}}


def _care_from_scores(score_data):
    by_cell = STATE.care_cells.set_index("cell")
    by_hospital = STATE.hospitals.set_index("osm_id")
    result = []
    for entry in score_data["scores"]:
        distance = by_cell.loc[entry["cell"]]
        flag = entry["flagged"]
        gap = None if flag is None else care_gap(entry["risk_index"], score_data["threshold"],
                                                  float(distance.hospital_km), STATE.care_params["d75_km"])
        result.append({"cell": entry["cell"], "risk_index": entry["risk_index"], "flagged": flag,
                       "hospital_km": float(distance.hospital_km), "hospital_id": str(distance.hospital_id),
                       "hospital_name": str(distance.hospital_name),
                       "hospital_emergency": str(by_hospital.loc[distance.hospital_id, "emergency"]),
                       "care_gap": gap, "priority": priority(entry["risk_index"], float(distance.hospital_km))})
    w = score_data.get("weather", STATE.weather.status())
    stale = w["stale"]
    return {"mode": score_data["mode"], "hour_utc": score_data["hour_utc"],
            "snapshot_id": score_data.get("snapshot_id"),
            "d75_km": STATE.care_params["d75_km"], "threshold": score_data["threshold"],
            "care_gap_count": None if stale else sum(x["care_gap"] is True for x in result),
            "weather": w, "weather_stale": stale, "note": CARE_NOTE,
            "attributions": ATTRIBUTIONS, "cells": result}


def _status_message():
    weather = STATE.weather.status()
    fields = {k: weather[k] for k in ("source", "is_live", "stale", "age_seconds")}
    if os.environ.get("WAYMARK_MODE") == "fixture":
        return {"schema": 1, "type": "status", "state": "fixture", "reason": "fixture mode", "weather": fields}
    reason = None
    if STATE.booster is None:
        reason = "model unavailable"
    elif not weather["available"]:
        reason = "weather unavailable"
    elif weather["stale"]:
        reason = "weather stale"
    elif not STATE.worker or STATE.worker.snapshot is None:
        reason = "score snapshot unavailable"
    elif STATE.worker.last_error:
        reason = STATE.worker.last_error
    elif STATE.care_cells is None:
        reason = "care data unavailable"
    else:
        try:
            _need_weather()
            if STATE.worker.snapshot["hour_utc"] != pd.Timestamp.now(tz="UTC").floor("h").isoformat():
                reason = "score snapshot not current"
        except HTTPException:
            reason = "weather does not cover current hour"
    return {"schema": 1, "type": "status", "state": "degraded" if reason else "ok", "reason": reason, "weather": fields}


def _snapshot_message():
    status = _status_message()
    if status["state"] != "ok":
        return status
    try:
        score_data = scores()
        _need_care()
        return {"schema": 1, "type": "snapshot", "snapshot_id": score_data["snapshot_id"],
                "changes_summary": STATE.worker.feed.summary,
                "scores": score_data, "care_gaps": _care_from_scores(score_data)}
    except HTTPException as exc:
        return {**status, "state": "degraded", "reason": str(exc.detail)}


async def _publish_snapshot():
    STATE.hub.publish(_snapshot_message())


async def _watch_status():
    previous = None
    while True:
        status = _status_message()
        key = (status["state"], status["reason"], status["weather"]["source"], status["weather"]["is_live"], status["weather"]["stale"])
        if key != previous:
            STATE.hub.publish(_snapshot_message() if status["state"] == "ok" else status)
            previous = key
        await asyncio.sleep(1)


@app.get("/api/snapshot/meta")
def snapshot_meta():
    if not STATE.worker or STATE.worker.snapshot is None:
        raise HTTPException(503, detail="no score snapshot")
    status = _status_message()
    snapshot = STATE.worker.snapshot
    result = {"snapshot_id": snapshot["snapshot_id"], "hour_utc": snapshot["hour_utc"],
              "computed_at": snapshot["scored_at_utc"], "state": status["state"], "weather": status["weather"],
              "flagged_count": None, "care_gap_count": None, "next_score_utc": STATE.worker.next_score_utc}
    if status["state"] == "ok":
        message = _snapshot_message()
        if message["type"] != "snapshot":
            raise HTTPException(503, detail=message["reason"])
        result["flagged_count"] = message["scores"]["flagged_count"]
        result["care_gap_count"] = message["care_gaps"]["care_gap_count"]
    return result


_ORIGINS = {"http://127.0.0.1:5173", "http://localhost:5173", "http://127.0.0.1:8000", "http://localhost:8000"}
WS_HEARTBEAT_SECONDS = 15


@app.websocket("/ws/risk")
async def risk_websocket(websocket: WebSocket):
    origin = websocket.headers.get("origin")
    if origin is not None and origin not in _ORIGINS:
        await websocket.close(code=1008)
        return
    hub = STATE.hub
    queue = hub.register()
    if queue is None:
        await websocket.close(code=1013)
        return
    async def sender():
        await websocket.send_json(_snapshot_message())
        while True:
            try:
                message = await asyncio.wait_for(queue.get(), timeout=WS_HEARTBEAT_SECONDS)
            except asyncio.TimeoutError:
                w = STATE.weather.status()
                snapshot = STATE.worker.snapshot if STATE.worker else None
                message = {"schema": 1, "type": "heartbeat", "server_time_utc": pd.Timestamp.now(tz="UTC").isoformat(),
                           "snapshot_id": snapshot["snapshot_id"] if snapshot else None, "weather_age_seconds": w["age_seconds"]}
            if message["type"] == "snapshot" and _status_message()["state"] != "ok":
                message = _status_message()
            await websocket.send_json(message)

    task = None
    try:
        await websocket.accept()
        task = asyncio.create_task(sender())
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        hub.unregister(queue)
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


app.mount("/", SiteFiles(), name="site")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
