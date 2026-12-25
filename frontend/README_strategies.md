1. RSI Scalping
Best-fit scanner: Range-Bound / Low-Trend Scanner
Secondary fit: Top-10 Volume Scanner

2. Smart Grid (Auto)
Best-fit scanner: Range-Bound / Low-Trend Scanner
Secondary fit: Top-10 Volume Scanner

3. Bollinger Bands
Best-fit scanner: Volatility Contraction Scanner
Secondary fit: Breakout Watchlist Scanner
	Breakout Watchlist works well only if the Bollinger logic supports squeeze-breakout trades, not mid-band fades.

4. MA Crossover (Moving Average Trend)
Best-fit scanner: Top-10 Movers Scanner
Secondary fit: Breakout Watchlist Scanner
	Breakout Watchlist is effective if volume confirmation is enforced, otherwise whipsaws dominate.

5. Breakout Momentum
Best-fit scanner: Breakout Watchlist Scanner
Secondary fit: Volatility Contraction Scanner
Optional: Top-10 Movers Scanner
	How Top-10 Movers should be used
	Apply filters:
	Exclude moves > X% in last N candles
	Require volume expansion after initial spike
	Lower position size compared to Breakout Watchlist entries
	Faster profit-taking and tighter stops

📌 EVENT-DRIVEN (isolated) STRATEGIES

1. New Listing Momentum
Event Type
    First-ever spot listing on an exchange
Market Characteristics
    No historical structure
    Violent price discovery
    Extremely thin order books initially
    High probability of slippage and halts
What the bot trades
    Only brand-new listings
    First N minutes/hours after listing
Non-Negotiable Constraints
    Fixed, small position size
    Mandatory hard stop
    Mandatory max holding time
    No indicator-based logic
    Volume + price action only
Who this is for
    Advanced users
    Explicitly speculative
    Clearly labeled as such

2. Listing Event Breakout
Event Type
    Secondary listing events:
        New exchange listing
        Major exchange pair added
        Market expansion event (e.g., USDT pair added)
Market Characteristics
    Existing price history
    Known volatility profile
    Strong but structured momentum
What the bot trades
    Assets already trading elsewhere
    Sudden liquidity/venue expansion events
Compatible Logic
    Breakout Momentum–style execution
    Volume expansion confirmation
    Tight stops, fast exits
Scanner Input
    Event detection + Breakout Watchlist logic

/*************************************************************/
TIMEFRAMES

RSI Scalping           → 1m / 3m
Smart Grid (Auto)      → 3m / 5m
Bollinger Bands        → 5m / 15m
MA Crossover           → 15m / 1h
Breakout Momentum      → 5m / 15m
New Listing Momentum   → 1m only
Listing Event Breakout → 1m / 5m

/*************************************************************/

PERSONAL EXPERIENCE:
Breakout Momentum: Fail
RSI - Top Movers: Success
New Listings: Success