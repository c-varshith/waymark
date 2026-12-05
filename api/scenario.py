"""Isolated, saved-weather scenario calculations for one Houston local day."""
from __future__ import annotations

import hashlib
import json
from types import SimpleNamespace

import pandas as pd
from fastapi import HTTPException

from api.scoring_worker import ScoringWorker
from api.weather import parse_payload
from common.config import ROOT, load_region

REPLAY_PATH = ROOT / 'fixtures' / 'houston_replay_2026-12-04.json'
REPLAY_DATE_LOCAL = '2026-12-04'
SCENARIO_WEATHER = {'source': 'scenario_replay', 'is_live': False, 'stale': False,
                    'age_seconds': None, 'fetched_at_utc': None}


def load_pinned_weather():
    try:
        raw = REPLAY_PATH.read_bytes()
        frame = parse_payload(json.loads(raw))
        dates = frame.hour_utc.dt.tz_convert(load_region('houston')['tz']).dt.date
        day = frame.loc[dates.astype(str) == REPLAY_DATE_LOCAL].copy()
        if len(day) != 24 or not day.hour_utc.diff().iloc[1:].eq(pd.Timedelta(hours=1)).all():
            raise ValueError('pinned scenario day missing or incomplete')
        entry = json.loads((ROOT / 'data_manifest.json').read_text())['datasets']['weather']['scenario_replay_fixture']
        if hashlib.sha256(raw).hexdigest() != entry['sha256']:
            raise ValueError('pinned scenario fixture hash mismatch')
        return day
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise RuntimeError(f'pinned scenario weather unavailable: {exc}') from exc


class Scenario:
    def __init__(self, booster, ref, schema, manifest, threshold, budget, cells):
        self.frame = load_pinned_weather()
        tz = load_region('houston')['tz']
        self.hours = set(self.frame.hour_utc)
        self.tz = tz
        # score_at uses only these immutable inputs; it does not need a running worker.
        self.inputs = SimpleNamespace(booster=booster, ref=ref, schema=schema, cells=cells,
                                      threshold=threshold, budget=budget,
                                      clock=lambda: pd.Timestamp.now(tz='UTC'))
        self.cache = {}
        self.explain_cache = {}
        self.manifest = manifest

    def parse_hour(self, at):
        try:
            hour = pd.Timestamp(at)
            if pd.isna(hour) or hour.tzinfo is None:
                raise ValueError('timezone required')
            hour = hour.tz_convert('UTC').floor('h')
        except (ValueError, TypeError, OverflowError):
            raise HTTPException(422, detail='bad_timestamp')
        if hour not in self.hours:
            raise HTTPException(422, detail='hour_not_available')
        return hour

    def scores(self, hour, attributions):
        if hour not in self.cache:
            snapshot = ScoringWorker.score_at(self.inputs, hour, self.frame)
            weather = {**SCENARIO_WEATHER, 'out_of_range': list(snapshot['weather_out_of_range'])}
            self.cache[hour] = {'mode': 'scenario', 'region': 'houston',
                'hour_utc': snapshot['hour_utc'], 'scenario_hour_utc': snapshot['hour_utc'],
                'snapshot_id': None, 'scored_at_utc': snapshot['scored_at_utc'],
                'threshold': snapshot['threshold'], 'flagged_count': snapshot['flagged_count'],
                'weather': weather, 'model': {'git_commit': self.manifest['git_commit'],
                                              'sha256': self.manifest['sha256']},
                'attributions': attributions, 'scores': [dict(row) for row in snapshot['scores']]}
        return self.cache[hour]
