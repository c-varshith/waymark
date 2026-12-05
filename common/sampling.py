"""Splits, positives, negatives, uniform and weighted evaluation sets."""
from __future__ import annotations
import numpy as np
import pandas as pd
from common.features import utc

END_EXCL = pd.Timestamp("2023-01-01", tz="UTC")


def _ts(s: str) -> pd.Timestamp:
    t = pd.Timestamp(s)
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


def split_bounds(train_start_utc: str) -> dict:
    """[start, end_exclusive) in UTC, split by calendar year of hour_utc."""
    return {
        "train": (_ts(train_start_utc), _ts("2021-01-01")),
        "val":   (_ts("2021-01-01"), _ts("2022-01-01")),
        "test":  (_ts("2022-01-01"), END_EXCL),
    }


def hour_grid(bounds: dict, split: str) -> pd.DatetimeIndex:
    a, b = bounds[split]
    return pd.date_range(a, b, freq="h", inclusive="left").astype("datetime64[ns, UTC]")


def encode(cells, hours, cell_index: pd.Index, hour_index: pd.DatetimeIndex) -> np.ndarray:
    ci = cell_index.get_indexer(cells)
    hi = hour_index.get_indexer(pd.DatetimeIndex(utc(hours)))
    assert (ci >= 0).all() and (hi >= 0).all(), "key outside the cell or hour grid"
    return ci.astype(np.int64) * len(hour_index) + hi.astype(np.int64)


def _sample_keys(rng, total: int, n: int, exclude: np.ndarray | None) -> np.ndarray:
    n_ex = 0 if exclude is None else len(exclude)
    if n + n_ex > total:
        raise ValueError(f"cannot draw {n} keys from {total} with {n_ex} excluded")
    out = np.empty(0, dtype=np.int64)
    while len(out) < n:
        k = rng.integers(0, total, size=int((n - len(out)) * 1.3) + 100, dtype=np.int64)
        out = np.unique(np.concatenate([out, k]))
        if exclude is not None:
            out = out[~np.isin(out, exclude)]
    return rng.permutation(out)[:n]          # unique set permuted then cut = uniform subset


def _decode(keys: np.ndarray, cell_ids: np.ndarray, hours: pd.DatetimeIndex) -> pd.DataFrame:
    n_h = len(hours)
    return pd.DataFrame({"cell": cell_ids[keys // n_h], "hour_utc": hours[keys % n_h]})


def positives_in(split: str, crashes: pd.DataFrame, cell_ids, bounds: dict, log=print) -> pd.DataFrame:
    """crashes: cell, hour_utc (one row per incident). Unique positive cell-hours inside the split window."""
    a, b = bounds[split]
    c = crashes[["cell", "hour_utc"]].copy()
    c["hour_utc"] = utc(c["hour_utc"])
    n0 = len(c)
    c = c[(c.hour_utc >= a) & (c.hour_utc < b) & c.cell.isin(cell_ids)].drop_duplicates()
    log(f"{split}: {len(c)} positive cell-hours (from {n0} incident rows before window/cell filter)")
    return c.reset_index(drop=True)


def training_table(cell_ids, crashes, bounds, ratio=7, seed=42, log=print) -> pd.DataFrame:
    """Positives plus `ratio` uniform negatives per positive, sampled inside each split's own window."""
    rng = np.random.default_rng(seed)
    cell_ids = np.asarray(cell_ids)
    idx = pd.Index(cell_ids)
    parts = []
    for split in ("train", "val", "test"):
        hours = hour_grid(bounds, split)
        pos = positives_in(split, crashes, cell_ids, bounds, log)
        pk = encode(pos["cell"], pos["hour_utc"], idx, hours)
        nk = _sample_keys(rng, len(cell_ids) * len(hours), ratio * len(pos), exclude=pk)
        neg = _decode(nk, cell_ids, hours)
        parts += [pos.assign(y=1, split=split), neg.assign(y=0, split=split)]
    return pd.concat(parts, ignore_index=True)


def uniform_cell_hours(cell_ids, hours: pd.DatetimeIndex, n: int, seed: int) -> pd.DataFrame:
    """Uniform draw of cell-hours with NO exclusions and NO label lookup. Used for the scoring reference."""
    rng = np.random.default_rng(seed)
    cell_ids = np.asarray(cell_ids)
    keys = _sample_keys(rng, len(cell_ids) * len(hours), n, exclude=None)
    return _decode(keys, cell_ids, hours)


def weighted_eval_set(cell_ids, split: str, crashes, bounds, m: int, seed: int, log=print):
    """All positives (weight 1) plus m uniform negatives, each weighted by (N_neg_population / m).
    Weighted metrics on this set are unbiased estimates of metrics over ALL cell-hours in the split."""
    rng = np.random.default_rng(seed)
    cell_ids = np.asarray(cell_ids)
    hours = hour_grid(bounds, split)
    pos = positives_in(split, crashes, cell_ids, bounds, log)
    pk = encode(pos["cell"], pos["hour_utc"], pd.Index(cell_ids), hours)
    total = len(cell_ids) * len(hours)
    neg = _decode(_sample_keys(rng, total, m, exclude=pk), cell_ids, hours)
    w_neg = (total - len(pos)) / m
    df = pd.concat([pos.assign(y=1, w=1.0), neg.assign(y=0, w=w_neg)], ignore_index=True)
    log(f"{split}: population cell-hours={total}, positives={len(pos)}, base rate={len(pos)/total:.6f}, neg weight={w_neg:.2f}")
    return df, total
