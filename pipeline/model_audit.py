"""Read-only Phase 3 input audit. Synthetic results are for dry runs only."""
import argparse
import json

import pandas as pd

from common.config import CONFIG, PROC
from common.inputs import CELL_FILES, load_inputs, validate_cells
from common.sampling import positives_in


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--synthetic", action="store_true")
    args = parser.parse_args()
    cfg = json.loads(CONFIG.read_text())
    print("config keys:", list(cfg))
    print("houston keys:", list(cfg["houston"]))
    cell_path = next((PROC / f for f in CELL_FILES if (PROC / f).exists()), None)
    crash_cells = PROC / "crash_cells.parquet"
    print("cell table:", cell_path if cell_path else "MISSING")
    print("crash_cells:", f"{crash_cells} rows={len(pd.read_parquet(crash_cells))}" if crash_cells.exists() else "MISSING")
    weather = pd.read_parquet(PROC / "weather_houston.parquet")
    print("weather: first=", weather.hour_utc.min(), "last=", weather.hour_utc.max(), "rows=", len(weather))
    print("weather nulls:", weather.isna().sum().to_dict())
    if not args.synthetic and (cell_path is None or not crash_cells.exists()):
        raise SystemExit("STOP: real Phase 3 inputs are missing; use --synthetic for a dry-run audit")
    inp = load_inputs(synthetic=args.synthetic)
    cells = inp["cells"]
    validate_cells(cells)
    print("cells source:", inp["cells_source"])
    print("positives source:", inp["positives_source"])
    print("cells rows:", len(cells))
    print("cell columns:", list(cells.columns))
    print("road feature summary:")
    print(cells[["road_km", "major_road_km", "junction_count"]].describe().to_string())
    print("cell validation: unique cells, no null or negative road features")
    for split in ("train", "val", "test"):
        positives_in(split, inp["crashes"], inp["cell_ids"], inp["bounds"])
    if inp["cells_source"] == "SYNTHETIC":
        print("STOP: synthetic proxy only; real road-snapped counts and retention are not measured")


if __name__ == "__main__":
    main()
