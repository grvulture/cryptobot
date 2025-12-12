import React from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';
import Navbar from '@/components/Navbar';

const PlanComparisonPage = () => {
  const { user } = useAuth();

  const currentPlanKey = (user?.subscription_plan || 'free').toLowerCase();

  const renderPlanButton = (planKey) => {
    if (!user) return null;

    const isCurrent = currentPlanKey === planKey;

    if (isCurrent) {
      return (
        <button
          className="btn-secondary text-xs sm:text-sm cursor-default opacity-70"
          disabled
        >
          Current Plan
        </button>
      );
    }

    // For now, we only route paid plan changes through the upgrade flow.
    if (planKey === 'free') {
      return null;
    }

    return (
      <Link
        to={`/upgrade?plan=${planKey}&interval=monthly`}
        className="btn-primary text-xs sm:text-sm"
      >
        Choose Plan
      </Link>
    );
  };

  return (
    <div className="min-h-screen bg-background flex flex-col" data-testid="plan-comparison-page">
      <Navbar />

      {/* Main content */}
      <main className="flex-1 px-4 py-10">
        <div className="max-w-5xl mx-auto space-y-8">
          <section>
            <h1 className="text-3xl sm:text-4xl font-outfit font-bold mb-3">
              Plan Comparison
            </h1>
            <p className="text-neutral-400 max-w-3xl">
              This table summarizes what is included in each Crybo Trader plan so you can quickly
              match the right level to your number of bots, strategies, and support needs. All limits
              are clearly defined to avoid surprises.
            </p>
          </section>

          <section className="card overflow-x-auto">
            <table className="w-full text-sm text-left border-collapse">
              <thead>
                <tr className="border-b border-neutral-800 text-neutral-400">
                  <th className="py-3 pr-4 font-normal">Feature</th>
                  <th className="py-3 px-4 font-normal font-26 color-green">Free</th>
                  <th className="py-3 px-4 font-normal font-26 color-green">Standard</th>
                  <th className="py-3 px-4 font-normal font-26 color-green">Pro</th>
                  <th className="py-3 pl-4 font-normal font-26 color-green">Elite Trader</th>
                </tr>
              </thead>
              <tbody className="text-neutral-200">
                <tr className="border-b border-neutral-900">
                  <td className="py-3 pr-4 align-top">Active bots</td>
                  <td className="py-3 px-4 align-top">1</td>
                  <td className="py-3 px-4 align-top">Up to 3</td>
                  <td className="py-3 px-4 align-top">Up to 10</td>
                  <td className="py-3 pl-4 align-top">Up to 50</td>
                </tr>
                <tr className="border-b border-neutral-900">
                  <td className="py-3 pr-4 align-top">Scanner strategies</td>
                  <td className="py-3 px-4 align-top">
                    1<br />
                    <span className="text-neutral-400 text-xs">
                      Top-10 Volume Scanner
                    </span>
                  </td>
                  <td className="py-3 px-4 align-top">
                    2<br />
                    <span className="text-neutral-400 text-xs">
                      Top-10 Volume, Top-10 Movers
                    </span>
                  </td>
                  <td className="py-3 px-4 align-top">
                    3<br />
                    <span className="text-neutral-400 text-xs">
                      Standard plan scanners + New Listings Scanner
                    </span>
                  </td>
                  <td className="py-3 pl-4 align-top">
                    All current scanner strategies<br />
                    <span className="text-neutral-400 text-xs">
                      Includes Top-10 Volume, Top-10 Movers, New Listings, Breakout Watchlist, and any additional scanners we add.
                    </span>
                  </td>
                </tr>
                <tr className="border-b border-neutral-900">
                  <td className="py-3 pr-4 align-top">Trading strategies</td>
                  <td className="py-3 px-4 align-top">
                    1<br />
                    <span className="text-neutral-400 text-xs">RSI Scalping</span>
                  </td>
                  <td className="py-3 px-4 align-top">
                    2<br />
                    <span className="text-neutral-400 text-xs">
                      RSI Scalping, Grid Trading
                    </span>
                  </td>
                  <td className="py-3 px-4 align-top">
                    3<br />
                    <span className="text-neutral-400 text-xs">
                      Standard plan strategies + Bollinger Bands
                    </span>
                  </td>
                  <td className="py-3 pl-4 align-top">
                    All current trading strategies<br />
                    <span className="text-neutral-400 text-xs">
                      Includes RSI Scalping, Grid Trading, Bollinger Bands, MA Crossover, Breakout Momentum Strategy, and any future strategies we add.
                    </span>
                  </td>
                </tr>
                <tr className="border-b border-neutral-900">
                  <td className="py-3 pr-4 align-top">Max allocation</td>
                  <td className="py-3 px-4 align-top">$ / € 100</td>
                  <td className="py-3 px-4 align-top">$ / € 1,000</td>
                  <td className="py-3 px-4 align-top">$ / € 10,000</td>
                  <td className="py-3 pl-4 align-top">$ / € 100,000</td>
                </tr>
                <tr>
                  <td className="py-3 pr-4 align-top">Support tier</td>
                  <td className="py-3 px-4 align-top">
                    Basic Support<br />
                    <span className="text-neutral-400 text-xs">
                      Support gateway with predefined questions and answers.
                    </span>
                  </td>
                  <td className="py-3 px-4 align-top">
                    Advanced Support<br />
                    <span className="text-neutral-400 text-xs">
                      Free plan support plus email support.
                    </span>
                  </td>
                  <td className="py-3 px-4 align-top">
                    Priority Support<br />
                    <span className="text-neutral-400 text-xs">
                      Standard plan support plus support chat with a bot.
                    </span>
                  </td>
                  <td className="py-3 pl-4 align-top">
                    Dedicated 24/7 priority support<br />
                    <span className="text-neutral-400 text-xs">
                      Pro plan support plus chat with human agents when available.
                    </span>
                  </td>
                </tr>
                {user && (
                  <tr className="border-t border-neutral-900">
                    <td className="py-4 pr-4 align-middle font-medium">Your plan</td>
                    <td className="py-4 px-4 align-middle">
                      {renderPlanButton('free')}
                    </td>
                    <td className="py-4 px-4 align-middle">
                      {renderPlanButton('standard')}
                    </td>
                    <td className="py-4 px-4 align-middle">
                      {renderPlanButton('pro')}
                    </td>
                    <td className="py-4 pl-4 align-middle">
                      {renderPlanButton('elite')}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </section>

          {!user && (
          <section className="flex items-center justify-between gap-4">
            <p className="text-neutral-400 text-sm max-w-xl">
              When you are ready, choose a plan, connect your exchange, and deploy bots in line with
              your risk tolerance and capital limits. You can upgrade or downgrade between plans as
              your needs change.
            </p>
            <div className="flex gap-3">
              <Link to="/register" className="btn-primary">
                Get Started
              </Link>
              <Link to="/learn-more" className="btn-secondary">
                Learn More
              </Link>
            </div>
          </section>
          )}
        </div>
      </main>
    </div>
  );
};

export default PlanComparisonPage;
