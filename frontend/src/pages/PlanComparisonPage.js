import React from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';
import Navbar from '@/components/Navbar';
import { PLAN_DEFINITIONS, PLAN_KEYS, formatMoney, normalizePlanKey } from '@/lib/plans';

const PlanComparisonPage = () => {
  const { user } = useAuth();
  const currentPlanKey = normalizePlanKey(user?.subscription_plan || 'starter');

  const columns = [
    PLAN_KEYS.STARTER,
    PLAN_KEYS.ENTRY,
    PLAN_KEYS.PERFORMANCE_ONLY,
    PLAN_KEYS.STANDARD,
    PLAN_KEYS.PROFESSIONAL,
    PLAN_KEYS.ELITE,
  ];

  const renderPlanButton = (planKey) => {
    if (!user) return null;

    const isCurrent = currentPlanKey === planKey;

    if (isCurrent) {
      return (
        <button
          className="btn-secondary text-xs sm:text-sm cursor-default opacity-70 padding-10-20"
          disabled
        >
          Current
        </button>
      );
    }

    // Route paid plan changes through the upgrade flow.

    return (
      <Link
        to={`/upgrade?plan=${planKey}&interval=monthly`}
        className="btn-primary text-xs sm:text-sm padding-10-20"
      >
        Choose
      </Link>
    );
  };

  const renderPricingCell = (plan) => {
    const p = plan.pricing;
    if (p.model === 'commission_only') {
      return (
        <>
          Free<br />
          <span className="text-neutral-400 text-xs">{p.commissionPct}% on profits</span>
        </>
      );
    }
    return (
      <>
        <span className="text-neutral-200">{formatMoney(p.optionA.monthly, 'USD')}/mo</span>
        <br />
        <span className="text-neutral-400 text-xs">or {formatMoney(p.optionB.monthly, 'USD')}/mo + {p.optionB.commissionPct}%</span>
      </>
    );
  };

  return (
    <div className="min-h-screen bg-background flex flex-col" data-testid="plan-comparison-page">
      <Navbar />

      {/* Main content */}
      <main className="flex-1 px-4 py-10">
        <div className="max-w-5xl mx-auto space-y-8">
          <section>
            <h1 className="text-3xl sm:text-4xl font-outfit font-bold mb-3">Plan Comparison</h1>
            <p className="text-neutral-400 max-w-3xl">
              Compare plan limits and unlocked capabilities at a glance. Crybo Trader enforces guardrails
              by design: capital limits, bot limits, and strategy/scanner availability are clear and predictable.
            </p>
          </section>

          <section className="card overflow-x-hidden">
            <table className="w-full text-sm text-left border-collapse">
              <thead>
                <tr className="border-b border-neutral-800 text-neutral-400">
                  <th className="py-3 pr-4 font-normal">Feature</th>
                  {columns.map((key) => {
                    const plan = PLAN_DEFINITIONS[key];
                    const isHighlighted = key === PLAN_KEYS.PERFORMANCE_ONLY;
                    return (
                      <th
                        key={key}
                        className={`py-3 px-4 font-normal font-26 ${isHighlighted ? 'text-primary' : 'color-green'}`}
                      >
                        {plan.shortLabel}
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody className="text-neutral-200">
                <tr className="border-b border-neutral-900">
                  <td className="py-3 pr-4 align-top">Active bots</td>
                  {columns.map((key) => (
                    <td key={key} className="py-3 px-4 align-top">{PLAN_DEFINITIONS[key].limits.bots}</td>
                  ))}
                </tr>
                <tr className="border-b border-neutral-900">
                  <td className="py-3 pr-4 align-top">Scanner strategies</td>
                  {columns.map((key) => {
                    const scanners = PLAN_DEFINITIONS[key].limits.scanners;
                    return (
                      <td key={key} className="py-3 px-4 align-top">
                        {scanners.length}
                        <br />
                        <span className="text-neutral-400 text-xs">{scanners.join(', ')}</span>
                      </td>
                    );
                  })}
                </tr>
                <tr className="border-b border-neutral-900">
                  <td className="py-3 pr-4 align-top">Trading strategies</td>
                  {columns.map((key) => {
                    const strategies = PLAN_DEFINITIONS[key].limits.strategies;
                    return (
                      <td key={key} className="py-3 px-4 align-top">
                        {strategies.length}
                        <br />
                        <span className="text-neutral-400 text-xs">{strategies.join(', ')}</span>
                      </td>
                    );
                  })}
                </tr>
                <tr className="border-b border-neutral-900">
                  <td className="py-3 pr-4 align-top">Max allocation</td>
                  {columns.map((key) => (
                    <td key={key} className="py-3 px-4 align-top">
                      $ / € {PLAN_DEFINITIONS[key].limits.maxAllocation.toLocaleString()}
                    </td>
                  ))}
                </tr>
                <tr className="border-b border-neutral-900">
                  <td className="py-3 pr-4 align-top">Pricing model</td>
                  {columns.map((key) => (
                    <td key={key} className="py-3 px-4 align-top">{renderPricingCell(PLAN_DEFINITIONS[key])}</td>
                  ))}
                </tr>
                {user && (
                  <tr className="border-t border-neutral-900">
                    <td className="py-4 pr-4 align-middle font-medium">Your plan</td>
                    {columns.map((key) => (
                      <td key={key} className="py-4 px-4 align-middle">
                        {renderPlanButton(key)}
                      </td>
                    ))}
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
