import math
import unittest
from datetime import datetime, timedelta, timezone

from backend.research.replay import (
    ExitReason,
    PriceBar,
    ReplayConfig,
    TradeEntry,
    StopLossPolicy,
    TakeProfitPolicy,
    TrailingStopPolicy,
    TimeExitPolicy,
    MaxLossPolicy,
    SignalExitPolicy,
    simulate_exit,
    simulate_combined_exit,
    run_policy_comparison,
    summarize_results,
    detect_ambiguous_bar,
    chronological_split,
)


def utc(s):
    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)


class TestExitPolicies(unittest.TestCase):
    def _entry(self, entry_id="e1", entry_time=None):
        if entry_time is None:
            entry_time = utc("2026-01-01T00:00:00")
        return TradeEntry(
            entry_id=entry_id,
            symbol="BTC-USDT",
            entry_time=entry_time,
            entry_price=100.0,
            quantity=1.0,
        )

    def _bars_stop(self):
        return [
            PriceBar(utc("2026-01-01T00:05:00"), 100, 101, 99, 100),
            PriceBar(utc("2026-01-01T00:10:00"), 99, 99.5, 97, 98),
        ]

    def test_stop_loss_triggers(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        res = simulate_exit(StopLossPolicy(1.5), self._entry(), self._bars_stop(), cfg)
        self.assertEqual(res.status, "policy_exit")
        self.assertEqual(res.exit_reason, ExitReason.STOP_LOSS)
        self.assertEqual(res.exit_bar_index, 1)
        self.assertAlmostEqual(res.exit_price, 98.5, places=6)

    def test_take_profit_triggers(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 103, 99, 102)]
        res = simulate_exit(TakeProfitPolicy(2.0), self._entry(), bars, cfg)
        self.assertEqual(res.exit_reason, ExitReason.TAKE_PROFIT)
        self.assertAlmostEqual(res.exit_price, 102.0, places=6)

    def test_trailing_stop_previous_peak_only(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        # Bar high would raise peak, but low must not be evaluated against that
        # same-bar high.
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 120, 90, 110)]
        res = simulate_exit(TrailingStopPolicy(5.0), self._entry(), bars, cfg)
        # Previous peak is entry price 100; stop level 95; low 90 triggers.
        self.assertEqual(res.exit_reason, ExitReason.TRAILING_STOP)
        self.assertAlmostEqual(res.exit_price, 95.0, places=6)

    def test_time_exit(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        bars = [PriceBar(utc(f"2026-01-01T00:{5*i:02d}:00"), 100, 101, 99, 100) for i in range(1, 4)]
        res = simulate_exit(TimeExitPolicy(2), self._entry(), bars, cfg)
        self.assertEqual(res.exit_reason, ExitReason.TIME_EXIT)
        self.assertEqual(res.exit_bar_index, 1)

    def test_max_loss(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 101, 96, 97)]
        res = simulate_exit(MaxLossPolicy(3.0), self._entry(), bars, cfg)
        self.assertEqual(res.exit_reason, ExitReason.MAX_LOSS)

    def test_signal_exit(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 101, 99, 100)]
        res = simulate_exit(SignalExitPolicy([True]), self._entry(), bars, cfg)
        self.assertEqual(res.exit_reason, ExitReason.SIGNAL)

    def test_short_history_no_future_bars(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        res = simulate_exit(StopLossPolicy(1.5), self._entry(), [], cfg)
        self.assertEqual(res.status, "open")
        self.assertIsNone(res.exit_price)

    def test_rejected_entry(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=0.0)
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 101, 99, 100)]
        res = simulate_exit(StopLossPolicy(1.5), self._entry(), bars, cfg)
        self.assertEqual(res.status, "rejected")
        self.assertEqual(res.exit_reason, ExitReason.REJECTED)

    def test_partial_fill(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0, exit_fill_ratio=0.5)
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 103, 99, 102)]
        res = simulate_exit(TakeProfitPolicy(2.0), self._entry(), bars, cfg)
        self.assertEqual(res.quantity_filled, 0.5)
        self.assertAlmostEqual(res.net_pnl, (102.0 - 100.0) * 0.5, places=6)

    def test_fee_accounting(self):
        cfg = ReplayConfig(fee_rate=0.01, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0, fixed_fee=1.0)
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 103, 99, 102)]
        res = simulate_exit(TakeProfitPolicy(2.0), self._entry(), bars, cfg)
        expected_entry_fee = 100.0 * 0.01 + 1.0
        expected_exit_fee = 102.0 * 0.01 + 1.0
        self.assertAlmostEqual(res.fees, expected_entry_fee + expected_exit_fee, places=6)

    def test_spread_both_sides(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.01, fill_ratio=1.0)
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 103, 99, 102)]
        res = simulate_exit(TakeProfitPolicy(2.0), self._entry(), bars, cfg)
        expected_spread = 100.0 * 0.01 + 102.0 * 0.01
        self.assertAlmostEqual(res.fees, expected_spread, places=6)

    def test_ambiguous_bar_detection(self):
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 95, 105, 95, 100)]
        amb = detect_ambiguous_bar(bars, 98.5, 102.0)
        self.assertEqual(amb, [0])

    def test_gap_exit_uses_open(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 97, 98, 96, 97.5)]
        res = simulate_exit(StopLossPolicy(1.5), self._entry(), bars, cfg)
        self.assertAlmostEqual(res.exit_price, 97.0, places=6)

    def test_combined_stop_first_and_fields(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        entry = self._entry()
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 105, 95, 100)]
        res = simulate_combined_exit([StopLossPolicy(1.5), TakeProfitPolicy(2.0)], entry, bars, cfg)
        self.assertEqual(res.exit_reason, ExitReason.STOP_LOSS)
        self.assertEqual(res.exit_bar_index, 0)
        self.assertTrue(res.ambiguous_bar)
        self.assertAlmostEqual(res.exit_price, 98.5, places=6)
        self.assertAlmostEqual(res.net_pnl, (98.5 - 100.0) * 1.0, places=6)

    def test_combined_non_triggering_cannot_override(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        entry = self._entry()
        bars = [
            PriceBar(utc("2026-01-01T00:05:00"), 100, 101, 99, 100),
            PriceBar(utc("2026-01-01T00:10:00"), 100, 101, 99, 100),
        ]
        # Take profit never triggers; stop triggers on bar 1.
        res = simulate_combined_exit([TakeProfitPolicy(50.0), StopLossPolicy(1.5)], entry, bars, cfg)
        # Make bar 1 cross stop.
        bars[1] = PriceBar(utc("2026-01-01T00:10:00"), 99, 99.5, 97, 98)
        res = simulate_combined_exit([TakeProfitPolicy(50.0), StopLossPolicy(1.5)], entry, bars, cfg)
        self.assertEqual(res.exit_reason, ExitReason.STOP_LOSS)
        self.assertEqual(res.exit_bar_index, 1)

    def test_combined_multiple_stops_not_ambiguous(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        entry = self._entry()
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 95, 96, 94, 95)]
        res = simulate_combined_exit([StopLossPolicy(1.5), MaxLossPolicy(3.0)], entry, bars, cfg)
        self.assertFalse(res.ambiguous_bar)

    def test_combined_stop_plus_signal_not_ambiguous(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        entry = self._entry()
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 95, 96, 94, 95)]
        res = simulate_combined_exit([StopLossPolicy(1.5), SignalExitPolicy([True])], entry, bars, cfg)
        self.assertFalse(res.ambiguous_bar)

    def test_combined_empty_policies_raises(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        entry = self._entry()
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 101, 99, 100)]
        with self.assertRaises(ValueError):
            simulate_combined_exit([], entry, bars, cfg)

    def test_combined_empty_policies_no_future_bars_raises(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        entry = self._entry(entry_time=utc("2026-01-02T00:00:00"))
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 101, 99, 100)]
        with self.assertRaises(ValueError):
            simulate_combined_exit([], entry, bars, cfg)

    def test_lookahead_pre_entry_bar_ignored(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        entry = self._entry(entry_time=utc("2026-01-01T00:10:00"))
        bars_with_preentry = [
            PriceBar(utc("2026-01-01T00:05:00"), 90, 90, 80, 85),  # crosses stop before entry
            PriceBar(utc("2026-01-01T00:15:00"), 100, 101, 99, 100),
        ]
        bars_without = [PriceBar(utc("2026-01-01T00:15:00"), 100, 101, 99, 100)]
        r1 = simulate_exit(StopLossPolicy(1.5), entry, bars_with_preentry, cfg)
        r2 = simulate_exit(StopLossPolicy(1.5), entry, bars_without, cfg)
        self.assertEqual(r1.exit_reason, r2.exit_reason)
        self.assertEqual(r1.exit_bar_index, r2.exit_bar_index)
        self.assertEqual(r1.net_pnl, r2.net_pnl)

    def test_metrics_summary(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        entry = self._entry()
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 103, 99, 102)]
        r = simulate_exit(TakeProfitPolicy(2.0), entry, bars, cfg)
        m = summarize_results([r], cfg)
        self.assertEqual(m["completed_trade_count"], 1)
        self.assertEqual(m["win_count"], 1)
        self.assertAlmostEqual(m["net_expectancy"], r.net_pnl, places=6)
        self.assertEqual(m["scope"], "per_trade_non_portfolio")

    def test_end_of_window_distinct(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        entry = self._entry()
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 101, 99, 100)]
        r = simulate_exit(StopLossPolicy(50.0), entry, bars, cfg)  # never triggers
        self.assertEqual(r.status, "end_of_window")
        m = summarize_results([r], cfg)
        self.assertEqual(m["completed_trade_count"], 0)
        self.assertEqual(m["end_of_window_count"], 1)

    def test_policy_comparison(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        entry = self._entry()
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 103, 99, 102)]
        res = run_policy_comparison([entry], {"e1": bars}, [TakeProfitPolicy(2.0), StopLossPolicy(1.5)], cfg)
        self.assertIn("take_profit_2.0000", res)
        self.assertEqual(len(res["take_profit_2.0000"]), 1)

    def test_chronological_split_multiple_dated_trades(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        early_entry = TradeEntry(
            entry_id="early",
            symbol="BTC-USDT",
            entry_time=utc("2026-01-01T00:00:00"),
            entry_price=100.0,
            quantity=1.0,
        )
        late_entry = TradeEntry(
            entry_id="late",
            symbol="BTC-USDT",
            entry_time=utc("2026-01-10T00:00:00"),
            entry_price=100.0,
            quantity=1.0,
        )
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 103, 99, 102)]
        r_early = simulate_exit(TakeProfitPolicy(2.0), early_entry, bars, cfg)
        r_late = simulate_exit(TakeProfitPolicy(2.0), late_entry, bars, cfg)
        entry_times = {"early": early_entry.entry_time, "late": late_entry.entry_time}
        exit_times = {
            "early": early_entry.entry_time + timedelta(minutes=5),
            "late": late_entry.entry_time + timedelta(minutes=5),
        }
        # Overlapping horizon: early exit after late entry (purge).
        exit_times["early"] = late_entry.entry_time + timedelta(minutes=1)
        dev, hold = chronological_split(
            [r_early, r_late], entry_times, utc("2026-01-01T00:01:00"), exit_times=exit_times
        )
        self.assertEqual([r.entry_id for r in dev], [])
        self.assertEqual([r.entry_id for r in hold], ["late"])

    def test_chronological_split_embargo(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        e1 = TradeEntry("a", "BTC-USDT", utc("2026-01-01T00:00:00"), 100.0, 1.0)
        e2 = TradeEntry("b", "BTC-USDT", utc("2026-01-05T00:00:00"), 100.0, 1.0)
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 103, 99, 102)]
        r1 = simulate_exit(TakeProfitPolicy(2.0), e1, bars, cfg)
        r2 = simulate_exit(TakeProfitPolicy(2.0), e2, bars, cfg)
        entry_times = {"a": e1.entry_time, "b": e2.entry_time}
        dev, hold = chronological_split([r1, r2], entry_times, utc("2026-01-04T00:00:00"), embargo=timedelta(days=2))
        self.assertEqual([r.entry_id for r in dev], ["a"])
        self.assertEqual([r.entry_id for r in hold], ["b"])


class TestQuantityConservation(unittest.TestCase):
    def test_partial_entry_and_partial_exit(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0, entry_fill_ratio=0.5, exit_fill_ratio=0.5)
        entry = TradeEntry("q1", "BTC-USDT", utc("2026-01-01T00:00:00"), 100.0, 1.0)
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 103, 99, 102)]
        res = simulate_exit(TakeProfitPolicy(2.0), entry, bars, cfg)
        self.assertEqual(res.quantity_filled, 0.25)
        self.assertEqual(res.remaining_quantity, 0.25)
        self.assertLessEqual(res.quantity_filled, entry.quantity * cfg.entry_fill_ratio)

    def test_zero_exit_fill(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0, exit_fill_ratio=0.0)
        entry = TradeEntry("q2", "BTC-USDT", utc("2026-01-01T00:00:00"), 100.0, 1.0)
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 103, 99, 102)]
        res = simulate_exit(TakeProfitPolicy(2.0), entry, bars, cfg)
        self.assertEqual(res.quantity_filled, 0.0)
        self.assertEqual(res.status, "open")
        self.assertEqual(res.remaining_quantity, 1.0)

    def test_full_fill(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        entry = TradeEntry("q3", "BTC-USDT", utc("2026-01-01T00:00:00"), 100.0, 1.0)
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 103, 99, 102)]
        res = simulate_exit(TakeProfitPolicy(2.0), entry, bars, cfg)
        self.assertEqual(res.quantity_filled, 1.0)
        self.assertEqual(res.remaining_quantity, 0.0)
        self.assertEqual(res.status, "policy_exit")

    def test_partial_exit_not_fully_closed(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0, exit_fill_ratio=0.5)
        entry = TradeEntry("q4", "BTC-USDT", utc("2026-01-01T00:00:00"), 100.0, 1.0)
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 103, 99, 102)]
        res = simulate_exit(TakeProfitPolicy(2.0), entry, bars, cfg)
        self.assertEqual(res.status, "partial_exit")
        self.assertEqual(res.remaining_quantity, 0.5)

    def test_no_sell_more_than_held(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0, entry_fill_ratio=0.25, exit_fill_ratio=1.0)
        entry = TradeEntry("q5", "BTC-USDT", utc("2026-01-01T00:00:00"), 100.0, 1.0)
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 103, 99, 102)]
        res = simulate_exit(TakeProfitPolicy(2.0), entry, bars, cfg)
        self.assertLessEqual(res.quantity_filled, entry.quantity * cfg.entry_fill_ratio)

    def test_cost_reconciliation_full_exit(self):
        cfg = ReplayConfig(fee_rate=0.01, slippage_pct=0.0, spread_pct=0.01, fill_ratio=1.0, fixed_fee=1.0)
        entry = TradeEntry("rec1", "BTC-USDT", utc("2026-01-01T00:00:00"), 100.0, 1.0)
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 103, 99, 102)]
        res = simulate_exit(TakeProfitPolicy(2.0), entry, bars, cfg)
        total_cost = res.fees + res.remaining_entry_costs
        expected_total_cost = 100.0 * 0.02 + 1.0 + 102.0 * 0.02 + 1.0
        self.assertAlmostEqual(total_cost, expected_total_cost, places=6)
        self.assertAlmostEqual(res.net_pnl + res.residual_unrealized_pnl - res.remaining_entry_costs, (102.0 - 100.0) * 1.0 - (100.0 * 0.02 + 1.0 + 102.0 * 0.02 + 1.0), places=6)

    def test_cost_reconciliation_partial_exit(self):
        cfg = ReplayConfig(fee_rate=0.01, slippage_pct=0.0, spread_pct=0.01, fill_ratio=1.0, entry_fill_ratio=1.0, exit_fill_ratio=0.5, fixed_fee=1.0)
        entry = TradeEntry("rec2", "BTC-USDT", utc("2026-01-01T00:00:00"), 100.0, 2.0)
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 103, 99, 102)]
        res = simulate_exit(TakeProfitPolicy(2.0), entry, bars, cfg)
        held = 2.0
        exited = 1.0
        remaining = 1.0
        allocated_entry_cost = 100.0 * exited * 0.02 + 1.0 * (exited / held)
        exit_cost = 102.0 * exited * 0.02 + 1.0
        residual_entry_cost = 100.0 * remaining * 0.02 + 1.0 * (remaining / held)
        self.assertAlmostEqual(res.fees, allocated_entry_cost + exit_cost, places=6)
        self.assertAlmostEqual(res.remaining_entry_costs, residual_entry_cost, places=6)
        self.assertAlmostEqual(
            res.net_pnl + res.residual_unrealized_pnl - res.remaining_entry_costs,
            (102.0 - 100.0) * held - (100.0 * held * 0.02 + 1.0 + 102.0 * exited * 0.02 + 1.0),
            places=6,
        )

    def test_fees_only_transacted_quantities(self):
        cfg = ReplayConfig(fee_rate=0.01, slippage_pct=0.0, spread_pct=0.01, fill_ratio=1.0, entry_fill_ratio=0.5, exit_fill_ratio=0.5, fixed_fee=1.0)
        entry = TradeEntry("q6", "BTC-USDT", utc("2026-01-01T00:00:00"), 100.0, 1.0)
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 103, 99, 102)]
        res = simulate_exit(TakeProfitPolicy(2.0), entry, bars, cfg)
        entry_qty = 0.5
        exit_qty = 0.25
        expected = 0.5 * 1.0 + 1.0 + 0.25 * 102.0 * 0.02 + 1.0  # allocated entry fixed + exit fixed + variable costs
        # More explicitly: allocated entry cost + exit cost
        expected = (100.0 * 0.25 * 0.02 + 1.0 * 0.5) + (102.0 * 0.25 * 0.02 + 1.0)
        self.assertAlmostEqual(res.fees, expected, places=6)


class TestInputValidation(unittest.TestCase):
    def test_pricebar_invalid_ohlc(self):
        with self.assertRaises(ValueError):
            PriceBar(utc("2026-01-01T00:00:00"), 100, 99, 99, 100)

    def test_pricebar_naive_timestamp(self):
        with self.assertRaises(ValueError):
            PriceBar(datetime(2026, 1, 1), 100, 101, 99, 100)

    def test_pricebar_duplicate_ordering(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        entry = TradeEntry("x", "BTC-USDT", utc("2026-01-01T00:00:00"), 100.0, 1.0)
        bars = [
            PriceBar(utc("2026-01-01T00:05:00"), 100, 101, 99, 100),
            PriceBar(utc("2026-01-01T00:05:00"), 100, 101, 99, 100),
        ]
        with self.assertRaises(ValueError):
            simulate_exit(StopLossPolicy(1.5), entry, bars, cfg)

    def test_config_invalid_fill_ratio(self):
        with self.assertRaises(ValueError):
            ReplayConfig(fill_ratio=1.5)

    def test_config_invalid_cost(self):
        with self.assertRaises(ValueError):
            ReplayConfig(fee_rate=-0.1)

    def test_policy_invalid_threshold(self):
        with self.assertRaises(ValueError):
            StopLossPolicy(-1.0)

    def test_tradeentry_invalid(self):
        with self.assertRaises(ValueError):
            TradeEntry("x", "BTC-USDT", utc("2026-01-01T00:00:00"), 0.0, 1.0)

    def test_signal_alignment_future_bars(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        entry = TradeEntry("sig", "BTC-USDT", utc("2026-01-01T00:10:00"), 100.0, 1.0)
        future_bars = [
            PriceBar(utc("2026-01-01T00:15:00"), 100, 101, 99, 100),
            PriceBar(utc("2026-01-01T00:20:00"), 100, 101, 99, 100),
        ]
        pre_entry_bar = PriceBar(utc("2026-01-01T00:05:00"), 100, 101, 99, 100)
        # Signal aligned to filtered future sequence: trigger on second future bar.
        signals = [False, True]
        r_with_pre = simulate_exit(SignalExitPolicy(signals), entry, [pre_entry_bar] + future_bars, cfg)
        r_without = simulate_exit(SignalExitPolicy(signals), entry, future_bars, cfg)
        self.assertEqual(r_with_pre.exit_bar_index, 1)
        self.assertEqual(r_without.exit_bar_index, 1)


class TestSummaryPartialOutcomes(unittest.TestCase):
    def test_summary_counts_all_outcome_classes(self):
        from backend.research.replay import summarize_results
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        # full policy exit
        e1 = TradeEntry("a", "BTC-USDT", utc("2026-01-01T00:00:00"), 100.0, 1.0)
        bars1 = [PriceBar(utc("2026-01-01T00:05:00"), 100, 103, 99, 102)]
        r1 = simulate_exit(TakeProfitPolicy(2.0), e1, bars1, cfg)
        # partial policy exit
        cfg2 = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0, exit_fill_ratio=0.5)
        e2 = TradeEntry("b", "BTC-USDT", utc("2026-01-01T00:00:00"), 100.0, 1.0)
        r2 = simulate_exit(TakeProfitPolicy(2.0), e2, bars1, cfg2)
        # full end-of-window
        e3 = TradeEntry("c", "BTC-USDT", utc("2026-01-01T00:00:00"), 100.0, 1.0)
        bars3 = [PriceBar(utc("2026-01-01T00:05:00"), 100, 101, 99, 100)]
        r3 = simulate_exit(StopLossPolicy(50.0), e3, bars3, cfg)
        # partial end-of-window
        cfg4 = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0, exit_fill_ratio=0.5)
        e4 = TradeEntry("d", "BTC-USDT", utc("2026-01-01T00:00:00"), 100.0, 1.0)
        r4 = simulate_exit(StopLossPolicy(50.0), e4, bars3, cfg4)
        # open
        e5 = TradeEntry("e", "BTC-USDT", utc("2026-01-01T00:00:00"), 100.0, 1.0)
        r5 = simulate_exit(TakeProfitPolicy(2.0), e5, [], cfg)
        # rejected entry
        cfg6 = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=0.0)
        e6 = TradeEntry("f", "BTC-USDT", utc("2026-01-01T00:00:00"), 100.0, 1.0)
        r6 = simulate_exit(TakeProfitPolicy(2.0), e6, bars1, cfg6)

        m = summarize_results([r1, r2, r3, r4, r5, r6], cfg)
        self.assertEqual(m["completed_trade_count"], 1)
        self.assertEqual(m["partial_exit_count"], 1)
        self.assertEqual(m["full_end_of_window_count"], 1)
        self.assertEqual(m["partial_end_of_window_count"], 1)
        self.assertEqual(m["open_count"], 1)
        self.assertEqual(m["rejected_count"], 1)
        # fees include all non-rejected outcomes
        self.assertEqual(m["total_fees"], r1.fees + r2.fees + r3.fees + r4.fees)
        # partial exit not fully completed
        self.assertEqual(m["total_net_pnl_partial_exit"], r2.net_pnl)
        self.assertEqual(m["residual_quantity"], r2.remaining_quantity + r4.remaining_quantity + r5.remaining_quantity)
        self.assertEqual(m["residual_mark_to_market_value"], r2.remaining_value + r4.remaining_value + r5.remaining_value)

    def test_rejected_entry_no_position_or_fees(self):
        cfg = ReplayConfig(fee_rate=0.01, slippage_pct=0.01, spread_pct=0.01, fill_ratio=1.0, rejected=True)
        entry = TradeEntry("rej", "BTC-USDT", utc("2026-01-01T00:00:00"), 100.0, 1.0)
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 103, 99, 102)]
        res = simulate_exit(TakeProfitPolicy(2.0), entry, bars, cfg)
        self.assertEqual(res.quantity_filled, 0.0)
        self.assertEqual(res.remaining_quantity, 0.0)
        self.assertEqual(res.remaining_value, 0.0)
        self.assertEqual(res.fees, 0.0)
        self.assertEqual(res.status, "rejected")

    def test_rejected_entry_with_nonzero_fill_ratio(self):
        cfg = ReplayConfig(fee_rate=0.01, slippage_pct=0.01, spread_pct=0.01, fill_ratio=1.0, entry_fill_ratio=0.5, rejected=True)
        entry = TradeEntry("rej2", "BTC-USDT", utc("2026-01-01T00:00:00"), 100.0, 1.0)
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 103, 99, 102)]
        res = simulate_exit(TakeProfitPolicy(2.0), entry, bars, cfg)
        self.assertEqual(res.quantity_filled, 0.0)
        self.assertEqual(res.remaining_quantity, 0.0)
        self.assertEqual(res.remaining_value, 0.0)
        self.assertEqual(res.fees, 0.0)


class TestChronologicalSplitValidation(unittest.TestCase):
    def test_missing_exit_time_excluded(self):
        entry = TradeEntry("m", "BTC-USDT", utc("2026-01-01T00:00:00"), 100.0, 1.0)
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 103, 99, 102)]
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        r = simulate_exit(TakeProfitPolicy(2.0), entry, bars, cfg)
        # r.exit_time present actually; force missing by using r with exit_time None? Use label_end_times none.
        entry_times = {"m": entry.entry_time}
        # Remove exit time by monkey? Instead test open outcome with no future bars.
        r2 = simulate_exit(TakeProfitPolicy(2.0), entry, [], cfg)
        dev, hold = chronological_split([r2], entry_times, utc("2026-01-02T00:00:00"))
        self.assertEqual(dev, [])
        self.assertEqual(hold, [])

    def test_naive_holdout_raises(self):
        entry = TradeEntry("n", "BTC-USDT", utc("2026-01-01T00:00:00"), 100.0, 1.0)
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 103, 99, 102)]
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        r = simulate_exit(TakeProfitPolicy(2.0), entry, bars, cfg)
        with self.assertRaises(ValueError):
            chronological_split([r], {"n": entry.entry_time}, datetime(2026, 1, 2))

    def test_invalid_temporal_order_raises(self):
        entry = TradeEntry("o", "BTC-USDT", utc("2026-01-01T00:00:00"), 100.0, 1.0)
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        r = simulate_exit(TakeProfitPolicy(2.0), entry, [], cfg)  # no exit_time
        # caller-supplied exit earlier than entry
        with self.assertRaises(ValueError):
            chronological_split([r], {"o": entry.entry_time}, utc("2026-01-02T00:00:00"), exit_times={"o": utc("2025-12-31T00:00:00")})

    def test_boundary_crossing_purged(self):
        entry = TradeEntry("p", "BTC-USDT", utc("2026-01-01T00:00:00"), 100.0, 1.0)
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 103, 99, 102)]
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        r = simulate_exit(TakeProfitPolicy(2.0), entry, bars, cfg)
        # exit occurs after holdout start
        dev, hold = chronological_split([r], {"p": entry.entry_time}, utc("2026-01-01T00:01:00"))
        self.assertEqual(dev, [])
        self.assertEqual(hold, [] if entry.entry_time >= utc("2026-01-01T00:01:00") else hold)
        # Actually entry before holdout, exit after => purged, so both empty.
        self.assertEqual(dev, [])
        self.assertEqual(hold, [])

    def test_embargo(self):
        e1 = TradeEntry("a", "BTC-USDT", utc("2026-01-03T00:00:00"), 100.0, 1.0)
        e2 = TradeEntry("b", "BTC-USDT", utc("2026-01-05T00:00:00"), 100.0, 1.0)
        bars = [PriceBar(utc("2026-01-03T00:05:00"), 100, 103, 99, 102)]
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        r1 = simulate_exit(TakeProfitPolicy(2.0), e1, bars, cfg)
        r2 = simulate_exit(TakeProfitPolicy(2.0), e2, bars, cfg)
        entry_times = {"a": e1.entry_time, "b": e2.entry_time}
        dev, hold = chronological_split([r1, r2], entry_times, utc("2026-01-04T00:00:00"), embargo=timedelta(days=2))
        self.assertEqual([r.entry_id for r in dev], [])
        self.assertEqual([r.entry_id for r in hold], ["b"])


class TestCombinedEdgeCases(unittest.TestCase):
    def test_combined_empty_future_bars(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        entry = TradeEntry("ce", "BTC-USDT", utc("2026-01-01T00:00:00"), 100.0, 1.0)
        res = simulate_combined_exit([StopLossPolicy(1.5)], entry, [], cfg)
        self.assertEqual(res.status, "open")
        self.assertIsNone(res.exit_price)
        self.assertEqual(res.remaining_quantity, 1.0)

    def test_combined_rejected_entry_zero(self):
        cfg = ReplayConfig(fee_rate=0.01, slippage_pct=0.01, spread_pct=0.01, fill_ratio=1.0, entry_fill_ratio=0.5, rejected=True)
        entry = TradeEntry("cr", "BTC-USDT", utc("2026-01-01T00:00:00"), 100.0, 1.0)
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 103, 99, 102)]
        res = simulate_combined_exit([TakeProfitPolicy(2.0)], entry, bars, cfg)
        self.assertEqual(res.quantity_filled, 0.0)
        self.assertEqual(res.remaining_quantity, 0.0)
        self.assertEqual(res.remaining_value, 0.0)
        self.assertEqual(res.fees, 0.0)
        self.assertEqual(res.status, "rejected")

    def test_combined_no_input_bars(self):
        cfg = ReplayConfig(fee_rate=0.01, slippage_pct=0.01, spread_pct=0.01, fill_ratio=1.0)
        entry = TradeEntry("cn", "BTC-USDT", utc("2026-01-01T00:00:00"), 100.0, 1.0)
        res = simulate_combined_exit([StopLossPolicy(1.5)], entry, [], cfg)
        self.assertEqual(res.status, "open")
        self.assertIsNone(res.exit_price)
        self.assertEqual(res.quantity_filled, 0.0)
        self.assertEqual(res.remaining_quantity, 1.0)
        self.assertEqual(res.remaining_value, 100.0)

    def test_combined_zero_exit_fill_nonzero_entry(self):
        cfg = ReplayConfig(fee_rate=0.01, slippage_pct=0.0, spread_pct=0.01, fill_ratio=1.0, entry_fill_ratio=0.5, exit_fill_ratio=0.0, fixed_fee=1.0)
        entry = TradeEntry("cz", "BTC-USDT", utc("2026-01-01T00:00:00"), 100.0, 1.0)
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 103, 99, 102)]
        res = simulate_combined_exit([TakeProfitPolicy(2.0)], entry, bars, cfg)
        self.assertEqual(res.status, "open")
        self.assertEqual(res.quantity_filled, 0.0)
        self.assertEqual(res.remaining_quantity, 0.5)
        self.assertAlmostEqual(res.remaining_value, 0.5 * 102.0, places=6)
        self.assertAlmostEqual(res.remaining_entry_costs, 0.5 * 100.0 * 0.02 + 1.0, places=6)
        self.assertAlmostEqual(res.residual_unrealized_pnl, 0.5 * (102.0 - 100.0), places=6)

    def test_combined_bars_at_or_before_entry(self):
        cfg = ReplayConfig(fee_rate=0.01, slippage_pct=0.01, spread_pct=0.01, fill_ratio=1.0)
        entry = TradeEntry("cb", "BTC-USDT", utc("2026-01-01T00:10:00"), 100.0, 1.0)
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 90, 91, 89, 90)]
        res = simulate_combined_exit([StopLossPolicy(1.5)], entry, bars, cfg)
        self.assertEqual(res.status, "open")
        self.assertIsNone(res.exit_price)
        self.assertEqual(res.remaining_quantity, 1.0)

    def test_combined_valid_future_no_trigger_end_of_window(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        entry = TradeEntry("cw", "BTC-USDT", utc("2026-01-01T00:00:00"), 100.0, 1.0)
        bars = [PriceBar(utc("2026-01-01T00:05:00"), 100, 101, 99, 100)]
        res = simulate_combined_exit([StopLossPolicy(50.0)], entry, bars, cfg)
        self.assertEqual(res.status, "end_of_window")
        self.assertEqual(res.quantity_filled, 1.0)


class TestAmbiguityConfigRemoved(unittest.TestCase):
    def test_no_ambiguous_config_field(self):
        cfg = ReplayConfig(fee_rate=0.0, slippage_pct=0.0, spread_pct=0.0, fill_ratio=1.0)
        self.assertFalse(hasattr(cfg, "conservative_ambiguous"))


class TestManifestCorruption(unittest.TestCase):
    def _candles(self):
        from backend.research.decision_log import Candle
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
        return c1, c2

    def _manifest(self, c1, c2):
        from backend.research.decision_log import CandleWindowManifest
        return CandleWindowManifest(
            symbol="BTC-USDT",
            interval="5min",
            start_open_time=c1.open_time,
            end_open_time=c2.open_time,
            candle_hashes=(c1.content_hash, c2.content_hash),
            open_times=(c1.open_time, c2.open_time),
            latest_candle_complete=False,
        )

    def test_reconstruct_valid(self):
        from backend.research.decision_log import reconstruct_window
        c1, c2 = self._candles()
        m = self._manifest(c1, c2)
        store = {c1.content_hash: c1, c2.content_hash: c2}
        out = reconstruct_window(m, store)
        self.assertEqual(out, [c1, c2])

    def test_reconstruct_missing(self):
        from backend.research.decision_log import reconstruct_window
        c1, c2 = self._candles()
        m = self._manifest(c1, c2)
        store = {c1.content_hash: c1}
        with self.assertRaises(KeyError):
            reconstruct_window(m, store)

    def test_reconstruct_substituted(self):
        from backend.research.decision_log import Candle, reconstruct_window
        c1, c2 = self._candles()
        m = self._manifest(c1, c2)
        bad = Candle(
            symbol="BTC-USDT",
            interval="5min",
            open_time=c2.open_time,
            open=999.0,
            high=1000.0,
            low=998.0,
            close=999.5,
            volume=1.0,
            turnover=None,
            receive_time=c2.receive_time,
            source="kucoin",
            complete=False,
        )
        store = {c1.content_hash: c1, c2.content_hash: bad}
        with self.assertRaises(ValueError):
            reconstruct_window(m, store)

    def test_reconstruct_wrong_symbol(self):
        from backend.research.decision_log import Candle, reconstruct_window
        c1, c2 = self._candles()
        m = self._manifest(c1, c2)
        bad = Candle(
            symbol="ETH-USDT",
            interval="5min",
            open_time=c2.open_time,
            open=c2.open,
            high=c2.high,
            low=c2.low,
            close=c2.close,
            volume=c2.volume,
            turnover=None,
            receive_time=c2.receive_time,
            source="kucoin",
            complete=c2.complete,
        )
        store = {c1.content_hash: c1, c2.content_hash: bad}
        with self.assertRaises(ValueError):
            reconstruct_window(m, store)

    def test_reconstruct_reordered(self):
        from backend.research.decision_log import reconstruct_window
        c1, c2 = self._candles()
        m = self._manifest(c1, c2)
        # swap open_times in manifest copy by rebuilding
        from backend.research.decision_log import CandleWindowManifest
        m2 = CandleWindowManifest(
            symbol="BTC-USDT",
            interval="5min",
            start_open_time=c1.open_time,
            end_open_time=c2.open_time,
            candle_hashes=(c1.content_hash, c2.content_hash),
            open_times=(c2.open_time, c1.open_time),
            latest_candle_complete=False,
        )
        store = {c1.content_hash: c1, c2.content_hash: c2}
        with self.assertRaises(ValueError):
            reconstruct_window(m2, store)

    def test_reconstruct_hash_mismatch(self):
        from backend.research.decision_log import reconstruct_window
        c1, c2 = self._candles()
        m = self._manifest(c1, c2)
        # tamper manifest hash
        object.__setattr__(m, "manifest_hash", "0" * 64)
        store = {c1.content_hash: c1, c2.content_hash: c2}
        with self.assertRaises(ValueError):
            reconstruct_window(m, store)


if __name__ == "__main__":
    unittest.main()
