"""Open-Meteo client for the Houston road-box centroid (live weather for scoring).

Units and variable names come from the training pipeline (pipeline.weather_audit.ALIASES,
first alias = Open-Meteo name), so live inputs match training: degC, %, mm, %, km/h, UTC hours.
Weather data by Open-Meteo.com (CC BY 4.0).
"""
from __future__ import annotations

import asyncio
import logging
import random
import time

import pandas as pd
import requests

from common.config import load_region
from pipeline.weather_audit import ALIASES, PLAUSIBLE, canonicalize

log = logging.getLogger("waymark.weather")

URL = "https://api.open-meteo.com/v1/forecast"
REFRESH_S = 600            # refresh every 10 minutes
STALE_AFTER_S = 1800       # data older than 30 minutes is marked stale
RETRY_DELAYS_S = (2, 4, 8, 16)   # exponential backoff between attempts (5 attempts total)
TIMEOUT_S = 15
ATTRIBUTION = "Weather data by Open-Meteo.com (https://open-meteo.com/), licensed CC BY 4.0"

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
    def __init__(self, get=None, sleep=time.sleep, clock=time.time, delays=RETRY_DELAYS_S):
        self._get = get or requests.get
        self._sleep, self._clock, self._delays = sleep, clock, tuple(delays)
        self.frame: pd.DataFrame | None = None
        self.fetched_at: float | None = None
        self.last_error: str | None = None
        self.units: dict | None = None
        self.attempts_last_refresh = 0

    def _fetch_once(self) -> None:
        resp = self._get(URL, params=request_params(), timeout=TIMEOUT_S)
        resp.raise_for_status()
        payload = resp.json()
        frame = parse_payload(payload)
        self.units = dict(payload["hourly_units"])
        self.frame, self.fetched_at, self.last_error = frame, self._clock(), None

    def refresh(self) -> bool:
        """One refresh with exponential backoff. Keeps the previous data if every attempt fails."""
        n_tries = len(self._delays) + 1
        for attempt in range(1, n_tries + 1):
            self.attempts_last_refresh = attempt
            try:
                self._fetch_once()
                return True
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
            "attribution": ATTRIBUTION,
        }

    async def run_forever(self) -> None:
        while True:
            await asyncio.to_thread(self.refresh)
            await asyncio.sleep(REFRESH_S)
