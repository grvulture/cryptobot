from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from models import StrategyType, ScannerType

@dataclass
class OrchestratorDecision:
    strategy: StrategyType
    scanner: ScannerType
    reason: str
    timestamp: datetime

class AdaptiveOrchestrator:
    """
    Lightweight "Opportunity Engine" used when a bot is created with:
      strategy = StrategyType.ADAPTIVE_ORCHESTRATOR
      scanner  = ScannerType.AUTO

    It selects an effective (strategy, scanner) pair *within the user's plan allowances*
    and returns a decision for the current cycle.

    Notes:
      - This is intentionally rule-based (deterministic) to keep runtime cost predictable.
      - It does not backtest in production; it routes based on regime heuristics and
        availability.
    """

    def __init__(
        self,
        allowed_strategies: List[StrategyType],
        allowed_scanners: List[ScannerType],
    ):
        self.allowed_strategies = set(allowed_strategies)
        self.allowed_scanners = set(allowed_scanners)

    def _can(self, strategy: StrategyType, scanner: ScannerType) -> bool:
        return (strategy in self.allowed_strategies) and (scanner in self.allowed_scanners)

    def decide_priority_order(self) -> List[Tuple[StrategyType, ScannerType, str]]:
        """
        Priority order is intentionally conservative:
          1) Range/mean reversion (RSI/Grid) when available
          2) Trend following (MA) when available
          3) Breakout momentum when available
          4) Bollinger (squeeze) when available

        The actual symbol selection still depends on signals produced downstream.
        """
        order: List[Tuple[StrategyType, ScannerType, str]] = []

        # Range / low-trend
        if self._can(StrategyType.RSI_SCALPING, ScannerType.RANGE_BOUND_LOW_TREND):
            order.append((StrategyType.RSI_SCALPING, ScannerType.RANGE_BOUND_LOW_TREND, "Range / Low-trend routing"))
        if self._can(StrategyType.GRID_TRADING, ScannerType.RANGE_BOUND_LOW_TREND):
            order.append((StrategyType.GRID_TRADING, ScannerType.RANGE_BOUND_LOW_TREND, "Range / Low-trend routing"))

        # Trend
        if self._can(StrategyType.MA_CROSSOVER, ScannerType.TOP_MOVERS):
            order.append((StrategyType.MA_CROSSOVER, ScannerType.TOP_MOVERS, "Trend routing (Top Movers)"))

        # Breakouts
        if self._can(StrategyType.BREAKOUT_MOMENTUM, ScannerType.BREAKOUT_WATCH):
            order.append((StrategyType.BREAKOUT_MOMENTUM, ScannerType.BREAKOUT_WATCH, "Breakout routing (Watchlist)"))

        # Volatility contraction (Bollinger squeeze)
        if self._can(StrategyType.BOLLINGER_BANDS, ScannerType.VOLATILITY_CONTRACTION):
            order.append((StrategyType.BOLLINGER_BANDS, ScannerType.VOLATILITY_CONTRACTION, "Volatility contraction routing"))

        # Secondary fits when scanner availability differs
        if self._can(StrategyType.RSI_SCALPING, ScannerType.TOP_VOLUME):
            order.append((StrategyType.RSI_SCALPING, ScannerType.TOP_VOLUME, "Secondary routing (liquidity-first)"))
        if self._can(StrategyType.GRID_TRADING, ScannerType.TOP_VOLUME):
            order.append((StrategyType.GRID_TRADING, ScannerType.TOP_VOLUME, "Secondary routing (liquidity-first)"))
        if self._can(StrategyType.MA_CROSSOVER, ScannerType.BREAKOUT_WATCH):
            order.append((StrategyType.MA_CROSSOVER, ScannerType.BREAKOUT_WATCH, "Secondary routing (trend w/ volume confirmation)"))
        if self._can(StrategyType.BOLLINGER_BANDS, ScannerType.BREAKOUT_WATCH):
            order.append((StrategyType.BOLLINGER_BANDS, ScannerType.BREAKOUT_WATCH, "Secondary routing (squeeze-breakout only)"))

        # Fallback: if nothing matched, return empty and let caller error gracefully.
        return order

    def decide(self) -> OrchestratorDecision:
        order = self.decide_priority_order()
        if not order:
            # This should not happen if plans include at least one non-event strategy.
            return OrchestratorDecision(
                strategy=StrategyType.RSI_SCALPING,
                scanner=ScannerType.RANGE_BOUND_LOW_TREND,
                reason="Fallback routing (no eligible combos found)",
                timestamp=datetime.now(timezone.utc),
            )

        # The orchestrator does not "pick the best" here; it returns the highest priority
        # eligible combo. Pair selection and final BUY/SELL signal evaluation occurs in
        # the worker loop, which will iterate the priority list until it finds a BUY.
        s, sc, why = order[0]
        return OrchestratorDecision(strategy=s, scanner=sc, reason=why, timestamp=datetime.now(timezone.utc))
