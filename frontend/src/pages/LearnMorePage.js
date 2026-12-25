import React from 'react';
import { Link } from 'react-router-dom';
import { Shield, BarChart3, Lock, TrendingUp } from 'lucide-react';
import cryboHorizontal from '@/assets/crybo-horizontal.png';
import Navbar from '@/components/Navbar';

const LearnMorePage = () => {
  return (
    <div className="min-h-screen bg-background flex flex-col" data-testid="learn-more-page">
      <Navbar />
      
      {/* Main content */}
      <main className="flex-1 px-4 py-10">
        <div className="max-w-5xl mx-auto space-y-12">
          {/* Hero / Intro */}
          <section>
            <h1 className="text-3xl sm:text-4xl font-outfit font-bold mb-3">
              <img src={cryboHorizontal} alt="Crybo Trader horizontal" />
            </h1>
            <br />
            <p className="text-neutral-400 max-w-3xl">
              Crybo Trader is an automated trading platform designed for serious crypto traders.
              This page explains the strategies our bots use, how our scanners find opportunities,
              the analytics we provide, and the principles behind our security and privacy model.
            </p>
          </section>

          {/* Trading Strategies */}
          <section>
            <h2 className="text-2xl font-outfit font-semibold mb-2">Trading Strategies</h2>
            <p className="text-neutral-400 mb-4 max-w-3xl">
              Our bots are built around clear, rules-based strategies. There is no guesswork and no
              discretionary override from our side. You always remain in control of your allocation and risk.
            </p>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              <div className="card">
                <h3 className="text-lg font-outfit font-semibold mb-1">RSI Scalping</h3>
                <p className="text-neutral-400 text-sm">
                  Uses the Relative Strength Index (RSI) to identify short-term overbought and oversold
                  conditions. The bot looks for sharp pullbacks and mean-reversion setups and executes
                  small, frequent trades within a predefined risk budget.
                </p>
              </div>
              <div className="card">
                <h3 className="text-lg font-outfit font-semibold mb-1">Smart Grid (Auto)</h3>
                <p className="text-neutral-400 text-sm">
                  Places staggered buy and sell orders in a price grid. This strategy is designed for
                  choppy or sideways markets, aiming to capture profit on oscillations while keeping
                  position sizing and exposure under control.
                </p>
              </div>
              <div className="card">
                <h3 className="text-lg font-outfit font-semibold mb-1">Bollinger Bands</h3>
                <p className="text-neutral-400 text-sm">
                  Uses Bollinger Bands to measure volatility and identify expansion and contraction
                  in price. The bot reacts when price moves to statistically stretched areas of the band
                  structure and manages exits using predefined profit targets and stop levels.
                </p>
              </div>
              <div className="card">
                <h3 className="text-lg font-outfit font-semibold mb-1">MA Crossover (Trend Following)</h3>
                <p className="text-neutral-400 text-sm">
                  Uses fast and slow moving averages to identify trend direction. When the fast average
                  moves above or below the slow average, the bot considers that a potential trend shift
                  and can enter or exit positions according to your configuration.
                </p>
              </div>
              <div className="card">
                <h3 className="text-lg font-outfit font-semibold mb-1">Breakout Momentum Strategy</h3>
                <p className="text-neutral-400 text-sm">
                  Focuses on price breaking above recent resistance levels with confirming volume.
                  The bot looks for assets trading at or above prior highs, with stronger-than-usual
                  activity, and enters according to predefined risk and position-size rules when those
                  breakout conditions are met.
                </p>
              </div>
            </div>
          </section>

          {/* Scanner Strategies */}
          <section>
            <h2 className="text-2xl font-outfit font-semibold mb-2">Market Scanner Strategies</h2>
            <p className="text-neutral-400 mb-4 max-w-3xl">
              Scanners continuously review the market and surface pairs that match specific conditions.
              They do not open trades themselves; instead, they provide the universe of symbols your
              bots can act on.
            </p>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              <div className="card">
                <h3 className="text-lg font-outfit font-semibold mb-1">Top-10 Volume Scanner</h3>
                <p className="text-neutral-400 text-sm">
                  Tracks the coins with the highest trading volume over a rolling window. This helps
                  focus your bots on liquid markets where orders can be executed more reliably.
                </p>
              </div>
              <div className="card">
                <h3 className="text-lg font-outfit font-semibold mb-1">Top-10 Movers Scanner</h3>
                <p className="text-neutral-400 text-sm">
                  Monitors percentage price change and highlights assets with the strongest upside or
                  downside moves. This is useful for volatility-driven strategies and short-term
                  opportunities.
                </p>
              </div>
              <div className="card">
                <h3 className="text-lg font-outfit font-semibold mb-1">New Listings Scanner</h3>
                <p className="text-neutral-400 text-sm">
                  Watches for newly listed pairs on supported exchanges. New listings can be highly
                  volatile; the scanner simply identifies them and leaves allocation and risk entirely
                  in your hands.
                </p>
              </div>
              <div className="card">
                <h3 className="text-lg font-outfit font-semibold mb-1">Breakout Watchlist Scanner</h3>
                <p className="text-neutral-400 text-sm">
                  Looks for pairs trading close to recent highs with increasing volume. These are
                  candidates for potential breakouts, which you can pair with your trend-following
                  strategies if that matches your approach.
                </p>
              </div>
            </div>
          </section>

          {/* Real-time Analytics */}
          <section>
            <h2 className="text-2xl font-outfit font-semibold mb-2">Real-Time Analytics</h2>
            <p className="text-neutral-400 mb-4 max-w-3xl">
              Crybo Trader provides live insights into what your bots are doing, so you can monitor
              performance and risk without digging through raw exchange logs.
            </p>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
              <div className="card">
                <div className="flex items-center gap-2 mb-2">
                  <BarChart3 size={18} className="text-primary" />
                  <h3 className="text-sm font-outfit font-semibold">Per-bot PnL and stats</h3>
                </div>
                <p className="text-neutral-400 text-sm">
                  View profit and loss, number of trades, win/loss counts, and average trade duration
                  per bot, so you can quickly identify which configurations are performing as expected.
                </p>
              </div>
              <div className="card">
                <div className="flex items-center gap-2 mb-2">
                  <TrendingUp size={18} className="text-primary" />
                  <h3 className="text-sm font-outfit font-semibold">Portfolio-level overview</h3>
                </div>
                <p className="text-neutral-400 text-sm">
                  Aggregate metrics across all bots and pairs, including total deployed capital,
                  realized and unrealized PnL, and basic drawdown information.
                </p>
              </div>
              <div className="card">
                <div className="flex items-center gap-2 mb-2">
                  <svg
                    className="text-primary"
                    width="18"
                    height="18"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  >
                    <polygon points="6 4 14 12 6 20 6 4"></polygon>
                    <line x1="16" y1="4" x2="16" y2="20"></line>
                  </svg>
                  <h3 className="text-sm font-outfit font-semibold">Execution and risk events</h3>
                </div>
                <p className="text-neutral-400 text-sm">
                  Track important events such as failed orders, hit stop-losses, and paused bots,
                  so that operational issues do not go unnoticed.
                </p>
              </div>
            </div>
          </section>

          {/* Security & Privacy */}
          <section>
            <h2 className="text-2xl font-outfit font-semibold mb-2">Security and Privacy</h2>
            <p className="text-neutral-400 mb-4 max-w-3xl">
              Your exchange accounts and personal data are handled according to strict security and
              privacy principles. Crybo Trader is designed so that you stay in control at all times.
            </p>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
              <div className="card">
                <div className="flex items-center gap-2 mb-2">
                  <Lock size={18} className="text-primary" />
                  <h3 className="text-sm font-outfit font-semibold">API key permissions</h3>
                </div>
                <p className="text-neutral-400 text-sm">
                  Bots connect to your exchange using API keys with trading-only permissions.
                  Withdrawal access is never required and should remain disabled on your exchange
                  account settings.
                </p>
              </div>
              <div className="card">
                <div className="flex items-center gap-2 mb-2">
                  <Shield size={18} className="text-primary" />
                  <h3 className="text-sm font-outfit font-semibold">Data handling</h3>
                </div>
                <p className="text-neutral-400 text-sm">
                  We only store the information needed to run your bots and display analytics.
                  Strategy logic is rules-based and does not require access to your personal
                  identity documents or unrelated data.
                </p>
              </div>
              <div className="card">
                <div className="flex items-center gap-2 mb-2">
                  <svg
                    className="text-primary"
                    width="18"
                    height="18"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  >
                    <line x1="4" y1="6" x2="20" y2="6" />
                    <circle cx="10" cy="6" r="2" />
                    <line x1="4" y1="12" x2="20" y2="12" />
                    <circle cx="14" cy="12" r="2" />
                    <line x1="4" y1="18" x2="20" y2="18" />
                    <circle cx="8" cy="18" r="2" />
                  </svg>
                  <h3 className="text-sm font-outfit font-semibold">You remain in control</h3>
                </div>
                <p className="text-neutral-400 text-sm">
                  You can start, stop, or modify bots at any time. Allocation limits per plan are
                  clearly defined, and there is no hidden leverage or automated risk escalation.
                </p>
              </div>
            </div>
            <p className="text-neutral-500 text-xs mt-4">
              Nothing on this page or within Crybo Trader constitutes financial advice. Crypto trading
              carries significant risk, and you should only trade with capital you can afford to lose.
            </p>
          </section>

          {/* Call to action */}
          <section className="pt-4 border-t border-neutral-900">
            <div className="flex flex-col sm:flex-row items-center justify-between gap-4">
              <div>
                <h2 className="text-xl font-outfit font-semibold mb-1">Ready to put this into action?</h2>
                <p className="text-neutral-400 text-sm max-w-xl">
                  Choose a plan that matches your risk tolerance and number of bots, then connect your
                  exchange and deploy strategies in a controlled way.
                </p>
              </div>
              <div className="flex gap-3">
                <Link to="/plans" className="btn-secondary">
                  View Pricing
                </Link>
                <Link to="/register" className="btn-primary">
                  Get Started
                </Link>
              </div>
            </div>
          </section>
        </div>
      </main>
    </div>
  );
};

export default LearnMorePage;
