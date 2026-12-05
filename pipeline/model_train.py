"""Build the real Houston training table; model training is a later step."""
from __future__ import annotations

from common.config import PROC
from common.features import attach_features
from common.inputs import load_inputs
from common.sampling import hour_grid, training_table


def main() -> None:
    out = PROC / "training_table.parquet"
    if out.exists():
        raise SystemExit(f"STOP: output already exists: {out}")
    inp = load_inputs()
    print(f"cells_source={inp['cells_source']} positives_source={inp['positives_source']} cell_path={inp['cell_path']}")
    if inp["cells_source"] != "real" or inp["positives_source"] != "road_snapped":
        raise SystemExit("STOP: real cells and road-snapped crash assignments are required")

    table = training_table(inp["cell_ids"], inp["crashes"], inp["bounds"], ratio=7, seed=42)
    if table.duplicated(["cell", "hour_utc"]).any():
        raise SystemExit("STOP: duplicate or overlapping positive and negative keys")
    bounds = inp["bounds"]
    if any(bounds[a][1] > bounds[b][0] for a, b in (("train", "val"), ("val", "test"))):
        raise SystemExit("STOP: split windows overlap")
    expected = {"train": (17927, 125489, 143416), "val": (3703, 25921, 29624), "test": (3969, 27783, 31752)}
    failed = False
    for split in ("train", "val", "test"):
        rows = table[table.split == split]
        pos = int((rows.y == 1).sum())
        neg = int((rows.y == 0).sum())
        hours = hour_grid(bounds, split)
        rate = pos / (len(inp["cell_ids"]) * len(hours))
        print(f"{split}: rows={len(rows)} positives={pos} negatives={neg} positive_share={pos / len(rows):.2%} "
              f"population_base_rate={rate:.6%} n_cells={len(inp['cell_ids'])} n_hours={len(hours)} "
              f"min_hour_utc={rows.hour_utc.min()} max_hour_utc={rows.hour_utc.max()}")
        start, end = bounds[split]
        if (pos, neg, len(rows)) != expected[split] or neg != 7 * pos or not rows.hour_utc.between(start, end, inclusive="left").all():
            failed = True
    print("sampling: 7 negatives per positive, seed=42; sampled share is not the population base rate")
    print("duplicate or overlapping cell-hour keys: 0; split windows overlap: no")
    if failed:
        raise SystemExit("STOP: counts or split bounds do not match expectations")
    full = attach_features(table, inp["cells"], inp["hourly"])
    dropped = len(table) - len(full)
    print(f"rows dropped by feature join: {dropped}")
    if dropped != 0:
        raise SystemExit("STOP: feature join changed row count")
    full.to_parquet(out, index=False)
    print(f"wrote {out} rows={len(full)}")


if __name__ == "__main__":
    main()
