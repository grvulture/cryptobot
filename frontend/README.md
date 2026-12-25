📌 TRADING STRATEGIES (Regime-Based)

1. RSI Scalping
Executes short-term scalps based on Relative Strength Index overbought/oversold levels.

2. Grid Trading
Places buy/sell orders in a predefined grid to profit from sideways markets and volatility.

3. Bollinger Bands
Enters trades when price expands or contracts relative to Bollinger Band deviations.

4. MA Crossover (Moving Average Trend)
Generates long/short entries when fast and slow moving averages cross.

5. Breakout Momentum Strategy
Enters trades when price breaks key support/resistance with strong volume.
Works especially well on trending assets.
Very common in automated trading systems (e.g., Pionex, HaasBot, 3Commas).

📌 SCANNER STRATEGIES
(Used only by regime-based strategies)

1. Top-10 Volume Scanner
Finds coins with the highest 24h trading volume.

2. Top-10 Movers Scanner
Detects assets with the largest % change (up or down).

3. Breakout Watchlist Scanner
Detects pairs approaching key support/resistance with increasing volume.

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

# ===================================================================================================
# OBSOLETE #
# ======== #
📌 1. Free Plan 
Active bots: 1 
Scanner strategies: 1 (Top-10 Volume Scanner) 
Trading strategies: 1 (RSI Scalping) 
Max allocation: $/€ 100 
Support tier: Basic Support (provided through a support gateway with pre-defined questions and answers) 

📌 2. Standard Plan 
Active bots: 3 
Scanner strategies: 2 (Top-10 Volume and Top-10 Movers) 
Trading strategies: 2 (RSI Scalping and Grid Trading) 
Max allocation: $/€ 1000 
Support tier: Advanced Support (Free plan + email support) 

📌 3. Pro Plan 
Active bots: 10 
Scanner strategies: 3 (Standard plan + New Listings Scanner) 
Trading strategies: 3 (Standard plan + Bollinger Bands) 
Max allocation: $/€ 10,000 
Support tier: Priority Support (Standard plan + support chat with bot) 

📌 4. Elite Plan 
Active bots: 50 
Scanner strategies: All 5 scanner strategies included 
Trading strategies: All 4 trading strategies included 
Max allocation: $/€ 100,000 
Support tier: Dedicated 24/7 priority support (Pro plan + human support chat when agent is available)

# ===================================================================================================

📌 Replicating KuCoin bots

Short answer: **yes, in spirit** you can – you just can’t literally clone KuCoin’s proprietary code, branding, or marketing claims. But you *can* implement the same **strategy families** (grid, DCA, rebalancing, etc.) inside Crybo over time.

Let’s break it down in a practical way for your app.

---

## 1. What “replicating KuCoin bots” actually means

KuCoin’s bots are mostly standardized quant patterns:

* **Spot Grid Bot** → place layered buy/sell limit orders in a price range
* **Futures Grid Bot** → same idea but on futures (with leverage)
* **DCA Bot** → fixed amount or value at fixed intervals
* **Smart Rebalance** → keep a portfolio at target % allocations
* **Infinity Grid** / **Martingale**, etc. → variations on grids / scaling-in

You can absolutely build your own versions:

* Call them **“Grid Bot (Crybo)”**, **“DCA Accumulator”**, **“Smart Rebalance”**, etc.
* Implement the behavior based on standard quant logic and what KuCoin publicly documents.
* Do **not** say “KuCoin Grid Bot” or imply it’s KuCoin’s official bot.

So conceptually: ✅ **yes**, legally/brand-wise: just don’t imply it’s theirs.

---

## 2. How this fits into your current architecture

You already have a `bots` collection with fields like:

```json
{
  "strategy": "rsi_scalping",
  "scanner": "top_volume",
  "allocation_amount": 50,
  "params": { ... }
}
```

Replicating KuCoin-style bots just means:

1. **Add new `strategy` types**

   * `grid_spot`
   * `dca_spot`
   * `smart_rebalance`
   * (later) `grid_futures`, etc. if you ever touch futures

2. **Define `params` schemas per strategy**, e.g. for a grid bot:

   ```json
   "params": {
     "pair": "BTC-USDT",
     "lower_price": 55000,
     "upper_price": 65000,
     "grid_levels": 25,
     "mode": "arithmetic",      // or "geometric"
     "take_profit_type": "range", // or "per_grid"
     "max_active_orders": 25
   }
   ```

3. **Extend the strategy engine**

   In your execution layer, something like:

   ```python
   if bot.strategy == "grid_spot":
       run_grid_bot(bot, kucoin_client)
   elif bot.strategy == "dca_spot":
       run_dca_bot(bot, kucoin_client)
   ...
   ```

   Each `run_*` implements the logic for managing orders, checking fills, placing next orders, etc.

4. **Frontend**

   * Add forms to configure those params, roughly like KuCoin’s UI (range sliders, grid count, etc.).
   * Reuse your existing bot-creation flow, just with different param, label, and helper text.

---

## 3. Strategy families you can add (high level)

### 🧱 Grid Bot (Spot)

Core behavior:

* Pick **range** `[lower, upper]`
* Split into **N grid lines**
* Place alternating **buy** and **sell** limit orders
* When a buy fills → place a sell above
* When a sell fills → place a buy below

You can support the same knobs as KuCoin:

* Arithmetic vs geometric grid spacing
* “Total investment” vs “per grid order size”
* Optional stop-loss and take-profit outside the grid

### 📈 DCA Bot

Core behavior:

* Every `X` hours/days/weeks:

  * Buy `fixed_usdt_amount` of a pair
* Optional:

  * Max number of periods
  * Stop if price drops below X% from initial
  * Stop after total investment reached

### 📊 Smart Rebalance Bot

Core behavior:

* User defines a **portfolio**:

  ```json
  "params": {
    "assets": [
      { "symbol": "BTC", "target_pct": 50 },
      { "symbol": "ETH", "target_pct": 30 },
      { "symbol": "SOL", "target_pct": 20 }
    ],
    "rebalance_trigger_pct": 5
  }
  ```
* Periodically:

  * Fetch current holdings + prices
  * Compute actual % vs target %
  * If deviation > threshold → place trades to rebalance

---

## 4. What KuCoin has that you *won’t* replicate 1:1

Things that are “exchange magic”:

* Their **exact** fee discounts or special order matching rules
* Any **internal risk throttling / safeguards** they keep server-side
* Their internal **position accounting** / “Bot Account” balance routing

You will be using *public* KuCoin API + your own logic on your server. That’s normal and fine.

---

## 5. Important considerations before you go big on this

1. **Backtesting**
   Before you ship a “Grid Bot” to users, you really want at least a simple backtest engine to simulate:

   * Fee impact
   * Slippage assumptions
   * Partial fills
   * Trending vs ranging markets

2. **Risk & Compliance**
   Once you offer many strategies, you must be more explicit in the UI:

   * “This is not guaranteed profit.”
   * “High-frequency grid bots can generate lots of fees.”
   * “Leverage can increase risk of liquidation” (if you ever touch futures).

3. **Support & UX**
   KuCoin gets a ton of “why didn’t my bot make money?” questions.
   To avoid that, you’ll want:

   * Clear explanations per strategy type
   * Simple “Recommended presets” and **Advanced mode**
   * Good logs: show every trade and explain why it was taken

---

## 6. Suggested roadmap for Crybo

If you want a sane order:

1. **Polish current RSI / trend / breakout bots**
2. Add **Spot Grid Bot (Crybo Grid)**
3. Add **DCA Accumulator** (simple to implement, great for “set and forget”)
4. Later: **Smart Rebalance**
5. Much later (and only if you *really* want): futures-based stuff

If you tell me which one you want to start with (e.g. “Grid Bot first”), I can design:

* The exact Mongo `params` schema
* Backend execution loop sketch
* Frontend form layout & validation

all tailored to the codebase you already have.


# ===================================================================================================


# Getting Started with Create React App

This project was bootstrapped with [Create React App](https://github.com/facebook/create-react-app).

## Available Scripts

In the project directory, you can run:

### `npm start`

Runs the app in the development mode.\
Open [http://localhost:3000](http://localhost:3000) to view it in your browser.

The page will reload when you make changes.\
You may also see any lint errors in the console.

### `npm test`

Launches the test runner in the interactive watch mode.\
See the section about [running tests](https://facebook.github.io/create-react-app/docs/running-tests) for more information.

### `npm run build`

Builds the app for production to the `build` folder.\
It correctly bundles React in production mode and optimizes the build for the best performance.

The build is minified and the filenames include the hashes.\
Your app is ready to be deployed!

See the section about [deployment](https://facebook.github.io/create-react-app/docs/deployment) for more information.

### `npm run eject`

**Note: this is a one-way operation. Once you `eject`, you can't go back!**

If you aren't satisfied with the build tool and configuration choices, you can `eject` at any time. This command will remove the single build dependency from your project.

Instead, it will copy all the configuration files and the transitive dependencies (webpack, Babel, ESLint, etc) right into your project so you have full control over them. All of the commands except `eject` will still work, but they will point to the copied scripts so you can tweak them. At this point you're on your own.

You don't have to ever use `eject`. The curated feature set is suitable for small and middle deployments, and you shouldn't feel obligated to use this feature. However we understand that this tool wouldn't be useful if you couldn't customize it when you are ready for it.

## Learn More

You can learn more in the [Create React App documentation](https://facebook.github.io/create-react-app/docs/getting-started).

To learn React, check out the [React documentation](https://reactjs.org/).

### Code Splitting

This section has moved here: [https://facebook.github.io/create-react-app/docs/code-splitting](https://facebook.github.io/create-react-app/docs/code-splitting)

### Analyzing the Bundle Size

This section has moved here: [https://facebook.github.io/create-react-app/docs/analyzing-the-bundle-size](https://facebook.github.io/create-react-app/docs/analyzing-the-bundle-size)

### Making a Progressive Web App

This section has moved here: [https://facebook.github.io/create-react-app/docs/making-a-progressive-web-app](https://facebook.github.io/create-react-app/docs/making-a-progressive-web-app)

### Advanced Configuration

This section has moved here: [https://facebook.github.io/create-react-app/docs/advanced-configuration](https://facebook.github.io/create-react-app/docs/advanced-configuration)

### Deployment

This section has moved here: [https://facebook.github.io/create-react-app/docs/deployment](https://facebook.github.io/create-react-app/docs/deployment)

### `npm run build` fails to minify

This section has moved here: [https://facebook.github.io/create-react-app/docs/troubleshooting#npm-run-build-fails-to-minify](https://facebook.github.io/create-react-app/docs/troubleshooting#npm-run-build-fails-to-minify)
