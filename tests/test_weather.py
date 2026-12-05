import copy, json, unittest
from pathlib import Path
import pandas as pd
import requests
from api import weather as W

ROOT = Path(__file__).resolve().parents[1]
RAW = json.loads((ROOT / "summaries" / "open_meteo_raw_response.json").read_text())
REQ = json.loads((ROOT / "summaries" / "open_meteo_request.json").read_text())


class Resp:
    def __init__(self, obj): self.obj = obj
    def raise_for_status(self): pass
    def json(self): return self.obj


class Clock:
    def __init__(self): self.t = 1_000_000.0
    def __call__(self): return self.t


class T(unittest.TestCase):
    def test_request_matches_saved_request(self):
        self.assertEqual(W.request_params(), REQ["parameters"])

    def test_parse_saved_response(self):
        f = W.parse_payload(RAW)
        self.assertEqual(list(f.columns), ["hour_utc", "temp", "humidity", "precip", "cloud", "wind"])
        self.assertEqual(len(f), 72)
        self.assertEqual(str(f["hour_utc"].dt.tz), "UTC")

    def test_rejects_bad_units_nulls_offset(self):
        bad = copy.deepcopy(RAW); bad["hourly_units"]["wind_speed_10m"] = "m/s"
        with self.assertRaises(ValueError): W.parse_payload(bad)
        bad = copy.deepcopy(RAW); bad["hourly"]["temperature_2m"][3] = None
        with self.assertRaises(ValueError): W.parse_payload(bad)
        bad = copy.deepcopy(RAW); bad["utc_offset_seconds"] = 19800
        with self.assertRaises(ValueError): W.parse_payload(bad)
        bad = copy.deepcopy(RAW); bad["hourly"]["temperature_2m"][0] = 200.0
        with self.assertRaises(ValueError): W.parse_payload(bad)

    def test_retry_with_backoff_then_success(self):
        calls, sleeps = [], []
        def get(url, params, timeout):
            calls.append(1)
            if len(calls) < 3: raise requests.ConnectionError("down")
            return Resp(RAW)
        c = W.WeatherClient(get=get, sleep=sleeps.append, clock=Clock())
        self.assertTrue(c.refresh())
        self.assertEqual((len(calls), len(sleeps), c.attempts_last_refresh), (3, 2, 3))
        self.assertTrue(1.5 < sleeps[0] < 2.5 and 3.0 < sleeps[1] < 5.0)

    def test_total_failure_keeps_old_data_and_goes_stale(self):
        clock = Clock(); state = {"ok": True}
        def get(url, params, timeout):
            if state["ok"]: return Resp(RAW)
            raise requests.Timeout("slow")
        c = W.WeatherClient(get=get, sleep=lambda s: None, clock=clock)
        self.assertFalse(c.available()); self.assertTrue(c.is_stale())
        self.assertTrue(c.refresh()); self.assertFalse(c.is_stale())
        state["ok"] = False; clock.t += 1799
        self.assertFalse(c.refresh()); self.assertTrue(c.available()); self.assertFalse(c.is_stale())
        self.assertEqual(c.attempts_last_refresh, 5); self.assertIn("Timeout", c.last_error)
        clock.t += 2
        self.assertTrue(c.is_stale()); self.assertTrue(c.status()["stale"])

    def test_next_hours(self):
        f = W.parse_payload(RAW)
        out = W.next_hours(f, pd.Timestamp("2026-12-05 16:11:10", tz="UTC"), 3)
        self.assertEqual([t.hour for t in out["hour_utc"]], [17, 18, 19])
        with self.assertRaises(ValueError):
            W.next_hours(f, pd.Timestamp("2026-12-06 22:30", tz="UTC"), 3)

    def test_429_waits_and_does_not_rapid_retry(self):
        class Limited:
            status_code = 429
            headers = {"Retry-After": "22778"}
            def json(self): return {"reason": "Daily API request limit exceeded."}
        clock = Clock(); calls = []; sleeps = []
        def get(*args, **kwargs): calls.append(1); return Limited()
        c = W.WeatherClient(get=get, sleep=sleeps.append, clock=clock)
        self.assertFalse(c.refresh())
        self.assertEqual((len(calls), c.request_count, c.attempts_last_refresh, sleeps), (1, 1, 1, []))
        self.assertEqual(c.status()["rate_limit"]["wait_seconds"], 22778)
        self.assertIn("Daily API", c.status()["rate_limit"]["reason"])
        self.assertEqual(c.status()["last_429_reason"], "Daily API request limit exceeded.")
        self.assertIsNotNone(c.status()["rate_limited_until_utc"])
        self.assertFalse(c.refresh())
        self.assertEqual(c.request_count, 1)
        clock.t += 22778
        self.assertFalse(c.refresh())
        self.assertEqual(c.request_count, 2)

    def test_daily_and_short_429_retry_caps(self):
        class Limited:
            status_code = 429
            headers = {"Retry-After": "50000"}
            def __init__(self, reason): self.reason = reason
            def json(self): return {"reason": self.reason}
        for reason, expected in (("DAILY quota exceeded", 28800), ("Minutely quota exceeded", 900)):
            clock = Clock()
            c = W.WeatherClient(get=lambda *a, **k: Limited(reason), clock=clock)
            self.assertFalse(c.refresh())
            self.assertEqual(c.request_count, 1)
            self.assertEqual(c.status()["rate_limit"]["wait_seconds"], expected)
            self.assertEqual(c.next_attempt_at, clock.t + expected)

    def test_cache_saves_original_fetch_time_and_ages(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "weather_last.json"
            clock = Clock()
            client = W.WeatherClient(get=lambda *a, **k: Resp(RAW), clock=clock, cache_path=path)
            self.assertTrue(client.refresh())
            self.assertTrue(path.exists())
            clock.t += 100
            restored = W.WeatherClient(clock=clock, cache_path=path)
            self.assertTrue(restored.available())
            self.assertTrue(restored.status()["loaded_from_cache"])
            self.assertEqual(restored.age_s(), 100)
            clock.t += 1701
            self.assertTrue(restored.is_stale())

    def test_fresh_cache_delays_startup_fetch(self):
        import asyncio, tempfile
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            clock = Clock(); path = Path(d) / "cache.json"
            c = W.WeatherClient(get=lambda *a, **k: Resp(RAW), clock=clock, cache_path=path)
            self.assertTrue(c.refresh())
            clock.t += 100
            calls = []
            restored = W.WeatherClient(get=lambda *a, **k: calls.append(1), clock=clock, cache_path=path)
            async def stop_after_sleep(seconds):
                self.assertEqual(seconds, 500)
                raise asyncio.CancelledError()
            with patch.object(W.asyncio, "sleep", stop_after_sleep):
                with self.assertRaises(asyncio.CancelledError): asyncio.run(restored.run_forever())
            self.assertEqual(calls, [])

    def test_replay_shifted_covers_current_hour_and_is_labelled(self):
        now = pd.Timestamp("2027-03-12 17:20", tz="UTC")
        c = W.WeatherClient(clock=lambda: now.timestamp(), source=f"replay_shifted:{ROOT / 'summaries/open_meteo_raw_response.json'}")
        self.assertIn(now.floor("h"), set(c.frame.hour_utc))
        self.assertEqual(c.status()["source"], "replay_shifted")
        self.assertFalse(c.status()["is_live"])
        self.assertEqual(c.request_count, 0)

    def test_replay_refresh_stays_fresh_after_simulated_30_minutes(self):
        import asyncio
        from unittest.mock import patch
        clock = Clock()
        c = W.WeatherClient(clock=clock, source=f"replay_shifted:{ROOT / 'summaries/open_meteo_raw_response.json'}")
        start = clock.t
        calls = []
        async def advance(seconds):
            clock.t += seconds
            calls.append(seconds)
            if len(calls) == 4:
                raise asyncio.CancelledError()
        with patch.object(W.asyncio, "sleep", advance):
            with self.assertRaises(asyncio.CancelledError):
                asyncio.run(c.run_forever())
        assert clock.t - start > 1800
        assert not c.is_stale() and c.age_s() <= 600
        assert c.status()["source"] == "replay_shifted" and c.status()["is_live"] is False
        assert c.request_count == 0


if __name__ == "__main__":
    unittest.main(verbosity=2)
