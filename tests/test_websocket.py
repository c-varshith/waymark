import asyncio
import contextlib
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import api.main as api
from api.ws_hub import SnapshotHub

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def state(monkeypatch):
    monkeypatch.setenv("WAYMARK_NO_WEATHER_REFRESH", "1")
    monkeypatch.setenv("WAYMARK_WEATHER_SOURCE", f"replay_shifted:{ROOT / 'summaries/open_meteo_raw_response.json'}")
    monkeypatch.delenv("WAYMARK_MODE", raising=False)
    state = api.State()
    monkeypatch.setattr(api, "STATE", state)
    return state


def wait_snapshot(state):
    end = time.monotonic() + 10
    while time.monotonic() < end:
        if state.worker and state.worker.snapshot:
            return
        time.sleep(.02)
    pytest.fail("worker snapshot not available")


def receive_type(ws, kind, after=-1):
    for _ in range(10):
        message = ws.receive_json()
        if message["type"] == kind and message.get("snapshot_id", 0) > after:
            return message
    pytest.fail(f"no {kind} message after {after}")


def test_first_message_matches_rest_and_meta(state):
    with TestClient(api.app) as client:
        wait_snapshot(state)
        with client.websocket_connect("/ws/risk") as ws:
            msg = ws.receive_json()
            scores = client.get("/api/scores").json()
            care = client.get("/api/care-gaps").json()
            assert msg["schema"] == 1 and msg["type"] == "snapshot"
            assert msg["snapshot_id"] == scores["snapshot_id"] == care["snapshot_id"]
            assert msg["scores"] == scores and msg["care_gaps"] == care
            meta = client.get("/api/snapshot/meta")
            assert meta.status_code == 200 and meta.json()["snapshot_id"] == msg["snapshot_id"]
            assert {"hospital_name", "hospital_emergency", "hospital_km"} <= set(care["cells"][0])
        assert len(state.hub.clients) == 0


def test_new_snapshot_reaches_two_clients(state):
    with TestClient(api.app) as client:
        wait_snapshot(state)
        with client.websocket_connect("/ws/risk") as a, client.websocket_connect("/ws/risk") as b:
            initial_a, initial_b = a.receive_json(), b.receive_json()
            first = max(initial_a["snapshot_id"], initial_b["snapshot_id"])
            client.portal.call(state.worker.score_once)
            msg_a, msg_b = receive_type(a, "snapshot", first), receive_type(b, "snapshot", first)
            assert msg_a["snapshot_id"] == msg_b["snapshot_id"] == first + 1
        assert len(state.hub.clients) == 0


def test_degraded_missing_and_stale_send_status_without_scores(state):
    with TestClient(api.app) as client:
        wait_snapshot(state)
        state.weather.frame = None
        with client.websocket_connect("/ws/risk") as ws:
            msg = ws.receive_json()
            assert msg["type"] == "status" and msg["state"] == "degraded" and "scores" not in msg
        assert client.get("/api/scores").status_code == 503


def test_stale_transition_sends_status_without_scores(state):
    with TestClient(api.app) as client:
        wait_snapshot(state)
        with client.websocket_connect("/ws/risk") as ws:
            assert ws.receive_json()["type"] == "snapshot"
            state.weather.fetched_at = time.time() - 1900
            for _ in range(5):
                msg = ws.receive_json()
                if msg["type"] == "status" and msg["state"] == "degraded":
                    break
            assert msg["type"] == "status" and msg["state"] == "degraded"
            assert msg["weather"]["stale"] is True and "scores" not in msg


def test_bad_origin_and_max_clients(state):
    with TestClient(api.app) as client:
        wait_snapshot(state)
        with pytest.raises(WebSocketDisconnect) as exc:
            with client.websocket_connect("/ws/risk", headers={"origin": "https://bad.example"}):
                pass
        assert exc.value.code == 1008
        with contextlib.ExitStack() as stack:
            for _ in range(20):
                stack.enter_context(client.websocket_connect("/ws/risk"))
            with pytest.raises(WebSocketDisconnect) as exc:
                with client.websocket_connect("/ws/risk"):
                    pass
            assert exc.value.code == 1013
        assert len(state.hub.clients) == 0


def test_latest_wins_without_blocking():
    async def run():
        hub = SnapshotHub()
        q = hub.register()
        hub.publish({"id": 1})
        hub.publish({"id": 2})
        assert q.qsize() == 1 and (await q.get())["id"] == 2
    asyncio.run(run())


def test_cancelled_accept_releases_registered_capacity(state):
    class CancelledSocket:
        headers = {}

        async def accept(self):
            raise asyncio.CancelledError()

    async def run():
        with pytest.raises(asyncio.CancelledError):
            await api.risk_websocket(CancelledSocket())
        assert len(state.hub.clients) == 0
        slots = [state.hub.register() for _ in range(20)]
        assert all(slot is not None for slot in slots)
        assert state.hub.register() is None
        for slot in slots:
            state.hub.unregister(slot)
        assert len(state.hub.clients) == 0

    asyncio.run(run())


def test_fixture_status_and_no_snapshot_meta_503(state, monkeypatch):
    monkeypatch.setenv("WAYMARK_MODE", "fixture")
    with TestClient(api.app) as client:
        assert client.get("/api/snapshot/meta").status_code == 503
        with client.websocket_connect("/ws/risk") as ws:
            msg = ws.receive_json()
            assert msg["type"] == "status" and msg["state"] == "fixture" and "scores" not in msg


def test_heartbeat_and_no_extra_weather_requests(state, monkeypatch):
    monkeypatch.setattr(api, "WS_HEARTBEAT_SECONDS", .05)
    with TestClient(api.app) as client:
        wait_snapshot(state)
        before = state.weather.request_count
        with client.websocket_connect("/ws/risk") as ws:
            initial = ws.receive_json()
            assert initial["type"] == "snapshot"
            heartbeat = receive_type(ws, "heartbeat")
            assert heartbeat["schema"] == 1 and heartbeat["snapshot_id"] == initial["snapshot_id"]
        assert state.weather.request_count == before
