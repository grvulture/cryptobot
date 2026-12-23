# CryptoTrader Backend Research Review

## 1. Source tree, revision, build context, startup path

- Checkout revision: `24565adc1cf7b5d6571c0205fc857038987d97dd` (`main`, up to date with origin/main at review time).
- Compose build context verified: `docker-compose.yml` uses `build.context: ./backend`; `backend/Dockerfile` exists and copies `requirements.txt` then source, runs `uvicorn server:app --host 0.0.0.0 --port 8000`.
- Startup path:
  - `backend/server.py:24-28` FastAPI lifespan starts a daemon thread calling `backend/worker/bot_worker.py:225` `start_worker()`.
  - `backend/worker/bot_worker.py:227-230` schedules `job()` every 60 seconds; `job()` calls `asyncio.run(run_bot_cycle())`.
  - `backend/worker/bot_worker.py:210-221` `run_bot_cycle()` loads up to 100 bots with `status == running`.
- Runtime/deployment unknowns: deployed revision, environment variables, Mongo contents, scheduler overlap/locking, and actual KuCoin response ordering are not verifiable from source.

## 2. Evidence-based trading-flow map

### Flow (file:line)

1. Symbol selection:
   - `backend/worker/bot_worker.py:24-69` `resolve_trading_pair()`.
   - Only `ScannerType.TOP_VOLUME` is implemented (`bot_worker.py:37`); other scanners reuse `trading_pair` (`bot_worker.py:36-38`).
   - Top-volume sort by `volValue` descending in `backend/services/kucoin_service.py:118-147`.
2. Candle/ticker retrieval:
   - `backend/worker/bot_worker.py:106-120`.
   - `backend/services/kucoin_service.py:88-97` `get_candles()` ignores the `limit` request parameter and slices `data[:limit]`.
   - `backend/services/kucoin_service.py:84-86` `get_ticker()` uses orderbook level1.
3. Strategy signal:
   - `backend/worker/bot_worker.py:122` `strategy.get_signal(candles, current_price, current_position)`.
   - Strategies: `backend/strategies/rsi_scalping.py`, `grid_trading.py`, `bollinger_bands.py`, `ma_crossover.py`.
4. Order submission:
   - Buy: `bot_worker.py:137-165` balance check then `place_market_order(..., funds=allocation)`.
   - Sell: `bot_worker.py:167-200` `place_market_order(..., size=quantity)`.
   - `backend/services/kucoin_service.py:149-170` market order submission; no fill polling or order-state reconciliation.
5. Actual fill handling:
   - Worker treats any non-None order response as successful and records `entry_price=current_price` / quantity from allocation, not actual fill (`bot_worker.py:146-152`, `175-178`).
   - No partial fill, rejected, cancelled, or unknown fill handling.
6. Position updates / P&L:
   - Position stored in Mongo `bots.current_position` (`bot_worker.py:154-157`, `180-189`).
   - P&L uses decision-time ticker price, not fill price (`bot_worker.py:176-177`).
   - Winning/losing counters increment only when sell order response is non-None (`bot_worker.py:184-187`).
7. Trade logging:
   - `bot_worker.py:124-135`, `201` inserts one `trade_logs` document per cycle, including hold/no-action cycles.
   - `backend/routes/bots.py:210-223` reads logs newest-first.
8. State persistence:
   - Bot state in Mongo (`bots`), user keys encrypted in Mongo.
   - Strategy in-memory state is not persisted: `rsi_scalping.py:35` `last_rsi`; `grid_trading.py:13` `grid_orders`.
   - Worker recreates strategy each cycle (`bot_worker.py:85-92`), so RSI cross logic is effectively disabled and grid order memory is lost.

### Confirmed issues

- `StrategyType.BREAKOUT_MOMENTUM` is declared and sold in ELITE plan (`backend/models.py:27`, `backend/routes/bots.py:35`) but has no implementation and worker returns "not implemented yet" (`bot_worker.py:93-95`).
- No decision-time candle provenance, completeness, staleness, or ordering validation anywhere in worker/strategies.
- KuCoin candle ordering is assumed chronological by strategies, but source does not verify; KuCoin commonly returns newest-first. This is an unknown requiring runtime capture.
- Strategies require `period+1` / `slow_period+1` candles but worker only checks non-empty (`bot_worker.py:111-113`).
- `get_candles` ignores `limit` (`kucoin_service.py:88-97`).
- Timeframe mismatch risk: worker default `"5min"` (`bot_worker.py:109`), model default `"5m"` (`models.py` RSIScalpingParams), strategies default `"5m"`. KuCoin expects `"5min"`.
- RSI `last_rsi` cross-state is never persisted (`rsi_scalping.py:34-75`, `bot_worker.py:85`).
- Grid state is in-memory only (`grid_trading.py:13`, `bot_worker.py:87`).
- Order handling conflates submission with fill; no fill reconciliation (`bot_worker.py:140-152`, `169-178`, `kucoin_service.py:149-170`).
- Billing/downgrade does not stop or restrict running bots; worker does not check subscription (`bot_worker.py:210-212`, `routes/subscription.py`).
- Worker is a daemon thread in the web process (`server.py:25`); process restart interrupts management of open positions.
- Data failure returns without updating bot status except unhandled exceptions (`bot_worker.py:111-118`, `203-208`).
- Trade logs store PII (`bot_user_email`) and no immutable candle references.
- No fees, spread, or slippage in P&L (`bot_worker.py:176-177`).

### Unknowns

- Actual KuCoin candle sort order, timestamp semantics, and whether last bar is forming.
- Actual fill prices, partial fills, and rejection rates.
- Live latency, rate limits, and retry behavior.
- Whether Mongo writes are atomic across bot status and position updates.
- Deployed revision and whether frontend/backend versions match.

## 3. Proposed data schema and replay assumptions

### Research package added (not wired into production)

- `backend/research/__init__.py`
- `backend/research/decision_log.py`
- `backend/research/replay.py`

### Privacy-safe decision-time schema

Market observations:
- `Candle`: immutable, deduplicated by `content_hash` (SHA-256 over symbol, interval, open_time, OHLCV, complete). Includes `receive_time`, `source`, `complete`.
- `DataQuality`: `state` in `{ok, missing, stale, malformed, reordered, failed, incomplete_history}`; `latest_candle_complete`; counts; `age_seconds`; gap count.
- `DecisionSnapshot`: `decision_id`, `decision_time`, `data_receive_time`, `candle_open_time`, symbol, interval, strategy, `strategy_version`, `params_fingerprint`, action, reason, `candle_window` (`CandleWindowManifest` over the complete immutable candle window), `data_quality`, opaque `bot_ref`, `last_price`, provenance. No email/account IDs/secrets.

Order lifecycle (separate records):
- `OrderIntent`: intent id, decision id, symbol, side, type, requested quantity/funds, reference price, created_at.
- `OrderState`: order id, intent id, status in `{submitted, partial, filled, rejected, cancelled, unknown}`, timestamps, filled quantity, avg fill price, fees, reject/unknown reason.
- `Fill`: fill id, order id, quantity, price, fee, timestamp, source.

### Replay assumptions

- Historical entry decisions are held fixed initially.
- Only price data available after entry is used.
- Long-only first pass; short entries are out of scope.
- Fees, spread, slippage, partial fills, and rejection are configurable in `ReplayConfig`; latency is not modeled.
- Gaps: if a bar opens beyond stop/target, use the open price.
- Ambiguous OHLC bars: if both stop and target levels are touched in the same bar, assume stop triggers first (conservative).
- Chronological tuning with an untouched held-out set; holdout is selected by entry timestamp, not by manually chosen IDs. No repeated tuning on held-out data.
- Combined exit evaluation uses stop-first handling when stop and target are touched in the same bar.
- Metrics: net expectancy, average win/loss, largest loss, tail loss, max drawdown, exposure bars, holding time, trade count, fees, fill assumptions, uncertainty/sample-size limits. Win rate alone is not an acceptance criterion.
- Portfolio-level evaluation is required before any exit change because longer holds affect exposure and later entries.

## 4. Proposed changes (separate reviewable scope, not deployed)

No production strategy or execution behavior was changed. Added research-only modules and tests:
- `backend/research/decision_log.py`
- `backend/research/replay.py`
- `tests/test_decision_logging.py`
- `tests/test_exit_replay.py`
- `tests/test_order_states.py`
- `docs/research_review.md`

Recommended future production work (requires owner approval before implementation):
1. Add decision-time capture at `bot_worker.py:106-122` behind an env flag default off.
2. Persist strategy state or move entry/exit decisions to a stateful service.
3. Implement `BREAKOUT_MOMENTUM` or remove it from plans/UI.
4. Add fill reconciliation and distinct order states.
5. Add data-quality gates before strategy evaluation.
6. Keep billing/worker lifecycle separate or add graceful position management on shutdown.

## 5. Exact tests run and results

Command:
`PYTHONPATH=/home/grvulture/projects/cryptobot python3 -m unittest tests.test_decision_logging tests.test_exit_replay tests.test_order_states`

Result: `Ran 87 tests ... OK`.

Coverage provided:
- Candle hash stability and value sensitivity.
- Malformed OHLC detection.
- Data quality classification: ok, forming candle, stale, malformed, reordered, gap/missing, failed, empty, incomplete history.
- Decision snapshot serialization and PII absence.
- Exit policies: stop-loss, take-profit, trailing-stop, time-exit, max-loss, signal exit.
- Short history (no future bars).
- Rejected and partial fills.
- Fee accounting.
- Gap exits using open.
- Ambiguous bar detection.
- Metrics summary and policy comparison.
- Chronological split.
- Distinct order states.

Tests not run:
- Backend integration tests in `backend_test.py` (require live API/Mongo and network).
- Strategy unit tests (require `pandas`/`ta`, not installed in this environment).
- `pytest` suite (pytest not installed; used stdlib `unittest`).
- Any live exchange, billing, or database tests (intentionally not run).

## 3b. Corrected replay assumptions and limitations

- Pre-entry bars are filtered deterministically and cannot affect replay results.
- Price bars must be finite, OHLC-consistent, non-negative volume, timezone-aware, and strictly ordered; duplicate or malformed bars raise.
- `ReplayConfig` and policy parameters are validated; invalid thresholds, fill ratios, negative costs, and unsupported values raise.
- Trailing-stop state updates only after a bar closes; the current bar's high is not assumed to occur before its low.
- Stop-first is applied on ambiguous bars and `ambiguous_bar` is set.
- Combined exits compute the actual first trigger instead of rerunning one policy.
- Entry and exit partial fills are configured separately.
- Spread is modeled on both entry and exit.
- Latency is not modeled; bars are assumed decision-time aligned.
- End-of-window liquidation is reported separately from policy-triggered exits.
- Drawdown is labeled per-trade sequence, not portfolio.
- Sample-size caveat is included for fewer than 30 trades.
- Chronological splitting uses timestamps with purge/embargo for overlapping horizons.

## 3c. Additional corrected assumptions

- Summaries distinguish full policy exits, partial policy exits, full end-of-window liquidations, partial end-of-window liquidations, open positions, rejected entries, and unknown outcomes.
- Partial exits report realized P&L and fees only for exited quantity; residual quantity/value and residual unrealized P&L are reported separately.
- Rejected entries create no held quantity, no exited quantity, no residual value, and no trading fees.
- Ambiguity handling is fixed: combined stop/target triggers use stop-first and set `ambiguous_bar=True`; `conservative_ambiguous` was removed.
- Aggregate fees include every applicable non-rejected outcome once.
- Partial exits allocate entry-side percentage and fixed fees pro rata to exited quantity; residual entry costs are reported separately. Residual unrealized P&L is gross mark-to-market and excludes allocated entry costs; subtract remaining entry costs to reconcile.
- Fixed exit fees are charged to the exit event; fixed entry fees are allocated pro rata across exited and residual quantities.
- Empty future-bar lists return an open/unknown outcome with no indexing into missing bars.
- Empty future-bar lists produce an open/unknown outcome with no indexing into missing bars.
- Rejected entries report zero held, exited, remaining, and value quantities and no fees.
- Latency is not modeled.

## 3c. Additional corrected assumptions (prior)

- Entry and exit fill quantities are now distinct; exit quantity can never exceed held quantity.
- Partial exits are labeled partial and residual exposure is reported.
- Chronological splitting prefers actual exit time, supports caller-supplied end times, and excludes unknown horizons conservatively.
- Candle content hashes are independently recomputed; latest-candle completeness is verified.
- Combined-exit ambiguity is defined as stop-like plus target-like triggers in the same bar.
- Empty policy lists are rejected.
- `exit_latency_bars` and ReplayConfig `max_loss_pct` were removed; latency is unsupported and max-loss thresholds come from `MaxLossPolicy`.
- SignalExitPolicy signals align to the filtered future-bar sequence.

## 6. Remaining risks and owner decisions required

Risks:
- Replay results are synthetic until real decision-time data is captured.
- Candle ordering and forming-bar semantics remain unverified.
- No actual fill data; fill assumptions are placeholders.
- Single-policy comparison may overstate benefit; portfolio-level evaluation still needed.
- Research code is not integrated, so production behavior is unchanged and unmeasured.
- The order-state model does not validate transitions or reconcile fills.

Owner decisions required:
1. Approve the proposed privacy-safe schema and retention policy.
2. Approve whether to capture decision-time data in production and behind which flag.
3. Approve fee/spread/slippage/fill assumptions and conservative ambiguous-bar rule.
4. Approve held-out period and chronological validation protocol.
5. Approve acceptance gates (metrics thresholds) before any rollout.
6. Decide whether to implement or remove `BREAKOUT_MOMENTUM`.
7. Decide whether billing downgrades should stop bots immediately or gracefully.
8. Decide whether worker should be separate from web process.

## 7. Research-only shadow runner (implemented separately)

### Purpose and safety
A separate, manually invoked shadow runner now exists at
`backend/research/shadow_runner.py` with a public-only adapter at
`backend/research/kucoin_public.py`. It is research-only and is NOT imported
by `backend/server.py`, FastAPI lifespan, Docker/Compose startup, or
`backend/worker/bot_worker.py`. It never places or cancels orders and never
uses account, balance, billing, or private trading endpoints. It has no Mongo
dependency and uses no API keys, secrets, `.env` contents, or personal data.

### Official KuCoin documentation check
Checked on 2026-12-23 against KuCoin's official REST documentation at
`https://www.kucoin.com/docs-new/rest/spot-trading/market-data/get-klines`
and the related level-1 order book documentation. The endpoint and parameter
shapes above are documented, but the reviewed static documentation did not
conclusively establish response ordering or timestamp semantics for candles.
Runtime observations (newest-first rows) are therefore not treated as
verified documentation. The runner preserves raw rows. In strategy mode it may normalize a strictly
monotonic, unique, gap-checked descending window into a separate
chronological copy; mixed, duplicate, gappy, malformed, or ambiguous input
abstains. Descending handling is supported from the owner's repeated observed
captures and explicit validation, not from an official KuCoin guarantee.

- Candles: `GET https://api.kucoin.com/api/v1/market/candles` with
  `symbol` (e.g. `BTC-USDT`) and `type` (official interval string such as
  `5min`). Response is `{"code":"200000","data":[[openTime, open, close,
  high, low, volume, turnover], ...]}`. Ordering: not conclusively documented.
  Timestamps: epoch seconds in observed responses, but not treated as a
  verified guarantee.
- Reference price: `GET https://api.kucoin.com/api/v1/market/orderbook/level1`
  with `symbol`; the `price` field is used as the public reference price.
Both endpoints are public and require no authentication. The adapter does not
sign requests and performs no sorting/repair.

### Invocation
Capture-only (no strategy evaluation, no ticker):
```
PYTHONPATH=/home/grvulture/projects/cryptobot python3 -m backend.research.shadow_runner \
  --capture-only --symbol BTC-USDT --interval 5min --cycles 1 --candle-limit 100
```
Strategy-evaluation mode (requires pandas/ta and an explicitly verified timestamp unit):
```
PYTHONPATH=/home/grvulture/projects/cryptobot python3 -m backend.research.shadow_runner \
  --symbol BTC-USDT --interval 5min --timestamp-unit seconds --cycles 1
```
One mocked/local test cycle:
```
PYTHONPATH=/home/grvulture/projects/cryptobot python3 -m unittest tests.test_shadow_runner
```
Manual bounded shadow session (after code and KuCoin doc review):
```
PYTHONPATH=/home/grvulture/projects/cryptobot python3 -m backend.research.shadow_runner \
  --symbol BTC-USDT --interval 5min --cycles 1 --candle-limit 100
```
Repeated polling requires an explicit option, e.g. `--cycles 5
--poll-interval-seconds 300`. No cron or continuous daemon is installed.

### Configuration and strategies
- Default symbol is `BTC-USDT` but is explicitly configurable via `--symbol`.
  No scanner or dynamic symbol selection is enabled.
- Interval must be one of the verified KuCoin values (`1min`, `3min`,
  `5min`, `15min`, `30min`, `1hour`, `2hour`, `4hour`, `6hour`, `8hour`,
  `12hour`, `1day`, `1week`). Aliases such as `5m` are rejected; no silent
  timeframe conversion occurs.
- Strategy parameters are configurable via `--params-file` (JSON). Timeframe
  fields must equal the configured interval.
- Included strategies: `rsi_scalping`, `grid_trading`, `bollinger_bands`,
  `ma_crossover`. Each runs in an independent instance with isolated virtual
  position state.
- Excluded: `BREAKOUT_MOMENTUM` remains declared but unimplemented and is
  not evaluated.

### Data quality and forming-candle policy
- Raw candle order is preserved; the runner never overwrites the raw
  response. In strategy mode, a separate copy may be normalized after strict
  validation:
  * strictly descending, otherwise valid windows are reversed into
    chronological order;
  * strictly ascending, otherwise valid windows are copied unchanged;
  * mixed, duplicate, gappy, malformed, or ambiguous windows abstain and are
    not sorted into apparent validity.
  The newest candle is identified by timestamp, not array index. If it is not
  complete, it is retained in raw storage but excluded from strategy input.
  `raw_order`, `normalized`, and `normalization_reason` are recorded.
  `strategy_input_is_raw_copy` is true only when the strategy-input sequence
  exactly equals the raw sequence in values and order; it is false after
  reversal or candle exclusion. Capture-only records omit this field because
  there is no strategy input.
  Raw and strategy-window metadata are deliberately separate:
  - `raw_first_open_time` / `raw_last_open_time`: first and last rows as
    received;
  - `raw_newest_open_time` / `raw_newest_complete`: candle with the greatest
    parsed timestamp and its completeness, regardless of raw array position;
  - `strategy_window_first_open_time` / `strategy_window_last_open_time` /
    `strategy_window_latest_complete`: first, final, and completeness of the
    chronological window actually passed to the strategy.
  If the raw newest candle is forming and excluded, it remains raw-newest
  metadata only; the strategy window ends at the newest completed candle
  actually used. The manifest's `end_open_time` and
  `latest_candle_complete` describe that strategy window.
  Official KuCoin documentation still does not guarantee response ordering or
  timestamp semantics; descending handling reflects repeated user-reported
  captures plus explicit validation, not an exchange contract.
- A bar is marked complete only when its full interval has elapsed by fetch
  time. The newest candle is identified by timestamp. If it is incomplete
  (forming), it is retained in raw storage but excluded from the strategy
  input; strategy evaluation can still proceed with the remaining complete
  bars when enough history remains.
- Abstention also occurs for API failures, empty/malformed/non-numeric rows,
  duplicate timestamps, gaps, stale data, insufficient history, reference
  price failure, or manifest construction failure. Abstained cycles still
  produce shadow decision records.
- Virtual positions are hypothetical only: created only from a shadow BUY
  signal, closed only from a shadow SELL signal, with an assumed entry
  reference price and hypothetical P&L. No exchange order is created and no
  account position is used.

### Storage, privacy, and retention
- Decisions are appended as JSON Lines to
  `backend/research/data/shadow_decisions.jsonl` by default (configurable via
  `--storage-path`). This path is gitignored.
- Records contain no email, account ID, API key, order ID, or personal data.
  `bot_ref` is null.
- Each decision references the full immutable candle window via
  `CandleWindowManifest`, not only the latest candle.
- File rotation occurs when the sink exceeds `--max-file-bytes` (default 10
  MiB); the old file is renamed with a timestamp. Operators may inspect or
  remove files under `backend/research/data/` directly; they are disposable
  research artifacts.
- Failed fetches and abstentions are recorded without secrets or raw request
  headers.

### Test execution status (Checkpoint 2 final tree)
Commands run:
```
PYTHONPATH=/home/grvulture/projects/cryptobot .venv/bin/python -m unittest tests.test_decision_logging tests.test_exit_replay tests.test_order_states tests.test_shadow_runner
```
Observed: `Ran 146 tests in 0.119s ... OK` using the project virtual
environment with pandas/ta/numpy installed. No tests were skipped in that run.

### Limitations
- Shadow signals are not orders, fills, realized P&L, or evidence of an edge.
- This does not validate execution quality, profitability, slippage, fees, or
  live risk controls.
- Candle ordering/forming-bar semantics are recorded as observed. Only
  validated ascending or strictly descending windows are accepted; ambiguous,
  mixed, duplicate, gappy, or malformed windows still abstain. KuCoin
  documentation does not guarantee the observed order.
- Strategy state persistence across process restarts is not implied; a new
  process starts a new session ID. Reconstructing state from shadow records
  must be explicit and is not performed automatically.

### Durable candle reconstruction
- Each cycle appends a `candle_window` JSONL record containing the exact raw
  candle rows (original order), raw content hashes, strategy-input rows,
  identity flag, manifest hash, timestamp-unit interpretation, and completeness.
- Each decision record also carries `raw_candle_rows` and
  `strategy_input_rows`, plus its `CandleWindowManifest`.
- A later replay can reconstruct the exact raw rows and strategy inputs from
  the JSONL records without relying on in-memory objects. If data is missing,
  reconstruction fails closed.

### Grid configuration
- Grid no longer constructs with `None` bounds. Explicit `lower_price` and
  `upper_price` are required, along with positive integer `grid_levels`.
- Missing or invalid grid configuration disables only the grid strategy and
  records a configuration abstention; other valid strategies can still run.
- No default grid bounds are invented.

### Timestamp semantics
- Official KuCoin documentation reviewed on 2026-12-23 did not conclusively
  establish timestamp units or completeness semantics.
- `timestamp_unit` must be explicitly set to `seconds` or `milliseconds`;
  the default `unverified` makes numeric timestamps ambiguous and causes
  abstention. Seconds/milliseconds heuristics are not treated as exchange
  contracts.
- Raw timestamp values are preserved in raw candle rows. Forming/completed-bar
  handling is only applied under an explicitly verified interpretation.

### Tests added
- `tests/test_shadow_runner.py` covers independent strategy evaluation,
  exact candle/reference-price recording, abstentions, isolation, session reset,
  durable raw/strategy-input reconstruction, grid configuration, timestamp
  semantics, and absence of order calls/credentials. Tests use fake public-data
  clients and synthetic fixtures only.
