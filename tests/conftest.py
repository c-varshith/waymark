"""Shared gate for tests needing optional full-pipeline data."""
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def pytest_runtest_setup(item):
    marker = item.get_closest_marker('full_data')
    if marker is None:
        return
    missing = [str(name) for name in marker.args if not (ROOT / name).is_file()]
    if missing:
        reason = 'full-pipeline data missing: ' + ', '.join(missing)
        if os.environ.get('WAYMARK_REQUIRE_FULL_DATA') == '1':
            pytest.fail(reason, pytrace=False)
        pytest.skip(reason)
