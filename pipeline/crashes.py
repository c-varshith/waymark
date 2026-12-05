"""Phase 1 — crashes: filter US Accidents to the Houston box, convert to UTC hours, audit coverage.

Run from the repo root:  python -m pipeline.crashes
These are recorded incidents (MapQuest and Bing feeds), not police crash data.
"""
from __future__ import annotations

import json

import h3
import pandas as pd

from common.config import PROCESSED, RAW, REPORTS, load_region, split_for_year

CSV = RAW / "US_Accidents_March23.csv"
OUT = PROCESSED / "crashes_houston.parquet"
AUDIT = PROCESSED / "crashes_audit.json"
COLS = ["ID", "Start_Time", "Start_Lat", "Start_Lng", "City", "State", "Timezone"]
CHUNK_ROWS = 200_000
MIN_POSITIVE_CELL_HOURS = 5_000  # plan floor: widen the box below this
GAP_FRACTION = 0.2  # a month under 20% of the median month counts as a coverage gap


def read_and_filter(region: dict) -> tuple[pd.DataFrame, dict]:
    west, south, east, north = region["bbox"]
    counts = {"rows_total": 0, "rows_tx": 0, "rows_tx_missing_coords": 0, "rows_in_box": 0}
    parts = []
    reader = pd.read_csv(
        CSV, usecols=COLS, chunksize=CHUNK_ROWS,
        dtype={"ID": "string", "City": "string", "State": "string", "Timezone": "string"},
    )
    for i, chunk in enumerate(reader, start=1):
        counts["rows_total"] += len(chunk)
        tx = chunk[chunk["State"] == "TX"]
        counts["rows_tx"] += len(tx)
        counts["rows_tx_missing_coords"] += int(tx[["Start_Lat", "Start_Lng"]].isna().any(axis=1).sum())
        inbox = tx[tx["Start_Lng"].between(west, east) & tx["Start_Lat"].between(south, north)]
        counts["rows_in_box"] += len(inbox)
        parts.append(inbox)
        if i % 10 == 0:
            print(f"  ...{counts['rows_total']:,} rows read", flush=True)
    return pd.concat(parts, ignore_index=True), counts


def to_utc_hour(df: pd.DataFrame, tz: str) -> tuple[pd.DataFrame, dict]:
    local = pd.to_datetime(df["Start_Time"], format="mixed", errors="coerce")
    unparseable = int(local.isna().sum())
    aware = local.dt.tz_localize(tz, ambiguous="NaT", nonexistent="NaT")
    dst_dropped = int(aware.isna().sum()) - unparseable
    out = df.assign(start_time_local=local, hour_utc=aware.dt.tz_convert("UTC").dt.floor("h"))
    out = out.dropna(subset=["hour_utc"])
    return out, {"unparseable_time": unparseable, "dropped_dst_ambiguous_or_nonexistent": dst_dropped}


def monthly_coverage(df: pd.DataFrame):
    months = df["hour_utc"].dt.tz_localize(None).dt.to_period("M")
    monthly = months.value_counts().sort_index()
    full = pd.period_range("2016-01", monthly.index.max(), freq="M")
    monthly = monthly.reindex(full, fill_value=0)
    median = float(monthly[monthly > 0].median())
    gaps = monthly[monthly < GAP_FRACTION * median]
    return monthly, median, gaps


def save_monthly_outputs(monthly: pd.Series) -> None:
    REPORTS.mkdir(parents=True, exist_ok=True)
    monthly.rename_axis("month").rename("incidents").astype(int).to_csv(REPORTS / "incidents_per_month.csv")
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not installed: wrote the CSV only (pip install matplotlib for the plot)")
        return
    fig, ax = plt.subplots(figsize=(11, 3.5))
    ax.bar(monthly.index.to_timestamp(), monthly.values, width=25)
    ax.set_title("Recorded incidents per month (Houston box, UTC month)")
    ax.set_ylabel("incidents")
    fig.tight_layout()
    fig.savefig(REPORTS / "incidents_per_month.png", dpi=130)
    plt.close(fig)


def main() -> None:
    region = load_region("houston")
    print(f"reading {CSV.name} in {CHUNK_ROWS:,}-row chunks; box {region['bbox']}")
    df, counts = read_and_filter(region)
    print(f"rows {counts['rows_total']:,} -> Texas {counts['rows_tx']:,} -> Houston box {counts['rows_in_box']:,} "
          f"(Texas rows with missing coordinates: {counts['rows_tx_missing_coords']:,})")

    other_city = int((df["City"] != "Houston").sum())
    print(f"City other than Houston inside the box: {other_city:,}")
    print(df["City"].value_counts().head(8).to_string())
    print("Timezone values in box:", df["Timezone"].value_counts(dropna=False).to_dict())

    dup_ids = int(df.duplicated("ID").sum())
    df = df.drop_duplicates("ID")
    df, tcounts = to_utc_hour(df, region["tz"])
    print(f"duplicate IDs dropped: {dup_ids}; unparseable times: {tcounts['unparseable_time']}; "
          f"dropped by daylight-saving rule: {tcounts['dropped_dst_ambiguous_or_nonexistent']}; "
          f"rows kept: {len(df):,}")

    year, month = df["hour_utc"].dt.year, df["hour_utc"].dt.month
    print("\nincidents by year x month (UTC):")
    print(pd.crosstab(year, month).to_string())

    monthly, median, gaps = monthly_coverage(df)
    save_monthly_outputs(monthly)
    print(f"\nmedian month: {median:,.0f}; months under {GAP_FRACTION:.0%} of median: "
          f"{[str(p) for p in gaps.index] or 'none'}")

    res = region["h3_res"]
    cells = [h3.latlng_to_cell(la, lo, res) for la, lo in zip(df["Start_Lat"], df["Start_Lng"])]
    ph = pd.DataFrame({"cell": cells, "hour_utc": df["hour_utc"].to_numpy()}).drop_duplicates()
    ph["split"] = pd.DatetimeIndex(ph["hour_utc"]).year.map(split_for_year)
    positives = {"all": int(len(ph)), **{k: int(v) for k, v in ph["split"].value_counts().items()}}
    print(f"\npositive cell-hours (proxy, before road snapping): {positives}")
    warnings = []
    if positives["all"] < MIN_POSITIVE_CELL_HOURS:
        warnings.append(f"fewer than {MIN_POSITIVE_CELL_HOURS:,} positive cell-hours: widen the box in config/regions.json")
    if len(gaps):
        warnings.append("coverage gaps in months: " + ", ".join(str(p) for p in gaps.index))
    for w in warnings:
        print("WARNING:", w)

    final = df[["ID", "start_time_local", "hour_utc", "Start_Lat", "Start_Lng", "City", "Timezone"]].rename(
        columns={"ID": "id", "Start_Lat": "lat", "Start_Lng": "lon", "City": "city", "Timezone": "timezone"})
    PROCESSED.mkdir(parents=True, exist_ok=True)
    final.to_parquet(OUT, index=False)
    AUDIT.write_text(json.dumps({
        **counts, **tcounts,
        "city_not_houston_in_box": other_city,
        "duplicate_ids_dropped": dup_ids,
        "rows_kept": int(len(final)),
        "coverage_start_utc": str(final["hour_utc"].min()),
        "coverage_end_utc": str(final["hour_utc"].max()),
        "median_monthly_incidents": median,
        "gap_months": [str(p) for p in gaps.index],
        "positive_cell_hours_proxy": positives,
        "warnings": warnings,
        "monthly_counts": {str(p): int(v) for p, v in monthly.items()},
    }, indent=2))
    print(f"wrote {OUT} ({len(final):,} rows) and {AUDIT.name}")


if __name__ == "__main__":
    main()
