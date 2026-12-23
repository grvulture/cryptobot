import asyncio
import json
import os
import tempfile
import unittest
try:
    import pandas, ta
    HAS_STRATEGY_DEPS = True
except Exception:
    HAS_STRATEGY_DEPS = False
from datetime import datetime, timedelta, timezone

from backend.research.decision_log import SignalAction
from backend.research.decision_log import classify_data_quality, DataState
from backend.research.shadow_runner import (
    _convert_rows,
    SUPPORTED_STRATEGIES,
    EXCLUDED_STRATEGIES,
    ShadowRunner,
    ShadowRunnerConfig,
    ShadowResearchSink,
    _interval_seconds,
)


def utc(ts):
    return datetime.fromisoformat(ts).replace(tzinfo=timezone.utc)


class FakeClient:
    def __init__(self, candles=None, ticker=None, candle_error=None, ticker_error=None):
        self._candles = candles
        self._ticker = ticker
        self._candle_error = candle_error
        self.ticker_calls = []
        self._ticker_error = ticker_error
        self.order_calls = []

    async def get_candles(self, symbol, interval, limit=None):
        if self._candle_error:
            raise RuntimeError(self._candle_error)
        if limit is not None:
            return [list(r) for r in self._candles[:limit]]
        return [list(r) for r in self._candles]

    async def get_ticker(self, symbol):
        self.ticker_calls.append(symbol)
        if self._ticker_error:
            raise RuntimeError(self._ticker_error)
        return self._ticker

    async def place_market_order(self, *a, **k):
        self.order_calls.append((a, k))
        raise AssertionError("order placement must never be called")

    async def cancel_order(self, *a, **k):
        self.order_calls.append((a, k))
        raise AssertionError("order cancellation must never be called")


def make_rows(n=30, start=1000000000, step=300):
    rows = []
    for i in range(n):
        ts = start + i * step
        price = 100.0 + i * 0.1
        rows.append([ts, price, price + 0.5, price + 1.0, price - 1.0, 1.0, 100.0])
    return rows


@unittest.skipUnless(HAS_STRATEGY_DEPS, "pandas/ta not installed")
class TestShadowRunnerBasics(unittest.TestCase):
    def test_supported_excludes_breakout(self):
        self.assertNotIn("breakout_momentum", SUPPORTED_STRATEGIES)
        self.assertIn("breakout_momentum", EXCLUDED_STRATEGIES)

    def test_interval_validation(self):
        with self.assertRaises(ValueError):
            _interval_seconds("5m")
        self.assertEqual(_interval_seconds("5min"), 300)

    def test_timeframe_mismatch_rejected(self):
        cfg = ShadowRunnerConfig(symbol="BTC-USDT", interval="5min", timestamp_unit="seconds")
        cfg.storage_path = os.path.join(tempfile.mkdtemp(), "test.jsonl")
        cfg.strategy_params["rsi_scalping"] = {"timeframe": "5m", "rsi_period": 2}
        client = FakeClient(candles=make_rows(5, start=1000000000), ticker={"price": "100"})
        runner = ShadowRunner(cfg, data_client=client)
        self.assertIsNotNone(runner.strategy_config_errors["rsi_scalping"])

    def test_single_cycle_evaluates_strategies(self):
        rows = make_rows(40)
        client = FakeClient(candles=rows, ticker={"price": "100"})
        cfg = ShadowRunnerConfig(symbol="BTC-USDT", interval="5min", candle_limit=40, timestamp_unit="seconds")
        cfg.storage_path = os.path.join(tempfile.mkdtemp(), "test.jsonl")
        cfg.strategy_params["rsi_scalping"]["rsi_period"] = 2
        cfg.strategy_params["bollinger_bands"]["period"] = 3
        cfg.strategy_params["ma_crossover"]["fast_period"] = 2
        cfg.strategy_params["ma_crossover"]["slow_period"] = 3
        fixed_now = datetime.fromtimestamp(rows[-1][0] + 600, tz=timezone.utc)
        runner = ShadowRunner(cfg, data_client=client, clock=lambda: fixed_now)
        res = asyncio.run(runner.run_cycle())
        self.assertEqual(len(res["decisions"]), 4)
        self.assertFalse(res["abstained"])
        self.assertEqual(client.order_calls, [])

    def test_no_worker_import(self):
        import backend.research.shadow_runner as m
        with open(m.__file__, encoding="utf-8") as f:
            src = f.read()
        self.assertNotIn("bot_worker", src)
        self.assertNotIn("start_worker", src)


@unittest.skipUnless(HAS_STRATEGY_DEPS, "pandas/ta not installed")
class TestRecordingExactInputs(unittest.TestCase):
    def test_recorded_window_matches_passed(self):
        rows = make_rows(10, start=1000000000)
        client = FakeClient(candles=rows, ticker={"price": "101.25"})
        cfg = ShadowRunnerConfig(symbol="BTC-USDT", interval="5min", candle_limit=10, timestamp_unit="seconds")
        cfg.storage_path = os.path.join(tempfile.mkdtemp(), "test.jsonl")
        cfg.strategy_params["rsi_scalping"]["rsi_period"] = 2
        cfg.strategy_params["bollinger_bands"]["period"] = 3
        cfg.strategy_params["ma_crossover"]["fast_period"] = 2
        cfg.strategy_params["ma_crossover"]["slow_period"] = 3
        tmp = tempfile.mkdtemp()
        sink_path = os.path.join(tmp, "decisions.jsonl")
        cfg.storage_path = sink_path
        fixed_now = datetime.fromtimestamp(rows[-1][0] + 600, tz=timezone.utc)
        runner = ShadowRunner(cfg, data_client=client, clock=lambda: fixed_now)
        res = asyncio.run(runner.run_cycle())
        with open(sink_path) as f:
            lines = [json.loads(x) for x in f if x.strip()]
        decs = [x for x in lines if x.get("decision_id")]
        self.assertEqual(len(decs), 4)
        for d in decs:
            self.assertEqual(d["last_price"], 101.25)
            cw = d["candle_window"]
            self.assertEqual(cw["count"], 10)


@unittest.skipUnless(HAS_STRATEGY_DEPS, "pandas/ta not installed")
class TestAbstentions(unittest.TestCase):
    def _run(self, rows, ticker=None, fixed_clock=True, **kw):
        client = FakeClient(candles=rows, ticker=ticker or {"price": "100"}, **kw)
        cfg = ShadowRunnerConfig(symbol="BTC-USDT", interval="5min", candle_limit=len(rows) if rows else 10, timestamp_unit="seconds")
        cfg.storage_path = os.path.join(tempfile.mkdtemp(), "test.jsonl")
        cfg.strategy_params["rsi_scalping"]["rsi_period"] = 2
        cfg.strategy_params["bollinger_bands"]["period"] = 3
        cfg.strategy_params["ma_crossover"]["fast_period"] = 2
        cfg.strategy_params["ma_crossover"]["slow_period"] = 3
        clock = None
        if rows and fixed_clock:
            try:
                last_ts = rows[-1][0]
                if isinstance(last_ts, (int, float, str)) and str(last_ts).isdigit():
                    clock = lambda ts=last_ts: datetime.fromtimestamp(int(ts) + 600, tz=timezone.utc)
            except Exception:
                clock = None
        runner = ShadowRunner(cfg, data_client=client, clock=clock) if clock else ShadowRunner(cfg, data_client=client)
        return asyncio.run(runner.run_cycle())

    def test_api_failure_abstains(self):
        res = self._run(None, candle_error="boom")
        self.assertTrue(res["abstained"])
        self.assertTrue(all(d.action == SignalAction.HOLD for d in res["decisions"]))

    def test_malformed_candle_abstains(self):
        rows = make_rows(10, start=1000000000)
        rows[3][3] = "bad"
        res = self._run(rows)
        self.assertTrue(res["abstained"])
        self.assertEqual(len(res["decisions"][0].extra["raw_candle_rows"]), 10)

    def test_malformed_first_row_runner_preserves_raw(self):
        rows = make_rows(10, start=1000000000)
        rows[0][3] = "bad"
        res = self._run(rows)
        self.assertTrue(res["abstained"])
        self.assertEqual(len(res["decisions"][0].extra["raw_candle_rows"]), 10)

    def test_malformed_last_row_runner_preserves_raw(self):
        rows = make_rows(10, start=1000000000)
        rows[-1][3] = "bad"
        res = self._run(rows)
        self.assertTrue(res["abstained"])
        self.assertEqual(len(res["decisions"][0].extra["raw_candle_rows"]), 10)

    def test_mixed_order_abstains(self):
        rows = make_rows(10, start=1000000000)
        rows[3], rows[4] = rows[4], rows[3]
        res = self._run(rows)
        self.assertTrue(res["abstained"])
        self.assertTrue(any("mixed" in r for r in res["abstention_reasons"]))

    def test_duplicate_timestamps_abstain(self):
        rows = make_rows(10, start=1000000000)
        rows[5][0] = rows[4][0]
        res = self._run(rows)
        self.assertTrue(res["abstained"])

    def test_gap_abstains(self):
        rows = make_rows(10, start=1000000000)
        rows[5][0] = rows[4][0] + 99999
        res = self._run(rows)
        self.assertTrue(res["abstained"])

    def test_stale_abstains(self):
        rows = make_rows(10, start=1000, step=300)
        res = self._run(rows, fixed_clock=False)
        self.assertTrue(res["abstained"])

    def test_forming_bar_excluded_not_abstain(self):
        now = datetime.now(timezone.utc).timestamp()
        start = int(now) - 100
        rows = make_rows(10, start=start, step=300)
        res = self._run(rows, fixed_clock=False)
        self.assertFalse(res["abstained"])
        d = res["decisions"][0]
        self.assertTrue(d.extra["forming_candle_excluded"])
        self.assertEqual(len(d.extra["strategy_input_rows"]), 9)

    def test_insufficient_history_abstains(self):
        rows = make_rows(3, start=1000000000)
        res = self._run(rows)
        self.assertTrue(res["abstained"])

    def test_ticker_failure_abstains(self):
        rows = make_rows(10, start=1000000000)
        res = self._run(rows, ticker_error="boom")
        self.assertTrue(res["abstained"])


@unittest.skipUnless(HAS_STRATEGY_DEPS, "pandas/ta not installed")
class TestIsolation(unittest.TestCase):
    def test_positions_isolated(self):
        rows = make_rows(40, start=1000000000)
        client = FakeClient(candles=rows, ticker={"price": "100"})
        cfg = ShadowRunnerConfig(symbol="BTC-USDT", interval="5min", candle_limit=40, timestamp_unit="seconds")
        cfg.storage_path = os.path.join(tempfile.mkdtemp(), "test.jsonl")
        cfg.strategy_params["rsi_scalping"]["rsi_period"] = 2
        cfg.strategy_params["bollinger_bands"]["period"] = 3
        cfg.strategy_params["ma_crossover"]["fast_period"] = 2
        cfg.strategy_params["ma_crossover"]["slow_period"] = 3
        runner = ShadowRunner(cfg, data_client=client)
        from backend.research.shadow_runner import ShadowPosition
        runner.positions["rsi_scalping"] = ShadowPosition(
            position_id="p1", strategy="rsi_scalping", session_id=runner.session_id,
            symbol="BTC-USDT", entry_reference_price=99.0, entry_time="2026-01-01T00:00:00+00:00"
        )
        asyncio.run(runner.run_cycle())
        self.assertIsNone(runner.positions["bollinger_bands"])
        self.assertIsNone(runner.positions["ma_crossover"])
        self.assertIsNone(runner.positions["grid_trading"])


@unittest.skipUnless(HAS_STRATEGY_DEPS, "pandas/ta not installed")
class TestSessionReset(unittest.TestCase):
    def test_new_runner_new_session(self):
        rows = make_rows(5, start=1000000000)
        client = FakeClient(candles=rows, ticker={"price": "100"})
        cfg1 = ShadowRunnerConfig(symbol="BTC-USDT", interval="5min", candle_limit=5, timestamp_unit="seconds")
        cfg1.storage_path = os.path.join(tempfile.mkdtemp(), "test.jsonl")
        r1 = ShadowRunner(cfg1, data_client=client)
        cfg2 = ShadowRunnerConfig(symbol="BTC-USDT", interval="5min", candle_limit=5, timestamp_unit="seconds")
        cfg2.storage_path = os.path.join(tempfile.mkdtemp(), "test.jsonl")
        r2 = ShadowRunner(cfg2, data_client=client)
        self.assertNotEqual(r1.session_id, r2.session_id)


@unittest.skipUnless(HAS_STRATEGY_DEPS, "pandas/ta not installed")
class TestOrderMethodsFailIfCalled(unittest.TestCase):
    def test_runner_never_calls_order_methods(self):
        rows = make_rows(10, start=1000000000)
        client = FakeClient(candles=rows, ticker={"price": "100"})
        cfg = ShadowRunnerConfig(symbol="BTC-USDT", interval="5min", candle_limit=10, timestamp_unit="seconds")
        cfg.storage_path = os.path.join(tempfile.mkdtemp(), "test.jsonl")
        cfg.strategy_params["rsi_scalping"]["rsi_period"] = 2
        cfg.strategy_params["bollinger_bands"]["period"] = 3
        cfg.strategy_params["ma_crossover"]["fast_period"] = 2
        cfg.strategy_params["ma_crossover"]["slow_period"] = 3
        runner = ShadowRunner(cfg, data_client=client)
        asyncio.run(runner.run_cycle())
        self.assertEqual(client.order_calls, [])


@unittest.skipUnless(HAS_STRATEGY_DEPS, "pandas/ta not installed")
class TestTimestampSemantics(unittest.TestCase):
    def test_seconds_parses(self):
        from backend.research.shadow_runner import _parse_timestamp
        dt = _parse_timestamp(1000, "seconds")
        self.assertEqual(dt, utc("1970-01-01T00:16:40"))

    def test_milliseconds_parses(self):
        from backend.research.shadow_runner import _parse_timestamp
        dt = _parse_timestamp(1000000, "milliseconds")
        self.assertEqual(dt, utc("1970-01-01T00:16:40"))

    def test_unverified_numeric_abstains(self):
        from backend.research.shadow_runner import _parse_timestamp
        with self.assertRaises(ValueError):
            _parse_timestamp(1000, "unverified")

    def test_ambiguous_string_numeric_abstains(self):
        from backend.research.shadow_runner import _parse_timestamp
        with self.assertRaises(ValueError):
            _parse_timestamp("1000", "unverified")

    def test_invalid_timestamp_raises(self):
        from backend.research.shadow_runner import _parse_timestamp
        with self.assertRaises(ValueError):
            _parse_timestamp("not-a-time", "seconds")

    def test_forming_boundary(self):
        from backend.research.shadow_runner import _row_to_candle
        # open_time exactly one interval before now => complete
        now = utc("2026-01-01T00:05:00")
        candle = _row_to_candle([1767225600, 1.0, 1.1, 1.2, 0.9, 1.0, 1.0], "BTC-USDT", "5min", now, "src", 300, now, "seconds")
        # 1767225600 = 2026-01-01T00:00:00Z; now 00:05 => complete
        self.assertTrue(candle.complete)
        # one second before boundary => forming
        now2 = utc("2026-01-01T00:04:59")
        candle2 = _row_to_candle([1767225600, 1.0, 1.1, 1.2, 0.9, 1.0, 1.0], "BTC-USDT", "5min", now2, "src", 300, now2, "seconds")
        self.assertFalse(candle2.complete)


@unittest.skipUnless(HAS_STRATEGY_DEPS, "pandas/ta not installed")
class TestGridConfiguration(unittest.TestCase):
    def test_missing_both_bounds_disables_grid_only(self):
        rows = make_rows(10, start=1000000000)
        fixed_now = datetime.fromtimestamp(rows[-1][0] + 600, tz=timezone.utc)
        cfg = ShadowRunnerConfig(symbol="BTC-USDT", interval="5min", candle_limit=10, timestamp_unit="seconds")
        cfg.storage_path = os.path.join(tempfile.mkdtemp(), "test.jsonl")
        cfg.strategy_params["grid_trading"] = {"grid_levels": 10}
        cfg.strategy_params["rsi_scalping"] = {"rsi_period": 2, "timeframe": "5min"}
        cfg.strategy_params["bollinger_bands"] = {"period": 3, "timeframe": "5min"}
        cfg.strategy_params["ma_crossover"] = {"fast_period": 2, "slow_period": 3, "timeframe": "5min"}
        client = FakeClient(candles=rows, ticker={"price": "100"})
        runner = ShadowRunner(cfg, data_client=client, clock=lambda: fixed_now)
        self.assertIsNotNone(runner.strategy_config_errors["grid_trading"])
        self.assertIsNone(runner.strategy_config_errors["rsi_scalping"])
        res = asyncio.run(runner.run_cycle())
        grid_dec = [d for d in res["decisions"] if d.strategy == "grid_trading"][0]
        rsi_dec = [d for d in res["decisions"] if d.strategy == "rsi_scalping"][0]
        self.assertTrue(grid_dec.extra["abstained"])
        self.assertIn("strategy configuration invalid", grid_dec.reason)
        self.assertFalse(rsi_dec.extra["abstained"])

    def test_one_missing_bound(self):
        cfg = ShadowRunnerConfig(symbol="BTC-USDT", interval="5min", candle_limit=5, timestamp_unit="seconds")
        cfg.storage_path = os.path.join(tempfile.mkdtemp(), "test.jsonl")
        cfg.strategy_params["grid_trading"] = {"lower_price": 1.0, "grid_levels": 10}
        runner = ShadowRunner(cfg, data_client=FakeClient(candles=make_rows(5, start=1000000000), ticker={"price": "100"}))
        self.assertIsNotNone(runner.strategy_config_errors["grid_trading"])

    def test_invalid_bounds(self):
        for params in [
            {"lower_price": 5.0, "upper_price": 5.0, "grid_levels": 10},
            {"lower_price": 5.0, "upper_price": 3.0, "grid_levels": 10},
            {"lower_price": "x", "upper_price": 3.0, "grid_levels": 10},
            {"lower_price": 1.0, "upper_price": 3.0, "grid_levels": 0},
        ]:
            cfg = ShadowRunnerConfig(symbol="BTC-USDT", interval="5min", candle_limit=5, timestamp_unit="seconds")
            cfg.storage_path = os.path.join(tempfile.mkdtemp(), "test.jsonl")
            cfg.strategy_params["grid_trading"] = params
            runner = ShadowRunner(cfg, data_client=FakeClient(candles=make_rows(5, start=1000000000), ticker={"price": "100"}))
            self.assertIsNotNone(runner.strategy_config_errors["grid_trading"])

    def test_valid_explicit_bounds_constructs(self):
        cfg = ShadowRunnerConfig(symbol="BTC-USDT", interval="5min", candle_limit=5, timestamp_unit="seconds")
        cfg.storage_path = os.path.join(tempfile.mkdtemp(), "test.jsonl")
        cfg.strategy_params["grid_trading"] = {"lower_price": 1.0, "upper_price": 3.0, "grid_levels": 2}
        runner = ShadowRunner(cfg, data_client=FakeClient(candles=make_rows(5, start=1000000000), ticker={"price": "100"}))
        self.assertIsNone(runner.strategy_config_errors["grid_trading"])


@unittest.skipUnless(HAS_STRATEGY_DEPS, "pandas/ta not installed")
class TestReconstructableRecords(unittest.TestCase):
    def test_raw_and_strategy_inputs_reconstructable(self):
        rows = make_rows(10, start=1000000000)
        client = FakeClient(candles=rows, ticker={"price": "101.25"})
        cfg = ShadowRunnerConfig(symbol="BTC-USDT", interval="5min", candle_limit=10, timestamp_unit="seconds")
        cfg.storage_path = os.path.join(tempfile.mkdtemp(), "test.jsonl")
        cfg.strategy_params["rsi_scalping"]["rsi_period"] = 2
        cfg.strategy_params["bollinger_bands"]["period"] = 3
        cfg.strategy_params["ma_crossover"]["fast_period"] = 2
        cfg.strategy_params["ma_crossover"]["slow_period"] = 3
        cfg.strategy_params["grid_trading"] = {"lower_price": 1.0, "upper_price": 3.0, "grid_levels": 2, "timeframe": "5min"}
        tmp = tempfile.mkdtemp()
        sink_path = os.path.join(tmp, "decisions.jsonl")
        cfg.storage_path = sink_path
        fixed_now = datetime.fromtimestamp(rows[-1][0] + 600, tz=timezone.utc)
        runner = ShadowRunner(cfg, data_client=client, clock=lambda: fixed_now)
        asyncio.run(runner.run_cycle())
        with open(sink_path, encoding="utf-8") as f:
            records = [json.loads(line) for line in f if line.strip()]
        decisions = [r for r in records if r.get("decision_id")]
        self.assertEqual(len(decisions), 4)
        for d in decisions:
            self.assertEqual(d["raw_candle_rows"], [list(r) for r in rows])
            self.assertEqual(d["strategy_input_rows"], [list(r) for r in rows])
        windows = [r for r in records if r.get("record_type") == "candle_window"]
        self.assertEqual(len(windows), 1)
        self.assertEqual(windows[0]["raw_candle_rows"], [list(r) for r in rows])
        self.assertTrue(windows[0]["strategy_input_identical_to_raw"])


class TestCaptureOnly(unittest.TestCase):
    def test_capture_only_no_strategy_imports_or_ticker(self):
        import sys
        from unittest.mock import patch
        blocked = {
            "strategies": None,
            "strategies.rsi_scalping": None,
            "strategies.grid_trading": None,
            "strategies.bollinger_bands": None,
            "strategies.ma_crossover": None,
            "backend.strategies": None,
            "backend.strategies.rsi_scalping": None,
            "backend.strategies.grid_trading": None,
            "backend.strategies.bollinger_bands": None,
            "backend.strategies.ma_crossover": None,
        }
        rows = make_rows(5, start=1000000000)
        client = FakeClient(candles=rows, ticker={"price": "100"})
        cfg = ShadowRunnerConfig(symbol="BTC-USDT", interval="5min", candle_limit=5, capture_only=True)
        cfg.storage_path = os.path.join(tempfile.mkdtemp(), "test.jsonl")
        with patch.dict(sys.modules, blocked):
            runner = ShadowRunner(cfg, data_client=client)
            res = asyncio.run(runner.run_cycle())
        self.assertTrue(res["capture_only"])
        self.assertEqual(res["decisions"], [])
        self.assertEqual(client.ticker_calls, [])
        self.assertEqual(client.order_calls, [])
        record = res["capture_record"]
        self.assertEqual(record["raw_candle_rows"], [list(r) for r in rows])
        self.assertEqual(record["raw_candle_count"], 5)
        self.assertIn("receive_time", record)
        self.assertIn("fetch_start", record)

    def test_capture_only_preserves_malformed_timestamps(self):
        rows = make_rows(3, start=1000000000)
        rows[1][0] = "not-a-number"
        client = FakeClient(candles=rows, ticker={"price": "100"})
        cfg = ShadowRunnerConfig(symbol="BTC-USDT", interval="5min", candle_limit=3, capture_only=True)
        cfg.storage_path = os.path.join(tempfile.mkdtemp(), "test.jsonl")
        runner = ShadowRunner(cfg, data_client=client)
        res = asyncio.run(runner.run_cycle())
        self.assertEqual(res["capture_record"]["raw_candle_rows"], [list(r) for r in rows])
        self.assertNotIn("strategy_input_is_raw_copy", res["capture_record"])
        self.assertIsNone(res["capture_record"]["fetch_error"])

    def test_capture_only_fetch_error_recorded(self):
        client = FakeClient(candles=None, ticker={"price": "100"}, candle_error="boom")
        cfg = ShadowRunnerConfig(symbol="BTC-USDT", interval="5min", candle_limit=3, capture_only=True)
        cfg.storage_path = os.path.join(tempfile.mkdtemp(), "test.jsonl")
        runner = ShadowRunner(cfg, data_client=client)
        res = asyncio.run(runner.run_cycle())
        self.assertEqual(res["capture_record"]["raw_candle_rows"], [])
        self.assertEqual(res["capture_record"]["fetch_error"], "candle fetch failed: boom")

    def test_capture_only_reconstructable_from_jsonl(self):
        rows = make_rows(4, start=1000000000)
        client = FakeClient(candles=rows, ticker={"price": "100"})
        cfg = ShadowRunnerConfig(symbol="BTC-USDT", interval="5min", candle_limit=4, capture_only=True)
        cfg.storage_path = os.path.join(tempfile.mkdtemp(), "test.jsonl")
        tmp = tempfile.mkdtemp()
        cfg.storage_path = os.path.join(tmp, "capture.jsonl")
        runner = ShadowRunner(cfg, data_client=client)
        asyncio.run(runner.run_cycle())
        with open(cfg.storage_path, encoding="utf-8") as f:
            records = [json.loads(line) for line in f if line.strip()]
        self.assertEqual(records[0]["record_type"], "shadow_capture")
        self.assertEqual(records[0]["raw_candle_rows"], [list(r) for r in rows])


class TestPerStrategyIndependence(unittest.TestCase):
    def test_dependency_error_does_not_suppress_others(self):
        from unittest.mock import patch
        rows = make_rows(10, start=1000000000)
        client = FakeClient(candles=rows, ticker={"price": "100"})
        cfg = ShadowRunnerConfig(symbol="BTC-USDT", interval="5min", candle_limit=10, timestamp_unit="seconds")
        cfg.storage_path = os.path.join(tempfile.mkdtemp(), "test.jsonl")
        cfg.strategy_params["grid_trading"] = {"lower_price": 1.0, "upper_price": 3.0, "grid_levels": 2, "timeframe": "5min"}
        cfg.strategy_params["rsi_scalping"] = {"rsi_period": 2, "timeframe": "5min"}
        cfg.strategy_params["bollinger_bands"] = {"period": 3, "timeframe": "5min"}
        cfg.strategy_params["ma_crossover"] = {"fast_period": 2, "slow_period": 3, "timeframe": "5min"}

        from datetime import datetime, timezone
        fixed_now = datetime.fromtimestamp(1000000000 + 10*300, tz=timezone.utc)

        class DummyStrategy:
            def get_signal(self, rows, price, pos):
                return {"action": "hold", "reason": "ok"}

        def fake_build(name, params, interval):
            if name == "rsi_scalping":
                raise ImportError("missing pandas")
            return DummyStrategy()

        with patch("backend.research.shadow_runner._build_strategy", side_effect=fake_build):
            runner = ShadowRunner(cfg, data_client=client, clock=lambda: fixed_now)
            res = asyncio.run(runner.run_cycle())
        rsi = [d for d in res["decisions"] if d.strategy == "rsi_scalping"][0]
        boll = [d for d in res["decisions"] if d.strategy == "bollinger_bands"][0]
        self.assertTrue(rsi.extra["abstained"])
        self.assertFalse(boll.extra["abstained"])


class TestCLI(unittest.TestCase):
    def test_capture_only_and_timestamp_unit_args(self):
        from backend.research.shadow_runner import _parse_args
        args = _parse_args(["--capture-only", "--timestamp-unit", "milliseconds", "--cycles", "2"])
        self.assertTrue(args.capture_only)
        self.assertEqual(args.timestamp_unit, "milliseconds")
        self.assertEqual(args.cycles, 2)

    def test_timestamp_unit_choices(self):
        from backend.research.shadow_runner import _parse_args
        import argparse
        with self.assertRaises(SystemExit):
            _parse_args(["--timestamp-unit", "minutes"])


class TestCaptureOnlyCLI(unittest.TestCase):
    def test_capture_only_main_success(self):
        import io
        import sys
        from contextlib import redirect_stdout
        from unittest.mock import patch

        rows = make_rows(5, start=1000000000)
        client = FakeClient(candles=rows, ticker={"price": "100"})
        tmp = tempfile.mkdtemp()
        sink_path = os.path.join(tmp, "capture.jsonl")
        blocked = {
            "strategies": None,
            "strategies.rsi_scalping": None,
            "strategies.grid_trading": None,
            "strategies.bollinger_bands": None,
            "strategies.ma_crossover": None,
            "backend.strategies": None,
            "backend.strategies.rsi_scalping": None,
            "backend.strategies.grid_trading": None,
            "backend.strategies.bollinger_bands": None,
            "backend.strategies.ma_crossover": None,
        }
        buf = io.StringIO()
        with patch.dict(sys.modules, blocked):
            from backend.research.shadow_runner import main
            with redirect_stdout(buf):
                rc = main(
                    ["--capture-only", "--storage-path", sink_path, "--candle-limit", "5"],
                    data_client=client,
                )
        out = buf.getvalue()
        self.assertEqual(rc, 0)
        self.assertIn("session_id=", out)
        self.assertIn("cycles=1", out)
        self.assertIn("capture_completed=true", out)
        self.assertIn("captured_rows=5", out)
        self.assertEqual(client.ticker_calls, [])
        self.assertEqual(client.order_calls, [])
        with open(sink_path, encoding="utf-8") as f:
            records = [json.loads(line) for line in f if line.strip()]
        self.assertEqual(records[0]["record_type"], "shadow_capture")
        self.assertEqual(records[0]["raw_candle_rows"], [list(r) for r in rows])


class TestNormalization(unittest.TestCase):
    def test_descending_raw_normalizes_to_ascending_strategy_copy(self):
        rows = make_rows(6, start=1000000000)
        desc = list(reversed(rows))
        client = FakeClient(candles=desc, ticker={"price": "100"})
        cfg = ShadowRunnerConfig(symbol="BTC-USDT", interval="5min", candle_limit=6, timestamp_unit="seconds")
        cfg.strategy_params["rsi_scalping"] = {"rsi_period": 2, "timeframe": "5min"}
        cfg.strategy_params["bollinger_bands"] = {"period": 3, "timeframe": "5min"}
        cfg.strategy_params["ma_crossover"] = {"fast_period": 2, "slow_period": 3, "timeframe": "5min"}
        cfg.strategy_params["grid_trading"] = {"lower_price": 1.0, "upper_price": 3.0, "grid_levels": 2, "timeframe": "5min"}
        cfg.storage_path = os.path.join(tempfile.mkdtemp(), "norm.jsonl")
        fixed_now = datetime.fromtimestamp(desc[-1][0] + 600, tz=timezone.utc) if False else datetime.fromtimestamp(rows[-1][0] + 600, tz=timezone.utc)
        runner = ShadowRunner(cfg, data_client=client, clock=lambda: fixed_now)
        res = asyncio.run(runner.run_cycle())
        self.assertFalse(res["abstained"])
        d = res["decisions"][0]
        self.assertEqual(d.extra["raw_candle_rows"], [list(r) for r in desc])
        self.assertEqual(d.extra["strategy_input_rows"], [list(r) for r in rows])
        self.assertFalse(d.extra["strategy_input_is_raw_copy"])
        self.assertTrue(d.extra["normalized"])
        self.assertEqual(d.extra["raw_order"], "descending")

    def test_ascending_raw_remains_unchanged(self):
        rows = make_rows(6, start=1000000000)
        client = FakeClient(candles=rows, ticker={"price": "100"})
        cfg = ShadowRunnerConfig(symbol="BTC-USDT", interval="5min", candle_limit=6, timestamp_unit="seconds")
        cfg.strategy_params["rsi_scalping"] = {"rsi_period": 2, "timeframe": "5min"}
        cfg.strategy_params["bollinger_bands"] = {"period": 3, "timeframe": "5min"}
        cfg.strategy_params["ma_crossover"] = {"fast_period": 2, "slow_period": 3, "timeframe": "5min"}
        cfg.strategy_params["grid_trading"] = {"lower_price": 1.0, "upper_price": 3.0, "grid_levels": 2, "timeframe": "5min"}
        cfg.storage_path = os.path.join(tempfile.mkdtemp(), "norm.jsonl")
        fixed_now = datetime.fromtimestamp(rows[-1][0] + 600, tz=timezone.utc)
        runner = ShadowRunner(cfg, data_client=client, clock=lambda: fixed_now)
        res = asyncio.run(runner.run_cycle())
        d = res["decisions"][0]
        self.assertEqual(d.extra["raw_candle_rows"], [list(r) for r in rows])
        self.assertEqual(d.extra["strategy_input_rows"], [list(r) for r in rows])
        self.assertTrue(d.extra["strategy_input_is_raw_copy"])
        self.assertFalse(d.extra["normalized"])
        self.assertEqual(d.extra["raw_order"], "ascending")

    def test_forming_newest_candle_excluded_from_strategy_input(self):
        rows = make_rows(6, start=1000000000)
        # last candle is forming relative to fixed_now
        fixed_now = datetime.fromtimestamp(rows[-1][0] + 100, tz=timezone.utc)
        client = FakeClient(candles=rows, ticker={"price": "100"})
        cfg = ShadowRunnerConfig(symbol="BTC-USDT", interval="5min", candle_limit=6, timestamp_unit="seconds")
        cfg.strategy_params["rsi_scalping"] = {"rsi_period": 2, "timeframe": "5min"}
        cfg.strategy_params["bollinger_bands"] = {"period": 3, "timeframe": "5min"}
        cfg.strategy_params["ma_crossover"] = {"fast_period": 2, "slow_period": 3, "timeframe": "5min"}
        cfg.strategy_params["grid_trading"] = {"lower_price": 1.0, "upper_price": 3.0, "grid_levels": 2, "timeframe": "5min"}
        cfg.storage_path = os.path.join(tempfile.mkdtemp(), "norm.jsonl")
        runner = ShadowRunner(cfg, data_client=client, clock=lambda: fixed_now)
        res = asyncio.run(runner.run_cycle())
        self.assertFalse(res["abstained"])
        d = res["decisions"][0]
        self.assertEqual(len(d.extra["raw_candle_rows"]), 6)
        self.assertEqual(len(d.extra["strategy_input_rows"]), 5)
        self.assertFalse(d.extra["strategy_input_is_raw_copy"])
        self.assertTrue(d.extra["forming_candle_excluded"])
        # raw retains last candle
        self.assertEqual(d.extra["raw_candle_rows"][-1][0], rows[-1][0])
        # strategy excludes last candle
        self.assertNotIn(rows[-1], d.extra["strategy_input_rows"])

    def test_completed_boundary_includes_newest_candle(self):
        rows = make_rows(6, start=1000000000)
        fixed_now = datetime.fromtimestamp(rows[-1][0] + 300, tz=timezone.utc)
        client = FakeClient(candles=rows, ticker={"price": "100"})
        cfg = ShadowRunnerConfig(symbol="BTC-USDT", interval="5min", candle_limit=6, timestamp_unit="seconds")
        cfg.strategy_params["rsi_scalping"] = {"rsi_period": 2, "timeframe": "5min"}
        cfg.strategy_params["bollinger_bands"] = {"period": 3, "timeframe": "5min"}
        cfg.strategy_params["ma_crossover"] = {"fast_period": 2, "slow_period": 3, "timeframe": "5min"}
        cfg.strategy_params["grid_trading"] = {"lower_price": 1.0, "upper_price": 3.0, "grid_levels": 2, "timeframe": "5min"}
        cfg.storage_path = os.path.join(tempfile.mkdtemp(), "norm.jsonl")
        runner = ShadowRunner(cfg, data_client=client, clock=lambda: fixed_now)
        res = asyncio.run(runner.run_cycle())
        d = res["decisions"][0]
        self.assertEqual(len(d.extra["strategy_input_rows"]), 6)
        self.assertFalse(d.extra["forming_candle_excluded"])


class TestCycleNumbering(unittest.TestCase):
    def test_capture_only_two_cycles(self):
        rows = make_rows(3, start=1000000000)
        client = FakeClient(candles=rows, ticker={"price": "100"})
        cfg = ShadowRunnerConfig(symbol="BTC-USDT", interval="5min", candle_limit=3, capture_only=True, cycles=2)
        tmp = tempfile.mkdtemp()
        cfg.storage_path = os.path.join(tmp, "cap.jsonl")
        runner = ShadowRunner(cfg, data_client=client)
        results = asyncio.run(runner.run_session())
        self.assertEqual(len(results), 2)
        with open(cfg.storage_path, encoding="utf-8") as f:
            records = [json.loads(line) for line in f if line.strip() and json.loads(line).get("record_type") == "shadow_capture"]
        self.assertEqual([r["cycle_index"] for r in records], [1, 2])
        self.assertEqual([r["cycle_id"] for r in records], [r["cycle_id"] for r in results])

    def test_strategy_mode_two_cycles(self):
        rows = make_rows(6, start=1000000000)
        client = FakeClient(candles=rows, ticker={"price": "100"})
        cfg = ShadowRunnerConfig(symbol="BTC-USDT", interval="5min", candle_limit=6, timestamp_unit="seconds", cycles=2)
        cfg.strategy_params["rsi_scalping"] = {"rsi_period": 2, "timeframe": "5min"}
        cfg.strategy_params["bollinger_bands"] = {"period": 3, "timeframe": "5min"}
        cfg.strategy_params["ma_crossover"] = {"fast_period": 2, "slow_period": 3, "timeframe": "5min"}
        cfg.strategy_params["grid_trading"] = {"lower_price": 1.0, "upper_price": 3.0, "grid_levels": 2, "timeframe": "5min"}
        cfg.storage_path = os.path.join(tempfile.mkdtemp(), "strat.jsonl")
        fixed_now = datetime.fromtimestamp(rows[-1][0] + 600, tz=timezone.utc)
        runner = ShadowRunner(cfg, data_client=client, clock=lambda: fixed_now)
        results = asyncio.run(runner.run_session())
        self.assertEqual(len(results), 2)
        with open(cfg.storage_path, encoding="utf-8") as f:
            cycles = [json.loads(line) for line in f if line.strip() and json.loads(line).get("record_type") == "shadow_cycle"]
        self.assertEqual([r["cycle_index"] for r in cycles], [1, 2])
        for res in results:
            self.assertEqual(len(res["decisions"]), 4)


class TestMalformedRawPreservation(unittest.TestCase):
    def test_malformed_first_row_preserves_all_raw_rows(self):
        rows = make_rows(5, start=1000000000)
        rows[0][3] = "bad"
        candles, raw_rows, err = _convert_rows(rows, "BTC-USDT", "5min", utc("2026-01-01T00:00:00"), "kucoin_public", 300, utc("2026-01-01T00:00:00"), "seconds")
        self.assertIsNone(candles)
        self.assertEqual(raw_rows, [list(r) for r in rows])
        self.assertIn("index 0", err)

    def test_malformed_last_row_preserves_all_raw_rows(self):
        rows = make_rows(5, start=1000000000)
        rows[-1][3] = "bad"
        candles, raw_rows, err = _convert_rows(rows, "BTC-USDT", "5min", utc("2026-01-01T00:00:00"), "kucoin_public", 300, utc("2026-01-01T00:00:00"), "seconds")
        self.assertIsNone(candles)
        self.assertEqual(raw_rows, [list(r) for r in rows])
        self.assertIn(f"index {len(rows)-1}", err)


class TestLatestCandleMetadata(unittest.TestCase):
    def _run_desc(self, forming=False):
        rows = make_rows(6, start=1000000000)
        desc = list(reversed(rows))
        if forming:
            fixed_now = datetime.fromtimestamp(desc[0][0] + 100, tz=timezone.utc)
        else:
            fixed_now = datetime.fromtimestamp(desc[0][0] + 300, tz=timezone.utc)
        client = FakeClient(candles=desc, ticker={"price": "100"})
        cfg = ShadowRunnerConfig(symbol="BTC-USDT", interval="5min", candle_limit=6, timestamp_unit="seconds")
        cfg.strategy_params["rsi_scalping"] = {"rsi_period": 2, "timeframe": "5min"}
        cfg.strategy_params["bollinger_bands"] = {"period": 3, "timeframe": "5min"}
        cfg.strategy_params["ma_crossover"] = {"fast_period": 2, "slow_period": 3, "timeframe": "5min"}
        cfg.strategy_params["grid_trading"] = {"lower_price": 1.0, "upper_price": 3.0, "grid_levels": 2, "timeframe": "5min"}
        cfg.storage_path = os.path.join(tempfile.mkdtemp(), "meta.jsonl")
        runner = ShadowRunner(cfg, data_client=client, clock=lambda: fixed_now)
        res = asyncio.run(runner.run_cycle())
        return res, desc

    def test_descending_all_complete_raw_newest_and_strategy_final(self):
        res, desc = self._run_desc(forming=False)
        d = res["decisions"][0]
        raw_newest_ts = desc[0][0]
        self.assertEqual(d.extra["raw_newest_open_time"], raw_newest_ts)
        self.assertTrue(d.extra["raw_newest_complete"])
        self.assertEqual(d.extra["strategy_window_last_open_time"], raw_newest_ts)
        self.assertEqual(d.candle_open_time.isoformat() if hasattr(d.candle_open_time, "isoformat") else d.candle_open_time, 
                          datetime.fromtimestamp(raw_newest_ts, tz=timezone.utc).isoformat())
        self.assertEqual(d.candle_window.end_open_time, datetime.fromtimestamp(raw_newest_ts, tz=timezone.utc))
        self.assertTrue(d.candle_window.latest_candle_complete)

    def test_descending_forming_newest_excluded(self):
        res, desc = self._run_desc(forming=True)
        d = res["decisions"][0]
        raw_newest_ts = desc[0][0]
        strategy_last_ts = desc[1][0]
        self.assertEqual(d.extra["raw_newest_open_time"], raw_newest_ts)
        self.assertFalse(d.extra["raw_newest_complete"])
        self.assertTrue(d.extra["forming_candle_excluded"])
        self.assertEqual(d.extra["strategy_window_last_open_time"], strategy_last_ts)
        self.assertEqual(d.candle_open_time, datetime.fromtimestamp(strategy_last_ts, tz=timezone.utc))
        self.assertEqual(d.candle_window.end_open_time, datetime.fromtimestamp(strategy_last_ts, tz=timezone.utc))
        self.assertEqual(len(d.extra["raw_candle_rows"]), 6)
        self.assertEqual(len(d.extra["strategy_input_rows"]), 5)

    def test_ascending_raw_consistent(self):
        rows = make_rows(6, start=1000000000)
        fixed_now = datetime.fromtimestamp(rows[-1][0] + 300, tz=timezone.utc)
        client = FakeClient(candles=rows, ticker={"price": "100"})
        cfg = ShadowRunnerConfig(symbol="BTC-USDT", interval="5min", candle_limit=6, timestamp_unit="seconds")
        cfg.strategy_params["rsi_scalping"] = {"rsi_period": 2, "timeframe": "5min"}
        cfg.strategy_params["bollinger_bands"] = {"period": 3, "timeframe": "5min"}
        cfg.strategy_params["ma_crossover"] = {"fast_period": 2, "slow_period": 3, "timeframe": "5min"}
        cfg.strategy_params["grid_trading"] = {"lower_price": 1.0, "upper_price": 3.0, "grid_levels": 2, "timeframe": "5min"}
        cfg.storage_path = os.path.join(tempfile.mkdtemp(), "meta.jsonl")
        runner = ShadowRunner(cfg, data_client=client, clock=lambda: fixed_now)
        res = asyncio.run(runner.run_cycle())
        d = res["decisions"][0]
        self.assertEqual(d.extra["raw_newest_open_time"], rows[-1][0])
        self.assertEqual(d.extra["strategy_window_last_open_time"], rows[-1][0])
        self.assertEqual(d.candle_open_time, datetime.fromtimestamp(rows[-1][0], tz=timezone.utc))

    def test_jsonl_distinguishes_raw_and_strategy_timestamps(self):
        rows = make_rows(6, start=1000000000)
        desc = list(reversed(rows))
        fixed_now = datetime.fromtimestamp(desc[0][0] + 300, tz=timezone.utc)
        client = FakeClient(candles=desc, ticker={"price": "100"})
        cfg = ShadowRunnerConfig(symbol="BTC-USDT", interval="5min", candle_limit=6, timestamp_unit="seconds")
        cfg.strategy_params["rsi_scalping"] = {"rsi_period": 2, "timeframe": "5min"}
        cfg.strategy_params["bollinger_bands"] = {"period": 3, "timeframe": "5min"}
        cfg.strategy_params["ma_crossover"] = {"fast_period": 2, "slow_period": 3, "timeframe": "5min"}
        cfg.strategy_params["grid_trading"] = {"lower_price": 1.0, "upper_price": 3.0, "grid_levels": 2, "timeframe": "5min"}
        sink_path = os.path.join(tempfile.mkdtemp(), "meta.jsonl")
        cfg.storage_path = sink_path
        runner = ShadowRunner(cfg, data_client=client, clock=lambda: fixed_now)
        asyncio.run(runner.run_cycle())
        with open(sink_path, encoding="utf-8") as f:
            recs = [json.loads(line) for line in f if line.strip() and json.loads(line).get("decision_id")]
        self.assertEqual(len(recs), 4)
        for rec in recs:
            self.assertEqual(rec["extra"]["raw_first_open_time"], desc[0][0])
            self.assertEqual(rec["extra"]["raw_last_open_time"], desc[-1][0])
            self.assertEqual(rec["extra"]["raw_newest_open_time"], desc[0][0])
            self.assertEqual(rec["extra"]["strategy_window_last_open_time"], desc[0][0])
            self.assertEqual(rec["candle_open_time"], datetime.fromtimestamp(desc[0][0], tz=timezone.utc).isoformat())


class TestSinkNoSecrets(unittest.TestCase):
    def test_sink(self):
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, "d.jsonl")
        sink = ShadowResearchSink(path)
        sink.append({"hello": "world"})
        with open(path) as f:
            content = f.read()
        for bad in ("password", "api_key", "secret", "email", "account"):
            self.assertNotIn(bad, content)


class TestPureChecks(unittest.TestCase):
    def test_raw_preservation_and_conversion(self):
        rows = make_rows(5, start=1000000000)
        candles, raw_rows, err = _convert_rows(rows, "BTC-USDT", "5min", utc("2026-01-01T00:00:00"), "kucoin_public", 300, utc("2026-01-01T00:00:00"), "seconds")
        self.assertIsNone(err)
        self.assertEqual(raw_rows, [list(r) for r in rows])
        self.assertEqual(len(candles), 5)

    def test_malformed_row_conversion_fails(self):
        rows = make_rows(5, start=1000000000)
        rows[2][3] = "bad"
        candles, raw_rows, err = _convert_rows(rows, "BTC-USDT", "5min", utc("2026-01-01T00:00:00"), "kucoin_public", 300, utc("2026-01-01T00:00:00"), "seconds")
        self.assertIsNone(candles)
        self.assertIsNotNone(err)
        self.assertIn("malformed", err)

    def test_classify_descending_as_reordered(self):
        rows = make_rows(5, start=1000000000)
        candles, _, _ = _convert_rows(list(reversed(rows)), "BTC-USDT", "5min", utc("2026-01-01T00:00:00"), "kucoin_public", 300, utc("2026-01-01T00:00:00"), "seconds")
        dq = classify_data_quality(candles, now=utc("2026-01-01T00:00:00"), interval_seconds=300, expected_min_candles=1)
        self.assertEqual(dq.state, DataState.REORDERED)

    def test_classify_duplicates_and_gaps(self):
        rows = make_rows(5, start=1000000000)
        rows2 = [list(r) for r in rows]
        rows2[3][0] = rows2[2][0]
        candles, _, _ = _convert_rows(rows2, "BTC-USDT", "5min", utc("2026-01-01T00:00:00"), "kucoin_public", 300, utc("2026-01-01T00:00:00"), "seconds")
        dq = classify_data_quality(candles, now=utc("2026-01-01T00:00:00"), interval_seconds=300, expected_min_candles=1)
        self.assertEqual(dq.state, DataState.DUPLICATE_TIMESTAMPS)
        rows3 = [list(r) for r in rows]
        rows3[4][0] = rows3[3][0] + 99999
        candles, _, _ = _convert_rows(rows3, "BTC-USDT", "5min", utc("2026-01-01T00:00:00"), "kucoin_public", 300, utc("2026-01-01T00:00:00"), "seconds")
        dq = classify_data_quality(candles, now=utc("2026-01-01T00:00:00"), interval_seconds=300, expected_min_candles=1)
        self.assertEqual(dq.state, DataState.MISSING)

    def test_interval_validation(self):
        from backend.research.shadow_runner import _interval_seconds
        with self.assertRaises(ValueError):
            _interval_seconds("5m")
        self.assertEqual(_interval_seconds("5min"), 300)

    def test_supported_excludes_breakout(self):
        from backend.research.shadow_runner import SUPPORTED_STRATEGIES, EXCLUDED_STRATEGIES
        self.assertNotIn("breakout_momentum", SUPPORTED_STRATEGIES)
        self.assertIn("breakout_momentum", EXCLUDED_STRATEGIES)

    def test_no_worker_import(self):
        import backend.research.shadow_runner as m
        with open(m.__file__, encoding="utf-8") as f:
            src = f.read()
        self.assertNotIn("bot_worker", src)
        self.assertNotIn("start_worker", src)


if __name__ == "__main__":

    unittest.main()
