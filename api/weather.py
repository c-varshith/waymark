"""Open-Meteo client for the Houston road-box centroid (live weather for scoring).

Units and variable names come from the training pipeline (pipeline.weather_audit.ALIASES,
first alias = Open-Meteo name), so live inputs match training: degC, %, mm, %, km/h, UTC hours.
Weather data by Open-Meteo.com (CC BY 4.0).
"""
from __future__ import annotations

import asyncio
import logging
import json
import os
import random
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import pandas as pd
import requests

from common.config import ROOT, load_region
from pipeline.weather_audit import ALIASES, PLAUSIBLE, canonicalize

log = logging.getLogger("waymark.weather")

URL = "https://api.open-meteo.com/v1/forecast"
REFRESH_S = 600            # refresh every 10 minutes
STALE_AFTER_S = 1800       # data older than 30 minutes is marked stale
RETRY_DELAYS_S = (2, 4, 8, 16)   # exponential backoff between attempts (5 attempts total)
TIMEOUT_S = 15
ATTRIBUTION = "Weather data by Open-Meteo.com (https://open-meteo.com/), licensed CC BY 4.0"
CACHE_PATH = ROOT / "data" / "cache" / "weather_last.json"
MAX_RETRY_AFTER_S = 900
MAX_DAILY_RETRY_AFTER_S = 28_800

HOURLY_VARS = {canon: names[0] for canon, names in ALIASES.items()}
EXPECTED_UNITS = {
    "temperature_2m": "\u00b0C",
    "relative_humidity_2m": "%",
    "precipitation": "mm",
    "cloud_cover": "%",
    "wind_speed_10m": "km/h",
}
assert set(HOURLY_VARS.values()) == set(EXPECTED_UNITS), "alias table drifted from expected variables"


def request_params() -> dict:
    r = load_region("houston")
    return {
        "latitude": round(r["lat"], 4),      # 29.7604, same rounding as download_data.py
        "longitude": round(r["lon"], 4),     # -95.3698
        "hourly": ",".join(HOURLY_VARS.values()),
        "past_days": 1,
        "forecast_days": 2,
        "timezone": "UTC",
        "temperature_unit": "celsius",
        "wind_speed_unit": "kmh",
        "precipitation_unit": "mm",
    }


def parse_payload(obj: dict) -> pd.DataFrame:
    """Validate an Open-Meteo response and return hour_utc + temp/humidity/precip/cloud/wind.

    Raises ValueError on wrong units, non-UTC time, nulls, duplicate hours or implausible values.
    Parsing reuses the training canonicalizer so naming and dtypes match training.
    """
    if not isinstance(obj, dict) or "hourly" not in obj:
        raise ValueError("response has no 'hourly' block")
    if obj.get("utc_offset_seconds", 0) != 0:
        raise ValueError(f"times are not UTC (utc_offset_seconds={obj.get('utc_offset_seconds')})")
    units = obj.get("hourly_units", {})
    for var, want in EXPECTED_UNITS.items():
        if units.get(var) != want:
            raise ValueError(f"unit mismatch for {var}: got {units.get(var)!r}, expected {want!r}")
    hourly = obj["hourly"]
    nulls = {k: v.count(None) for k, v in hourly.items() if None in v}
    if nulls:
        raise ValueError(f"null values in response: {nulls}")
    try:
        frame = canonicalize(pd.DataFrame(hourly), "open-meteo")
    except SystemExit as e:          # canonicalize exits on a missing column
        raise ValueError(f"missing weather column: {e}") from e
    if not frame["hour_utc"].is_unique:
        raise ValueError("duplicate hours in response")
    frame = frame.sort_values("hour_utc").reset_index(drop=True)
    for c, (lo, hi) in PLAUSIBLE.items():
        bad = int(((frame[c] < lo) | (frame[c] > hi)).sum())
        if bad:
            raise ValueError(f"{bad} implausible values for {c} (outside {lo}..{hi})")
    return frame


def next_hours(frame: pd.DataFrame, now: pd.Timestamp, n: int = 3) -> pd.DataFrame:
    """The n hour-starts after `now` (UTC)."""
    start = pd.Timestamp(now).tz_convert("UTC").ceil("h")
    if pd.Timestamp(now).tz_convert("UTC") == start:
        start += pd.Timedelta(hours=1)
    want = pd.date_range(start, periods=n, freq="h", tz="UTC")
    out = frame[frame["hour_utc"].isin(want)].reset_index(drop=True)
    if len(out) != n:
        raise ValueError(f"weather covers {len(out)} of the next {n} hours")
    return out


def range_report(frame: pd.DataFrame, ranges: dict, cols: list[str]) -> pd.DataFrame:
    """Compare live values with training ranges (feature_schema.json['feature_ranges'])."""
    rows = []
    for c in cols:
        s, r = frame[c], ranges[c]
        rows.append({
            "feature": c, "n": len(s),
            "live_min": float(s.min()), "live_max": float(s.max()),
            "train_min": r["min"], "train_p1": r["p1"], "train_p99": r["p99"], "train_max": r["max"],
            "n_outside_train_min_max": int(((s < r["min"]) | (s > r["max"])).sum()),
            "n_outside_train_p1_p99": int(((s < r["p1"]) | (s > r["p99"])).sum()),
        })
    return pd.DataFrame(rows)


class WeatherClient:
    def __init__(self, get=None, sleep=time.sleep, clock=time.time, delays=RETRY_DELAYS_S, cache_path=None, source="live"):
        self._get = get or requests.get
        self._sleep, self._clock, self._delays = sleep, clock, tuple(delays)
        self.frame: pd.DataFrame | None = None
        self.fetched_at: float | None = None
        self.last_error: str | None = None
        self.units: dict | None = None
        self.attempts_last_refresh = 0
        self.request_count = 0
        self.cache_path = Path(cache_path) if cache_path is not None else None
        self.next_attempt_at = None
        self.rate_limit = None
        self.source = "live"
        self.is_live = True
        self.loaded_from_cache = False
        self.replay_path = None
        self.replay_offset_hours = 0
        if source.startswith("replay_shifted:"):
            self.source, self.is_live = "replay_shifted", False
            self.replay_path = Path(source.removeprefix("replay_shifted:"))
            self._load_replay()
        elif source != "live":
            raise ValueError(f"unknown weather source: {source}")
        elif self.cache_path is not None:
            self._load_cache()

    def _load_replay(self):
        payload = json.loads(self.replay_path.read_text())
        frame = parse_payload(payload)
        now = pd.Timestamp(self._clock(), unit="s", tz="UTC")
        frame["hour_utc"] += now.normalize() - frame.hour_utc.iloc[0].normalize()
        frame["hour_utc"] -= pd.Timedelta(hours=self.replay_offset_hours)
        if now.floor("h") not in set(frame.hour_utc):
            raise ValueError("shifted replay does not cover current hour")
        self.frame, self.fetched_at = frame, self._clock()
        self.units = dict(payload["hourly_units"])
        self.last_error = None

    def advance_replay(self, hours):
        """Move later replay observations onto current clock hours for rehearsal."""
        if self.is_live or self.source != "replay_shifted" or self.frame is None:
            raise ValueError("replayed weather is required")
        shifted = self.frame.copy()
        shifted["hour_utc"] -= pd.Timedelta(hours=hours)
        now = pd.Timestamp(self._clock(), unit="s", tz="UTC").floor("h")
        if now not in set(shifted.hour_utc):
            raise ValueError("replay has no weather for the requested advance")
        self.frame = shifted
        self.replay_offset_hours += hours

    def _load_cache(self):
        try:
            cached = json.loads(self.cache_path.read_text())
            stamp = pd.Timestamp(cached["fetched_at_utc"])
            if stamp.tzinfo is None:
                raise ValueError("cache timestamp has no timezone")
            fetched_at = stamp.timestamp()
            if fetched_at > self._clock():
                raise ValueError("cache timestamp is in the future")
            payload = cached["payload"]
            frame = parse_payload(payload)
            self.frame, self.fetched_at = frame, fetched_at
            self.units = dict(payload["hourly_units"])
            self.loaded_from_cache = True
        except FileNotFoundError:
            return
        except (ValueError, KeyError, TypeError, OSError) as exc:
            self.last_error = f"cache unavailable: {type(exc).__name__}: {exc}"
            log.warning(self.last_error)

    def _save_cache(self, payload, fetched_at):
        if self.cache_path is None:
            return
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.cache_path.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps({"fetched_at_utc": datetime.fromtimestamp(fetched_at, timezone.utc).isoformat(),
                                       "payload": payload}))
            os.replace(tmp, self.cache_path)
        except OSError as exc:
            log.warning("weather cache write failed: %s", exc)

    def _retry_delay(self, header, daily=False):
        try:
            delay = float(header)
        except (TypeError, ValueError):
            try:
                delay = parsedate_to_datetime(header).timestamp() - self._clock()
            except (TypeError, ValueError, OverflowError):
                delay = REFRESH_S
        cap = MAX_DAILY_RETRY_AFTER_S if daily else MAX_RETRY_AFTER_S
        return max(1.0, min(delay, cap))

    def _fetch_once(self) -> None:
        self.request_count += 1
        resp = self._get(URL, params=request_params(), timeout=TIMEOUT_S)
        if getattr(resp, "status_code", None) == 429:
            try:
                reason = resp.json().get("reason")
            except (ValueError, AttributeError):
                reason = None
            retry_after = resp.headers.get("Retry-After")
            daily = isinstance(reason, str) and "daily" in reason.casefold()
            delay = self._retry_delay(retry_after, daily=daily)
            self.next_attempt_at = self._clock() + delay
            self.rate_limit = {"status": 429, "retry_after": retry_after, "reason": reason, "wait_seconds": delay}
            self.last_error = f"HTTP 429: {reason or 'rate limited'}"
            raise RateLimited(self.last_error)
        resp.raise_for_status()
        payload = resp.json()
        frame = parse_payload(payload)
        self.units = dict(payload["hourly_units"])
        fetched_at = self._clock()
        self.frame, self.fetched_at, self.last_error = frame, fetched_at, None
        self.loaded_from_cache = False
        self.next_attempt_at = None
        self._save_cache(payload, fetched_at)

    def refresh(self) -> bool:
        """One refresh with exponential backoff. Keeps the previous data if every attempt fails."""
        if not self.is_live:
            self._load_replay()
            return True
        if self.next_attempt_at is not None and self._clock() < self.next_attempt_at:
            return False
        n_tries = len(self._delays) + 1
        for attempt in range(1, n_tries + 1):
            self.attempts_last_refresh = attempt
            try:
                self._fetch_once()
                return True
            except RateLimited as e:
                log.warning("weather rate limited: %s; retry in %.0f seconds", e, self.next_attempt_at - self._clock())
                return False
            except (requests.RequestException, ValueError) as e:
                self.last_error = f"{type(e).__name__}: {e}"
                log.warning("weather fetch attempt %d/%d failed: %s", attempt, n_tries, self.last_error)
                if attempt < n_tries:
                    self._sleep(self._delays[attempt - 1] * random.uniform(0.8, 1.2))
        return False

    def age_s(self) -> float | None:
        return None if self.fetched_at is None else self._clock() - self.fetched_at

    def available(self) -> bool:
        return self.frame is not None

    def is_stale(self) -> bool:
        age = self.age_s()
        return age is None or age > STALE_AFTER_S

    def status(self) -> dict:
        age = self.age_s()
        return {
            "available": self.available(),
            "stale": self.is_stale(),
            "age_seconds": None if age is None else round(age),
            "stale_after_seconds": STALE_AFTER_S,
            "refresh_seconds": REFRESH_S,
            "fetched_at_utc": None if self.fetched_at is None else
                pd.Timestamp(self.fetched_at, unit="s", tz="UTC").isoformat(),
            "last_error": self.last_error,
            "source": self.source,
            "is_live": self.is_live,
            "loaded_from_cache": self.loaded_from_cache,
            "request_count": self.request_count,
            "rate_limit": self.rate_limit,
            "next_attempt_utc": None if self.next_attempt_at is None else datetime.fromtimestamp(self.next_attempt_at, timezone.utc).isoformat(),
            "rate_limited_until_utc": None if self.next_attempt_at is None else datetime.fromtimestamp(self.next_attempt_at, timezone.utc).isoformat(),
            "last_429_reason": None if self.rate_limit is None else self.rate_limit["reason"],
            "attribution": ATTRIBUTION,
        }

    async def run_forever(self) -> None:
        if self.available() and not self.is_live:
            while True:
                await asyncio.sleep(REFRESH_S)
                self._load_replay()
        if self.available() and self.age_s() is not None and self.age_s() < REFRESH_S:
            await asyncio.sleep(REFRESH_S - self.age_s())
        while True:
            await asyncio.to_thread(self.refresh)
            delay = REFRESH_S if self.next_attempt_at is None else max(1, self.next_attempt_at - self._clock())
            await asyncio.sleep(delay)


class RateLimited(Exception):
    pass
