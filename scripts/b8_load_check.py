"""Run a five-minute localhost load check with replay weather and no fetches."""
import asyncio
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
import websockets

ROOT = Path(__file__).resolve().parents[1]
PORT = 18762
BASE = f'http://127.0.0.1:{PORT}'


def sockets(pid):
    total = 0
    for p in Path(f'/proc/{pid}/fd').iterdir():
        try:
            total += os.readlink(p).startswith('socket:')
        except FileNotFoundError:
            pass
    return total


def rss_kib(pid):
    for line in Path(f'/proc/{pid}/status').read_text().splitlines():
        if line.startswith('VmRSS:'):
            return int(line.split()[1])
    raise RuntimeError('VmRSS missing')


async def main():
    with tempfile.TemporaryDirectory(prefix='waymark-load-') as td:
        env = {**os.environ, 'WAYMARK_NO_WEATHER_REFRESH': '1', 'OMP_NUM_THREADS': '1',
               'WAYMARK_WEATHER_SOURCE': f'replay_shifted:{ROOT}/summaries/open_meteo_raw_response.json',
               'WAYMARK_ACTION_DB': str(Path(td) / 'actions.db')}
        env.pop('WAYMARK_MODE', None)
        log = open(Path(td) / 'server.log', 'w+')
        process = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'api.main:app', '--host', '127.0.0.1',
                                    '--port', str(PORT)], cwd=ROOT, env=env, stdout=log, stderr=log)
        clients = []
        readers = []
        try:
            async with httpx.AsyncClient(timeout=10) as http:
                deadline = time.monotonic() + 30
                while True:
                    if process.poll() is not None:
                        log.seek(0)
                        raise RuntimeError(log.read())
                    try:
                        health = (await http.get(BASE + '/api/health')).json()
                        if health['status'] == 'ok':
                            break
                    except (httpx.HTTPError, ValueError):
                        pass
                    if time.monotonic() > deadline:
                        raise RuntimeError('server startup timed out')
                    await asyncio.sleep(.2)
                before_requests = health['weather']['request_count']
                baseline_sockets = sockets(process.pid)
                for _ in range(20):
                    ws = await websockets.connect(f'ws://127.0.0.1:{PORT}/ws/risk', origin='http://127.0.0.1:8000')
                    message = json.loads(await asyncio.wait_for(ws.recv(), 10))
                    if message['type'] != 'snapshot':
                        raise RuntimeError(f'initial WS message: {message}')
                    clients.append(ws)
                    async def drain(socket):
                        async for payload in socket:
                            item = json.loads(payload)
                            if item.get('type') == 'snapshot' and item['scores']['mode'] != 'live':
                                raise RuntimeError('unexpected non-live WS snapshot')
                    readers.append(asyncio.create_task(drain(ws)))
                start = time.monotonic()
                rss = []
                polls = 0
                while time.monotonic() - start < 300:
                    response = await http.get(BASE + '/api/snapshot/meta')
                    response.raise_for_status()
                    polls += 1
                    rss.append(rss_kib(process.pid))
                    await asyncio.sleep(min(10, max(0, 300 - (time.monotonic() - start))))
                elapsed = time.monotonic() - start
                after_requests = (await http.get(BASE + '/api/health')).json()['weather']['request_count']
                for ws in clients:
                    await ws.close()
                clients.clear()
                await asyncio.gather(*readers)
                await http.aclose()
                deadline = time.monotonic() + 5
                while sockets(process.pid) > baseline_sockets and time.monotonic() < deadline:
                    await asyncio.sleep(.1)
                after_sockets = sockets(process.pid)
                print(json.dumps({'duration_seconds': round(elapsed, 2), 'ws_clients': 20, 'polls': polls,
                    'weather_requests_before': before_requests, 'weather_requests_after': after_requests,
                    'socket_baseline': baseline_sockets, 'socket_after': after_sockets,
                    'rss_kib_initial': rss[0], 'rss_kib_final': rss[-1], 'rss_kib_min': min(rss),
                    'rss_kib_max': max(rss)}), flush=True)
                if before_requests != after_requests or after_sockets > baseline_sockets:
                    raise RuntimeError('request counter or socket cleanup check failed')
        finally:
            for ws in clients:
                await ws.close()
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            log.close()


if __name__ == '__main__':
    asyncio.run(main())
