"""Risk percentile and artifact loading with hash and schema verification."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import numpy as np
import lightgbm as lgb
from common.features import FEATURES


def sha256(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def risk_percentile(ref: np.ndarray, p: np.ndarray) -> np.ndarray:
    """Relative index 0-100: share of reference cell-hours whose raw score is <= p. NOT a probability."""
    return 100.0 * np.searchsorted(ref, p, side="right") / len(ref)


def load_artifacts(art_dir="models/houston"):
    d = Path(art_dir)
    man = json.loads((d / "artifact_manifest.json").read_text())
    for name, digest in man["sha256"].items():
        if sha256(d / name) != digest:
            raise RuntimeError(f"hash mismatch for {name}; refusing to score")
    schema = json.loads((d / "feature_schema.json").read_text())
    if schema["features"] != FEATURES:
        raise RuntimeError("feature schema differs from common.features.FEATURES; refusing to score")
    booster = lgb.Booster(model_file=str(d / "model.txt"))
    if booster.feature_name() != FEATURES:
        raise RuntimeError("model feature names differ from FEATURES; refusing to score")
    ref = np.load(d / "reference.npy")
    if not np.all(np.diff(ref) >= 0):
        raise RuntimeError("reference.npy is not sorted")
    return booster, ref, schema, man
