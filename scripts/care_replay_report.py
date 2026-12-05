"""Replayed weather, injected clock: fixed-distance care-gap report."""
import asyncio
import json

import pandas as pd

from api.scoring_worker import ScoringWorker
from api.weather import WeatherClient, parse_payload
from common.care import care_gap, priority
from common.config import PROC, ROOT
from common.scoring import load_artifacts


def main():
    out = ROOT / "models/houston"
    booster, ref, schema, manifest = load_artifacts(out)
    threshold = json.loads((out / "threshold.json").read_text())["threshold"]
    params = json.loads((PROC / "care_params.json").read_text())
    cells = pd.read_parquet(PROC / "cells_train.parquet")
    care = pd.read_parquet(PROC / "care_cells.parquet").set_index("cell")
    weather = WeatherClient()
    weather.frame = parse_payload(json.loads((ROOT / "summaries/open_meteo_raw_response.json").read_text()))
    worker = ScoringWorker(booster, ref, schema, manifest, threshold, 50, cells, weather)
    print("mode: replay (saved weather; injected clock)")
    for local_hour in (6, 9, 12, 15, 18, 21):
        hour = pd.Timestamp(f"2026-12-04 {local_hour:02d}:00", tz="America/Chicago").tz_convert("UTC")
        worker.clock = lambda hour=hour: hour
        asyncio.run(worker.score_once())
        if worker.last_error or worker.snapshot is None or worker.snapshot["hour_utc"] != hour.isoformat():
            raise RuntimeError(worker.last_error or "snapshot hour mismatch")
        rows = []
        for entry in worker.snapshot["scores"]:
            c = care.loc[entry["cell"]]
            rows.append({"cell": entry["cell"], "risk_index": entry["risk_index"],
                         "hospital_km": float(c.hospital_km), "hospital_id": c.hospital_id,
                         "care_gap": care_gap(entry["risk_index"], threshold, float(c.hospital_km), params["d75_km"]),
                         "priority": priority(entry["risk_index"], float(c.hospital_km))})
        print(f"local={local_hour:02d}:00 utc={hour.isoformat()} flagged_count={worker.snapshot['flagged_count']} "
              f"care_gap_count={sum(r['care_gap'] is True for r in rows)}")
        print("top 5 priority:", json.dumps(sorted(rows, key=lambda x: x["priority"], reverse=True)[:5]))


if __name__ == "__main__":
    main()
