import hashlib
import unittest
from datetime import datetime, timedelta, timezone

from backend.research.decision_log import (
    Candle,
    CandleWindowManifest,
    DataState,
    classify_data_quality,
    DecisionSnapshot,
    SignalAction,
    reconstruct_window,
)


def utc(ts):
    return datetime.fromisoformat(ts).replace(tzinfo=timezone.utc)


class TestCandle(unittest.TestCase):
    def test_hash_stable(self):
        c1 = Candle(
            symbol="BTC-USDT",
            interval="5min",
            open_time=utc("2026-01-01T00:00:00"),
            open=100.0,
            high=101.0,
            low=99.0,
            close=100.5,
            volume=10.0,
            turnover=1000.0,
            receive_time=utc("2026-01-01T00:00:01"),
            source="kucoin",
            complete=True,
        )
        c2 = Candle(
            symbol="BTC-USDT",
            interval="5min",
            open_time=utc("2026-01-01T00:00:00"),
            open=100.0,
            high=101.0,
            low=99.0,
            close=100.5,
            volume=10.0,
            turnover=1000.0,
            receive_time=utc("2026-01-01T00:00:02"),
            source="kucoin",
            complete=True,
        )
        # Receive time is not part of content hash, so identical bars dedup.
        self.assertEqual(c1.content_hash, c2.content_hash)

    def test_hash_changes_with_values(self):
        c1 = Candle(
            symbol="BTC-USDT",
            interval="5min",
            open_time=utc("2026-01-01T00:00:00"),
            open=100.0,
            high=101.0,
            low=99.0,
            close=100.5,
            volume=10.0,
            turnover=None,
            receive_time=utc("2026-01-01T00:00:01"),
            source="kucoin",
            complete=True,
        )
        c2 = Candle(
            symbol="BTC-USDT",
            interval="5min",
            open_time=utc("2026-01-01T00:00:00"),
            open=100.0,
            high=101.0,
            low=99.0,
            close=100.6,
            volume=10.0,
            turnover=None,
            receive_time=utc("2026-01-01T00:00:01"),
            source="kucoin",
            complete=True,
        )
        self.assertNotEqual(c1.content_hash, c2.content_hash)

    def test_malformed_ohlc(self):
        c = Candle(
            symbol="BTC-USDT",
            interval="5min",
            open_time=utc("2026-01-01T00:00:00"),
            open=100.0,
            high=99.0,  # high < open
            low=99.0,
            close=100.0,
            volume=10.0,
            turnover=None,
            receive_time=utc("2026-01-01T00:00:01"),
            source="kucoin",
            complete=True,
        )
        self.assertTrue(c.is_malformed())


class TestClassify(unittest.TestCase):
    def _candle(self, ts, complete=True, high=101, low=99):
        return Candle(
            symbol="BTC-USDT",
            interval="5min",
            open_time=utc(ts),
            open=100.0,
            high=high,
            low=low,
            close=100.0,
            volume=1.0,
            turnover=None,
            receive_time=utc(ts),
            source="kucoin",
            complete=complete,
        )

    def test_ok_complete(self):
        candles = [self._candle("2026-01-01T00:00:00"), self._candle("2026-01-01T00:05:00")]
        q = classify_data_quality(candles, now=utc("2026-01-01T00:06:00"), interval_seconds=300)
        self.assertEqual(q.state, DataState.OK)
        self.assertTrue(q.latest_candle_complete)

    def test_forming_candle_complete_false(self):
        candles = [self._candle("2026-01-01T00:00:00", complete=False)]
        q = classify_data_quality(candles, now=utc("2026-01-01T00:01:00"), interval_seconds=300)
        self.assertEqual(q.state, DataState.OK)
        self.assertFalse(q.latest_candle_complete)

    def test_stale(self):
        candles = [self._candle("2026-01-01T00:00:00")]
        q = classify_data_quality(candles, now=utc("2026-01-01T00:20:00"), interval_seconds=300)
        self.assertEqual(q.state, DataState.STALE)
        self.assertTrue(q.stale)

    def test_malformed(self):
        candles = [self._candle("2026-01-01T00:00:00", high=98, low=99)]
        q = classify_data_quality(candles, now=utc("2026-01-01T00:01:00"), interval_seconds=300)
        self.assertEqual(q.state, DataState.MALFORMED)

    def test_reordered(self):
        candles = [self._candle("2026-01-01T00:05:00"), self._candle("2026-01-01T00:00:00")]
        q = classify_data_quality(candles, now=utc("2026-01-01T00:06:00"), interval_seconds=300)
        self.assertEqual(q.state, DataState.REORDERED)

    def test_duplicate_timestamps(self):
        candles = [self._candle("2026-01-01T00:00:00"), self._candle("2026-01-01T00:00:00")]
        q = classify_data_quality(candles, now=utc("2026-01-01T00:01:00"), interval_seconds=300)
        self.assertEqual(q.state, DataState.DUPLICATE_TIMESTAMPS)
        self.assertTrue(q.duplicate_timestamps)

    def test_gap_missing(self):
        candles = [self._candle("2026-01-01T00:00:00"), self._candle("2026-01-01T00:15:00")]
        q = classify_data_quality(candles, now=utc("2026-01-01T00:16:00"), interval_seconds=300)
        self.assertEqual(q.state, DataState.MISSING)
        self.assertGreater(q.gap_count, 0)

    def test_failed(self):
        q = classify_data_quality(None, now=utc("2026-01-01T00:01:00"), interval_seconds=300)
        self.assertEqual(q.state, DataState.FAILED)

    def test_empty(self):
        q = classify_data_quality([], now=utc("2026-01-01T00:01:00"), interval_seconds=300)
        self.assertEqual(q.state, DataState.MISSING)

    def test_incomplete_history(self):
        candles = [self._candle("2026-01-01T00:00:00")]
        q = classify_data_quality(
            candles, now=utc("2026-01-01T00:01:00"), interval_seconds=300, expected_min_candles=5
        )
        self.assertEqual(q.state, DataState.INCOMPLETE_HISTORY)
        self.assertEqual(q.missing_count, 4)


class TestDecisionSnapshot(unittest.TestCase):
    def test_to_dict_no_pii(self):
        snap = DecisionSnapshot(
            decision_id=DecisionSnapshot.new_id(),
            decision_time=utc("2026-01-01T00:00:00"),
            data_receive_time=utc("2026-01-01T00:00:01"),
            candle_open_time=utc("2026-01-01T00:00:00"),
            symbol="BTC-USDT",
            interval="5min",
            strategy="rsi_scalping",
            strategy_version="1.0.0",
            params_fingerprint=hashlib.sha256(b"{}").hexdigest(),
            action=SignalAction.BUY,
            reason="test",
            candle_window=None,
            data_quality=classify_data_quality([], now=utc("2026-01-01T00:01:00"), interval_seconds=300),
            bot_ref="opaque-hash",
        )
        d = snap.to_dict()
        self.assertNotIn("email", d)
        self.assertNotIn("account_id", d)
        self.assertEqual(d["action"], "buy")


class TestCandleHashHelper(unittest.TestCase):
    def test_compute_hash_matches_content_hash(self):
        from backend.research.decision_log import compute_candle_content_hash
        c = Candle(
            symbol="BTC-USDT",
            interval="5min",
            open_time=utc("2026-01-01T00:00:00"),
            open=100.0,
            high=101.0,
            low=99.0,
            close=100.5,
            volume=10.0,
            turnover=None,
            receive_time=utc("2026-01-01T00:00:01"),
            source="kucoin",
            complete=True,
        )
        self.assertEqual(compute_candle_content_hash(c), c.content_hash)

    def test_tampered_value_hash_mismatch(self):
        from backend.research.decision_log import Candle, compute_candle_content_hash
        c = Candle(
            symbol="BTC-USDT",
            interval="5min",
            open_time=utc("2026-01-01T00:00:00"),
            open=100.0,
            high=101.0,
            low=99.0,
            close=100.5,
            volume=10.0,
            turnover=None,
            receive_time=utc("2026-01-01T00:00:01"),
            source="kucoin",
            complete=True,
        )
        # Tamper stored content_hash field without changing values.
        object.__setattr__(c, "content_hash", "f" * 64)
        self.assertNotEqual(compute_candle_content_hash(c), c.content_hash)

    def test_latest_completeness_mismatch(self):
        from backend.research.decision_log import Candle, CandleWindowManifest, reconstruct_window
        c = Candle(
            symbol="BTC-USDT",
            interval="5min",
            open_time=utc("2026-01-01T00:00:00"),
            open=100.0,
            high=101.0,
            low=99.0,
            close=100.5,
            volume=10.0,
            turnover=None,
            receive_time=utc("2026-01-01T00:00:01"),
            source="kucoin",
            complete=True,
        )
        m = CandleWindowManifest(
            symbol="BTC-USDT",
            interval="5min",
            start_open_time=c.open_time,
            end_open_time=c.open_time,
            candle_hashes=(c.content_hash,),
            open_times=(c.open_time,),
            latest_candle_complete=False,  # mismatch
        )
        with self.assertRaises(ValueError):
            reconstruct_window(m, {c.content_hash: c})


class TestWindowReconstruction(unittest.TestCase):
    def test_reconstruct_exact_inputs(self):
        c1 = Candle(
            symbol="BTC-USDT",
            interval="5min",
            open_time=utc("2026-01-01T00:00:00"),
            open=100.0,
            high=101.0,
            low=99.0,
            close=100.5,
            volume=10.0,
            turnover=None,
            receive_time=utc("2026-01-01T00:00:01"),
            source="kucoin",
            complete=True,
        )
        c2 = Candle(
            symbol="BTC-USDT",
            interval="5min",
            open_time=utc("2026-01-01T00:05:00"),
            open=100.5,
            high=102.0,
            low=100.0,
            close=101.5,
            volume=12.0,
            turnover=None,
            receive_time=utc("2026-01-01T00:05:01"),
            source="kucoin",
            complete=False,
        )
        window = CandleWindowManifest(
            symbol="BTC-USDT",
            interval="5min",
            start_open_time=c1.open_time,
            end_open_time=c2.open_time,
            candle_hashes=(c1.content_hash, c2.content_hash),
            open_times=(c1.open_time, c2.open_time),
            latest_candle_complete=False,
        )
        store = {c1.content_hash: c1, c2.content_hash: c2}
        rebuilt = reconstruct_window(window, store)
        self.assertEqual(rebuilt, [c1, c2])
        self.assertFalse(window.latest_candle_complete)
        # Manifest hash stability
        self.assertEqual(len(window.manifest_hash), 64)

    def test_manifest_requires_full_window(self):
        with self.assertRaises(ValueError):
            CandleWindowManifest(
                symbol="BTC-USDT",
                interval="5min",
                start_open_time=utc("2026-01-01T00:00:00"),
                end_open_time=utc("2026-01-01T00:00:00"),
                candle_hashes=(),
                open_times=(),
                latest_candle_complete=True,
            )


if __name__ == "__main__":
    unittest.main()
