import React from 'react';
import { Link } from 'react-router-dom';
import Navbar from '@/components/Navbar';
import { useAuth } from '@/context/AuthContext';

const ChangePlan = () => {
  const { user } = useAuth();
  const [billingPeriod, setBillingPeriod] = React.useState('monthly');
  const isYearly = billingPeriod === 'yearly';
  const [currency, setCurrency] = React.useState('USD');
  const currencySymbol = currency === 'EUR' ? '€' : '$';

  const currentPlanKey = (user?.subscription_plan || 'free').toLowerCase();

  const renderPlanButton = (planKey) => {
    if (!user) return null;

    const isCurrent = currentPlanKey === planKey;

    if (isCurrent) {
      return (
        <p className="text-align-right">
          <button
            className="btn-secondary text-xs sm:text-sm cursor-default opacity-70"
            disabled
          >
            Current Plan
          </button>
        </p>
      );
    }

    // For now, we only route paid plan changes through the upgrade flow.
    if (planKey === 'free') {
      return null;
    }

    return (
      <p className="text-align-right">
        <Link
          to={`/upgrade?plan=${planKey}&interval=${isYearly ? 'yearly' : 'monthly'}&currency=${currency.toLowerCase()}`}
          className="btn-primary w-full"
          data-testid="pricing-${planKey}-cta"
        >
          Choose Plan
        </Link>
      </p>
    );
  };

  return (
    <div className="min-h-screen bg-background" data-testid="plan-comparison-page">
      <Navbar />

      <div className="py-20 px-4 sm:px-6 lg:px-8 bg-background-subtle">
        <div className="max-w-7xl mx-auto">
          <h2
            className="text-3xl sm:text-4xl font-outfit font-bold text-center mb-6"
            data-testid="pricing-heading"
          >
            Simple Pricing
          </h2>

          {/* Billing period toggle */}
          <div className="flex items-center justify-center mb-12 gap-4">
            <div className="inline-flex items-center rounded-full bg-neutral-900/60 border border-neutral-800 p-1">
              <button
                type="button"
                onClick={() => setBillingPeriod('monthly')}
                className={`px-4 py-2 rounded-full text-sm font-medium transition ${
                  billingPeriod === 'monthly'
                    ? 'bg-primary text-background'
                    : 'text-neutral-400 hover:text-neutral-100'
                }`}
              >
                Monthly
              </button>
              <button
                type="button"
                onClick={() => setBillingPeriod('yearly')}
                className={`px-4 py-2 rounded-full text-sm font-medium transition ${
                  billingPeriod === 'yearly'
                    ? 'bg-primary text-background'
                    : 'text-neutral-400 hover:text-neutral-100'
                }`}
              >
                Yearly
              </button>
            </div>
            <p className="text-xs sm:text-sm text-primary font-medium">
              {isYearly ? 'Yearly selected – 2 months free!' : 'Switch to yearly and get 2 months free'}
            </p>
            <div className="inline-flex items-center rounded-full bg-neutral-900/60 border border-neutral-800 p-1">
              <button
                type="button"
                onClick={() => setCurrency('USD')}
                className={`px-3 py-1 rounded-full text-xs sm:text-sm font-medium transition ${
                  currency === 'USD'
                    ? 'bg-primary text-background'
                    : 'text-neutral-400 hover:text-neutral-100'
                }`}
              >
                USD
              </button>
              <button
                type="button"
                onClick={() => setCurrency('EUR')}
                className={`px-3 py-1 rounded-full text-xs sm:text-sm font-medium transition ${
                  currency === 'EUR'
                    ? 'bg-primary text-background'
                    : 'text-neutral-400 hover:text-neutral-100'
                }`}
              >
                EUR
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
            {/* Free plan */}
            <div className="card" data-testid="pricing-card-free">
              <div className="text-sm text-neutral-500 font-semibold uppercase mb-2">Free</div>
              <div className="text-4xl font-outfit font-bold mb-1">
                {currencySymbol}0<span className="text-lg text-neutral-500">/mo</span>
              </div>
              <p className="text-xs text-neutral-500 mb-4">Billed monthly. No credit card required.</p>
              <ul className="space-y-3 mb-8 text-neutral-300">
                <li>✓ 1 Active Bot</li>
                <li>✓ 1 Auto-rotated Scanner Strategy</li>
                <li>✓ RSI Scalping Strategy</li>
                <li>✓ {currencySymbol}100 Max Allocation</li>
                <li>✓ Basic Support</li>
              </ul>
              {renderPlanButton('free')}
            </div>

            {/* Standard plan */}
            <div className="card relative border-primary/60 shadow-lg shadow-primary/10" data-testid="pricing-card-standard">
              <div className="absolute -top-3 right-4 text-xs font-semibold px-3 py-1 rounded-full bg-primary text-background uppercase tracking-wide">
                Popular
              </div>
              <div className="text-sm text-primary font-semibold uppercase mb-2">Standard</div>
              <div className="text-4xl font-outfit font-bold mb-1">
                {`${currencySymbol}${isYearly ? '490' : '49'}`}
                <span className="text-lg text-neutral-500">
                  {isYearly ? '/yr' : '/mo'}
                </span>
              </div>
              <p className="text-xs text-neutral-500 mb-4">
                {isYearly ? 'Billed yearly – equivalent to $49/mo with 2 months free.' : 'Billed monthly.'}
              </p>
              <ul className="space-y-3 mb-8 text-neutral-300 margin-bottom-45">
                <li>✓ 3 Active Bots</li>
                <li>✓ 2 Auto-rotated Scanner Strategies</li>
                <li>✓ 2 Trading Strategies</li>
                <li>✓ {currencySymbol}1,000 Max Allocation</li>
                <li>✓ Advanced Support</li>
              </ul>
              {/* Standard plan */}
              {renderPlanButton('standard')}
            </div>

            {/* Pro plan */}
            <div className="card" data-testid="pricing-card-pro">
              <div className="text-sm text-neutral-500 font-semibold uppercase mb-2">Pro</div>
              <div className="text-4xl font-outfit font-bold mb-1">
                {`${currencySymbol}${isYearly ? '1490' : '149'}`}
                <span className="text-lg text-neutral-500">
                  {isYearly ? '/yr' : '/mo'}
                </span>
              </div>
              <p className="text-xs text-neutral-500 mb-4">
                {isYearly ? 'Billed yearly – equivalent to $149/mo with 2 months free.' : 'Billed monthly.'}
              </p>
              <ul className="space-y-3 mb-8 text-neutral-300 margin-bottom-45">
                <li>✓ 10 Active Bots</li>
                <li>✓ 3 Auto-rotated Scanner Strategies</li>
                <li>✓ 3 Trading Strategies</li>
                <li>✓ {currencySymbol}10,000 Max Allocation</li>
                <li>✓ Priority Support</li>
              </ul>
              {/* Pro plan */}
              {renderPlanButton('pro')}
            </div>
          </div>

          {/* Elite Trader full-width section */}
          <div className="mt-12 card glow-green relative border-primary/60">
            <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-6">
              <div>
                <div className="text-sm text-neutral-500 font-semibold uppercase mb-2">
                  Elite Trader
                </div>
                <div className="text-4xl font-outfit font-bold mb-1">
                  {`${currencySymbol}${isYearly ? '4990' : '499'}`}
                  <span className="text-lg text-neutral-500">
                    {isYearly ? '/yr' : '/mo'}
                  </span>
                </div>
                <p className="text-xs text-neutral-500 mb-4">
                  {isYearly ? 'Billed yearly – equivalent to $499/mo with 2 months free.' : 'Billed monthly.'}
                </p>
                <ul className="space-y-3 text-neutral-300">
                  <li>✓ 50 Active Bots</li>
                  <li>✓ Unlimited Auto-rotated Scanner Strategies</li>
                  <li>✓ Full Strategy Library Access</li>
                  <li>✓ {currencySymbol}100,000 Max Allocation</li>
                  <li>✓ Dedicated 24/7 priority support</li>
                </ul>
              </div>
              <div className="md:text-right">
                <p className="text-green-18px mb-4 max-w-sm">
                  Perfect for high-volume, short-term traders who want their bots to hunt for the
                  best trades all day, without being locked to a single pair.
                </p>
                {/* Elite plan */}
                {renderPlanButton('elite')}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default ChangePlan;
