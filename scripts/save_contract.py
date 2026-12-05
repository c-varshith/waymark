"""Capture real local API shapes with the saved, explicitly labelled replay weather."""
from __future__ import annotations

import json
import os
import time
import tempfile
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import api.main as api
import api.hosting as hosting
from common.config import ROOT

CONTRACT_DIR = ROOT / "docs" / "contract"
REPLAY = ROOT / "summaries" / "open_meteo_raw_response.json"


def capture_contracts():
    env = {"WAYMARK_NO_WEATHER_REFRESH": "1", "WAYMARK_WEATHER_SOURCE": f"replay_shifted:{REPLAY}"}
    temp_db = tempfile.TemporaryDirectory(prefix="waymark-contract-")
    env["WAYMARK_ACTION_DB"] = str(Path(temp_db.name) / "waymark.db")
    previous_state, previous_heartbeat = api.STATE, api.WS_HEARTBEAT_SECONDS
    try:
        with patch.dict(os.environ, env):
            os.environ.pop("WAYMARK_MODE", None)
            api.STATE = api.State()
            api.WS_HEARTBEAT_SECONDS = .1
            with TestClient(api.app) as client:
                deadline = time.monotonic() + 15
                while not (api.STATE.worker and api.STATE.worker.snapshot):
                    if time.monotonic() >= deadline:
                        raise RuntimeError("real replay model snapshot unavailable")
                    time.sleep(.02)
                result = {}
                for name, path in (("health", "/api/health"), ("cells", "/api/cells"),
                                   ("scores", "/api/scores"), ("care_gaps", "/api/care-gaps"),
                                   ("hospitals", "/api/hospitals"), ("snapshot_meta", "/api/snapshot/meta"),
                                   ("model_card", "/api/model/card")):
                    response = client.get(path)
                    response.raise_for_status()
                    payload = response.json()
                    if name == "cells":
                        payload["feature_count"] = len(payload["features"])
                        payload["features"] = payload["features"][:3]
                    elif name in ("scores", "care_gaps"):
                        key = "scores" if name == "scores" else "cells"
                        payload["row_count"] = len(payload[key])
                        payload[key] = payload[key][:5]
                    result[name] = payload
                openapi = client.get("/openapi.json")
                openapi.raise_for_status()
                result["openapi"] = openapi.json()
                for name, path in (("swagger_html", "/docs"), ("redoc_html", "/redoc"),
                                   ("oauth_redirect_html", "/docs/oauth2-redirect")):
                    response = client.get(path)
                    response.raise_for_status()
                    result[name] = "\n".join(line.rstrip() for line in response.text.splitlines()).rstrip() + "\n"
                with patch.object(hosting, "STATIC_DIR", Path(temp_db.name) / "missing-dist"):
                    response = client.get("/")
                    if response.status_code != 503:
                        raise RuntimeError("missing frontend did not return 503")
                    result["frontend_missing"] = response.json()
                heads = {}
                for path in ("/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"):
                    response = client.head(path)
                    heads[path] = {"status": response.status_code, "content_type": response.headers.get("content-type")}
                with patch.object(hosting, "STATIC_DIR", Path(temp_db.name) / "missing-dist"):
                    response = client.head("/")
                    heads["/"] = {"status": response.status_code, "content_type": response.headers.get("content-type")}
                result["framework_head"] = heads
                cell = result["scores"]["scores"][0]["cell"]
                response = client.get(f"/api/explain/{cell}")
                response.raise_for_status()
                result["explain"] = response.json()
                for name, path in (("scenario_profile", "/api/scenario/profile"),
                                   ("scenario_presets", "/api/scenario/presets")):
                    response = client.get(path)
                    response.raise_for_status()
                    result[name] = response.json()
                hour = result["scenario_profile"]["hours"][0]["hour_utc"]
                for name, path in (("scenario_scores", "/api/scores"),
                                   ("scenario_care_gaps", "/api/care-gaps"),
                                   ("scenario_explain", f"/api/explain/{cell}")):
                    response = client.get(path, params={"at": hour})
                    response.raise_for_status()
                    payload = response.json()
                    if name in ("scenario_scores", "scenario_care_gaps"):
                        key = "scores" if name == "scenario_scores" else "cells"
                        payload["row_count"] = len(payload[key])
                        payload[key] = payload[key][:5]
                    result[name] = payload
                for name, params in (("report_live", {}), ("report_scenario", {"at": hour})):
                    path = f"/api/report/{cell}"
                    response = client.get(path, params=params)
                    response.raise_for_status()
                    result[name] = response.json()
                    markdown = client.get(path, params={**params, "format": "md"})
                    markdown.raise_for_status()
                    result[name + "_md"] = markdown.text
                action_data = {"cell": cell, "area_label": "Demo district", "category": "signage",
                               "title": "Demo sign review", "description": "Rehearsal item", "is_demo": True}
                role = {"X-Demo-Role": "authority"}
                created = client.post("/api/actions", json=action_data, headers=role)
                created.raise_for_status()
                result["action_create"] = created.json()
                action_id = created.json()["action"]["id"]
                for name, method, path, kwargs in (
                    ("action_get", "get", f"/api/actions/{action_id}", {"headers": role}),
                    ("action_list", "get", "/api/actions", {"headers": role}),
                    ("action_patch", "patch", f"/api/actions/{action_id}", {"headers": role, "json": {"status": "in_progress"}}),
                    ("action_public", "get", "/api/public/actions", {})):
                    response = getattr(client, method)(path, **kwargs)
                    response.raise_for_status()
                    result[name] = response.json()
                response = client.get("/api/actions")
                if response.status_code != 403:
                    raise RuntimeError("missing demo role did not return 403")
                result["action_error"] = response.json()
                changes = client.get("/api/changes")
                changes.raise_for_status()
                result["changes"] = changes.json()
                with client.websocket_connect("/ws/risk") as websocket:
                    for _ in range(20):
                        message = websocket.receive_json()
                        if message["type"] in ("snapshot", "heartbeat"):
                            result["ws_" + message["type"]] = message
                        if "ws_snapshot" in result and "ws_heartbeat" in result:
                            break
                if "ws_snapshot" not in result or "ws_heartbeat" not in result:
                    raise RuntimeError("WebSocket snapshot or heartbeat unavailable")
                os.environ["WAYMARK_DEV"] = "1"
                tick = client.post("/api/dev/tick", params={"hours": 1})
                tick.raise_for_status()
                result["dev_tick"] = tick.json()
                os.environ["WAYMARK_MODE"] = "fixture"
                with client.websocket_connect("/ws/risk") as websocket:
                    result["ws_status"] = websocket.receive_json()
                if result["ws_status"].get("state") != "fixture":
                    raise RuntimeError("WebSocket fixture status not labelled")
                return result
    finally:
        api.STATE, api.WS_HEARTBEAT_SECONDS = previous_state, previous_heartbeat
        temp_db.cleanup()


def main():
    contracts = capture_contracts()
    CONTRACT_DIR.mkdir(parents=True, exist_ok=True)
    for name, payload in contracts.items():
        suffix = ".md" if name.endswith("_md") else ".html" if name.endswith("_html") else ".json"
        stem = name.removesuffix("_md").removesuffix("_html")
        (CONTRACT_DIR / f"{stem}{suffix}").write_text(payload if suffix != ".json" else json.dumps(payload, indent=2) + "\n")
        print(f"wrote {CONTRACT_DIR / (stem + suffix)}")
    print(f"contracts: {len(contracts)}; scoring uses saved replay weather, labelled in each response")


if __name__ == "__main__":
    main()
