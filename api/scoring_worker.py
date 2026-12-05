"""Single Houston scoring worker; published snapshots are replaced atomically."""
from __future__ import annotations

import asyncio
import logging
from types import MappingProxyType

import numpy as np
import pandas as pd

from common.config import load_region
from common.features import FEATURES, WEATHER, attach_features, hourly_table
from common.scoring import risk_percentile
from api.changes import ChangeFeed

log = logging.getLogger("waymark.scoring")


def build_features(cells, weather, hours):
    region = load_region("houston")
    hourly = hourly_table(weather, region["tz"], region["lat"], region["lon"])
    return attach_features(hours, cells, hourly)


class ScoringWorker:
    def __init__(self, booster, ref, schema, manifest, threshold, budget, cells, weather,
                 clock=lambda: pd.Timestamp.now(tz="UTC"), on_snapshot=None, care_cells=None, d75=None):
        self.booster, self.ref, self.schema, self.manifest = booster, ref, schema, manifest
        self.threshold, self.budget, self.cells, self.weather = threshold, budget, cells, weather
        self.clock = clock
        self.snapshot = None
        self.last_error = None
        self.snapshot_id = 0
        self.on_snapshot = on_snapshot
        self.feed = ChangeFeed()
        self.care_cells, self.d75 = care_cells, d75
        self.next_score_utc = None

    def score_at(self, hour, weather_frame):
        selected = weather_frame[weather_frame.hour_utc == hour].copy()
        if len(selected) != 1:
            raise ValueError(f"weather does not cover {hour}")
        keys = pd.DataFrame({"cell": self.cells.cell.to_numpy(), "hour_utc": hour})
        features = build_features(self.cells, selected, keys)
        raw = self.booster.predict(features[FEATURES])
        risks = risk_percentile(self.ref, raw)
        if not np.isfinite(risks).all():
            raise ValueError("non-finite risk index")
        flagged_count = int((risks >= self.threshold).sum())
        ranges = self.schema["feature_ranges"]
        outside = [f for f in WEATHER if not ranges[f]["min"] <= float(selected.iloc[0][f]) <= ranges[f]["max"]]
        if flagged_count > self.budget:
            log.warning("flagged_count=%s exceeds average workload budget=%s", flagged_count, self.budget)
        return MappingProxyType({"mode": "live", "region": "houston", "hour_utc": hour.isoformat(),
                "scored_at_utc": self.clock().isoformat(), "threshold": self.threshold,
                "flagged_count": flagged_count, "weather_out_of_range": tuple(outside),
                "scores": tuple(MappingProxyType({"cell": str(cell), "risk_index": float(risk),
                                 "flagged": bool(risk >= self.threshold)})
                                for cell, risk in zip(features.cell, risks))})

    async def score_once(self):
        if self.weather.frame is None:
            self.last_error = "weather unavailable"
            self.feed.update(None, None, None, True)
            return
        hour = self.clock().floor("h")
        try:
            snapshot = await asyncio.to_thread(self.score_at, hour, self.weather.frame.copy())
        except Exception as exc:
            self.feed.update(None, None, None, True)
            self.last_error = f"{type(exc).__name__}: {exc}"
            log.exception("scoring failed; retaining previous snapshot")
            return
        self.snapshot_id += 1
        self.snapshot = MappingProxyType({**snapshot, "snapshot_id": self.snapshot_id})
        self.feed.update(self.snapshot, self.care_cells, self.d75, self.weather.is_stale())
        self.last_error = None
        if self.on_snapshot:
            await self.on_snapshot()

    async def run_forever(self):
        while True:
            await self.score_once()
            self.next_score_utc = (self.clock() + pd.Timedelta(seconds=60)).isoformat()
            await asyncio.sleep(60)
