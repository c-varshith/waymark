"""Read-only three-client localhost WebSocket replay check."""
import asyncio
import json

import requests
from websockets.asyncio.client import connect

BASE = "http://127.0.0.1:8000"
WS = "ws://127.0.0.1:8000/ws/risk"


async def watch(number, socket):
    raw = await asyncio.wait_for(socket.recv(), timeout=20)
    first = json.loads(raw)
    if first["type"] != "snapshot":
        raise RuntimeError(f"client {number} received {first}")
    weather = first["scores"]["weather"]
    print(f"client={number} first={first['type']} snapshot_id={first['snapshot_id']} bytes={len(raw.encode())} "
          f"score_rows={len(first['scores']['scores'])} care_gap_count={first['care_gaps']['care_gap_count']} "
          f"weather.source={weather['source']} weather.is_live={weather['is_live']}", flush=True)
    end = asyncio.get_running_loop().time() + 70
    while True:
        raw = await asyncio.wait_for(socket.recv(), timeout=max(.01, end - asyncio.get_running_loop().time()))
        message = json.loads(raw)
        if message["type"] == "heartbeat" and number == 1:
            print("heartbeat sample:", json.dumps(message), flush=True)
        if message["type"] == "snapshot" and message["snapshot_id"] > first["snapshot_id"]:
            print(f"client={number} next={message['type']} snapshot_id={message['snapshot_id']} bytes={len(raw.encode())}", flush=True)
            return


async def main():
    before = requests.get(BASE + "/api/health", timeout=10).json()["weather"]["request_count"]
    async with connect(WS) as a, connect(WS) as b, connect(WS) as c:
        await asyncio.gather(watch(1, a), watch(2, b), watch(3, c))
    after = requests.get(BASE + "/api/health", timeout=10).json()["weather"]["request_count"]
    print(f"weather request_count before={before} after={after} equal={before == after}")
    if before != after:
        raise RuntimeError("weather request count changed during WebSocket check")


if __name__ == "__main__":
    asyncio.run(main())
