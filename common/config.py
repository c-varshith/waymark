"""Paths and region config shared by every pipeline step."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
REPORTS = ROOT / "reports"
CONFIG = ROOT / "config" / "regions.json"


def load_region(name: str = "houston") -> dict:
    cfg = json.loads(CONFIG.read_text())
    region = dict(cfg[name])
    region["name"] = name
    region["h3_res"] = cfg["h3_res"]
    return region


def split_for_year(year: int) -> str:
    """Time split from the plan: train 2016-2020, validation 2021, test 2022."""
    if year <= 2020:
        return "train"
    if year == 2021:
        return "val"
    if year == 2022:
        return "test"
    return "outside"
