"""Phase 1 — weather: merge yearly files, audit hourly coverage, write one parquet.

Run from the repo root:  python -m pipeline.weather_audit
Exit code 1 if any hour in 2016-01-01..2022-12-31 (UTC) is absent or any value is null.
"""
from __future__ import annotations

import json
import sys

import pandas as pd

from common.config import PROCESSED, RAW

WEATHER_DIR = RAW / "weather"
OUT = PROCESSED / "weather_houston.parquet"
AUDIT = PROCESSED / "weather_audit.json"
START, END = "2016-01-01 00:00", "2022-12-31 23:00"  # UTC, inclusive

TIME_CANDIDATES = ["hour_utc", "time", "datetime", "timestamp", "date", "index"]
ALIASES = {
    "temp": ["temperature_2m", "temp", "temperature"],
    "humidity": ["relative_humidity_2m", "humidity", "relative_humidity"],
    "precip": ["precipitation", "precip"],
    "cloud": ["cloud_cover", "cloud", "cloudcover"],
    "wind": ["wind_speed_10m", "wind", "windspeed_10m"],
}
PLAUSIBLE = {  # units: degC, %, mm, %, km/h
    "temp": (-30, 50), "humidity": (0, 100), "precip": (0, 200), "cloud": (0, 100), "wind": (0, 200),
}


def load_file(path):
    if path.suffix == ".parquet":
        return pd.read_parquet(path)
    if path.suffix == ".csv":
        return pd.read_csv(path)
    obj = json.loads(path.read_text())
    if not isinstance(obj, dict) or "hourly" not in obj:
        return None
    return pd.DataFrame(obj["hourly"])


def canonicalize(df: pd.DataFrame, path) -> pd.DataFrame:
    if isinstance(df.index, pd.DatetimeIndex):
        df = df.reset_index()
    time_col = next((c for c in TIME_CANDIDATES if c in df.columns), None)
    if time_col is None:
        sys.exit(f"{path}: no time column found; columns are {list(df.columns)}")
    out = pd.DataFrame({"hour_utc": pd.to_datetime(df[time_col], utc=True).astype("datetime64[ns, UTC]")})
    for canon, names in ALIASES.items():
        src = next((n for n in names if n in df.columns), None)
        if src is None:
            sys.exit(f"{path}: no column for '{canon}' (tried {names}); columns are {list(df.columns)}")
        out[canon] = pd.to_numeric(df[src], errors="coerce").to_numpy()
    return out


def hour_ranges(idx):
    if len(idx) == 0:
        return []
    ranges, start, prev = [], idx[0], idx[0]
    for t in idx[1:]:
        if t - prev > pd.Timedelta(hours=1):
            ranges.append((start, prev))
            start = t
        prev = t
    ranges.append((start, prev))
    return ranges


def main() -> int:
    files = sorted(p for p in WEATHER_DIR.rglob("*") if p.suffix in {".parquet", ".csv", ".json"})
    if not files:
        sys.exit(f"no weather files under {WEATHER_DIR}")
    frames = []
    for p in files:
        df = load_file(p)
        if df is None:
            print(f"skipping {p.name}: JSON without an 'hourly' block")
            continue
        frames.append(canonicalize(df, p))
    w = pd.concat(frames).sort_values("hour_utc")
    rows_in = len(w)
    duplicates = int(w.duplicated("hour_utc").sum())
    w = w.drop_duplicates("hour_utc", keep="first").set_index("hour_utc")

    full = pd.date_range(START, END, freq="h", tz="UTC")
    outside_range = int((~w.index.isin(full)).sum())
    present = full.isin(w.index)
    w = w.reindex(full)
    w.index.name = "hour_utc"

    print(f"files: {len(files)}  rows read: {rows_in:,}  duplicate hours dropped: {duplicates}  "
          f"rows outside {START[:10]}..{END[:10]}: {outside_range}")
    for year in sorted(set(full.year)):
        m = full.year == year
        n, exp = int(present[m].sum()), int(m.sum())
        print(f"{year} hours: {n} expected: {exp} missing: {'none' if n == exp else exp - n}")

    missing = full[~present]
    nulls = {c: int(w.loc[present, c].isna().sum()) for c in ALIASES}
    out_of_range = {}
    for c, (lo, hi) in PLAUSIBLE.items():
        s = w[c].dropna()
        out_of_range[c] = int(((s < lo) | (s > hi)).sum())
    print("null values (present hours):", nulls)
    print("values outside plausible range:", out_of_range)
    if len(missing):
        print("MISSING HOUR RANGES (first 10):")
        for a, b in hour_ranges(missing)[:10]:
            print(f"  {a} -> {b}")

    PROCESSED.mkdir(parents=True, exist_ok=True)
    w.reset_index().to_parquet(OUT, index=False)
    audit = {
        "files": [p.name for p in files],
        "rows_read": rows_in,
        "duplicate_hours_dropped": duplicates,
        "rows_outside_study_range": outside_range,
        "expected_hours": len(full),
        "present_hours": int(present.sum()),
        "missing_hours": int(len(missing)),
        "null_counts": nulls,
        "out_of_plausible_range": out_of_range,
        "coverage_start_utc": START,
        "coverage_end_utc": END,
    }
    AUDIT.write_text(json.dumps(audit, indent=2))
    print(f"wrote {OUT} ({len(w):,} rows) and {AUDIT.name}")
    bad = len(missing) > 0 or any(nulls.values())
    if bad:
        print("FAIL: weather has missing hours or null values; fix before training.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
