import shutil
import subprocess
from pathlib import Path

import pytest

from common.config import ROOT


@pytest.fixture
def sandbox_repo(tmp_path):
    files = ["scripts/check_protected.sh", "models/houston/threshold.json", "config/regions.json",
             "data/processed/cells_train.parquet", "data/processed/hospitals_houston.parquet"]
    for name in files:
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, target)
    def git(*args):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)
    git("init", "-q")
    git("add", "config/regions.json")
    git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "baseline")
    return tmp_path


def check(root):
    return subprocess.run(["bash", "scripts/check_protected.sh"], cwd=root, capture_output=True, text=True)


def test_protected_check_accepts_clean_inputs(sandbox_repo):
    result = check(sandbox_repo)
    assert result.returncode == 0 and result.stdout.rstrip().endswith("OK")


def test_protected_check_rejects_threshold_edit(sandbox_repo):
    with (sandbox_repo / "models/houston/threshold.json").open("a") as f:
        f.write(" ")
    assert check(sandbox_repo).returncode != 0


def test_protected_check_rejects_region_diff(sandbox_repo):
    with (sandbox_repo / "config/regions.json").open("a") as f:
        f.write(" ")
    assert check(sandbox_repo).returncode != 0
