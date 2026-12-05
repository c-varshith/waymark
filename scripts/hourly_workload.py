"""Compare a saved Houston forecast day with all validation cell-hours, read-only."""
import asyncio
import json
from pathlib import Path

import numpy as np
import pandas as pd

from api.scoring_worker import ScoringWorker
from api.weather import WeatherClient, parse_payload
from common.config import PROC, ROOT, load_region
from common.features import FEATURES, WEATHER, attach_features, hourly_table
from common.scoring import load_artifacts, risk_percentile


def main():
    out = ROOT / "models/houston"
    booster, ref, schema, manifest = load_artifacts(out)
    threshold = json.loads((out / "threshold.json").read_text())["threshold"]
    cells = pd.read_parquet(PROC / "cells_train.parquet")
    weather = parse_payload(json.loads((ROOT / "summaries/open_meteo_raw_response.json").read_text()))
    local_date = pd.Timestamp("2026-12-04", tz="America/Chicago")
    hours = pd.date_range(local_date, periods=24, freq="h").tz_convert("UTC")
    if not hours.isin(pd.DatetimeIndex(weather.hour_utc)).all():
        raise SystemExit("saved forecast does not cover the selected complete local day")
    client = WeatherClient()
    client.frame = weather.copy()
    worker = ScoringWorker(booster, ref, schema, manifest, threshold, 50, cells, client)
    stats = json.loads((ROOT / "summaries/training_weather_stats.json").read_text())["statistics"]
    constant = weather.copy()
    for feature in WEATHER:
        constant[feature] = float(stats[feature]["mean"])
    days = []
    for frame in (weather, constant):
        client.frame = frame
        counts = []
        for hour in hours:
            worker.clock = lambda hour=hour: hour
            asyncio.run(worker.score_once())
            if worker.last_error or worker.snapshot is None or worker.snapshot["hour_utc"] != hour.isoformat():
                raise RuntimeError(f"failed to score {hour}: {worker.last_error}")
            counts.append(worker.snapshot["flagged_count"])
        days.append(counts)

    region = load_region("houston")
    historic = pd.read_parquet(PROC / "weather_houston.parquet")
    historic = historic[historic.hour_utc.between(pd.Timestamp("2021-01-01", tz="UTC"),
                                                    pd.Timestamp("2022-01-01", tz="UTC"), inclusive="left")]
    hourly = hourly_table(historic, region["tz"], region["lat"], region["lon"])
    ids = cells.cell.to_numpy()
    val_hours = pd.DatetimeIndex(hourly.hour_utc)
    sums = np.zeros(24, dtype=np.int64)
    counts = np.zeros(24, dtype=np.int64)
    validation_days = []
    for i in range(0, len(val_hours), 150):
        hh = val_hours[i:i + 150]
        frame = pd.DataFrame({"cell": np.tile(ids, len(hh)), "hour_utc": hh.repeat(len(ids))})
        X = attach_features(frame, cells, hourly)
        flags = (risk_percentile(ref, booster.predict(X[FEATURES])) >= threshold).reshape(len(hh), len(ids)).sum(axis=1)
        validation_days.append(pd.DataFrame({"hour_utc": hh, "flagged_count": flags}))
        local_hours = hh.tz_convert(region["tz"]).hour.to_numpy()
        np.add.at(sums, local_hours, flags)
        np.add.at(counts, local_hours, 1)
        if (i // 150 + 1) % 10 == 0:
            print(f"validation hours processed: {min(i + 150, len(val_hours))}/{len(val_hours)}", flush=True)
    if not (counts > 0).all():
        raise RuntimeError("validation does not cover every local hour")
    print("local Houston day: 2026-12-04; fixed threshold:", threshold)
    print("hour_utc                  local_hour  saved_forecast  constant_weather  validation_mean")
    for i, hour in enumerate(hours):
        local_hour = hour.tz_convert(region["tz"]).hour
        print(f"{hour.isoformat():25s} {local_hour:10d} {days[0][i]:15d} {days[1][i]:17d} {sums[local_hour]/counts[local_hour]:16.2f}")
    for label, values in zip(("saved_forecast", "constant_weather"), days):
        print(f"{label}: mean={np.mean(values):.2f} min={min(values)} max={max(values)} hours_over_50={sum(v > 50 for v in values)}")
    print(f"validation: hours={len(val_hours)} overall_mean={sums.sum()/counts.sum():.2f}")
    day_frame = pd.concat(validation_days, ignore_index=True)
    day_frame["local_date"] = day_frame.hour_utc.dt.tz_convert(region["tz"]).dt.date
    daily = day_frame.groupby("local_date").flagged_count.agg(["mean", "count"])
    daily = daily[daily["count"] == 24]
    dates = pd.DatetimeIndex(daily.index)
    fridays_december = daily[(dates.month == 12) & (dates.day_of_week == 4)]
    print(f"validation full local days: n={len(daily)} daily_mean_min={daily['mean'].min():.2f} daily_mean_median={daily['mean'].median():.2f} daily_mean_max={daily['mean'].max():.2f}")
    print(f"validation December Fridays: n={len(fridays_december)} mean={fridays_december['mean'].mean():.2f} daily_means={fridays_december['mean'].round(2).to_dict()}")
    print("previous six hours are the first six UTC hours of the saved response (2026-12-04 00:00–05:00 UTC), which fall on the preceding local day")


if __name__ == "__main__":
    main()
