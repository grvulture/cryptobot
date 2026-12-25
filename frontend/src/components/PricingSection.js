import React from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';
import {
  PLAN_DEFINITIONS,
  PLAN_KEYS,
  formatMoney,
  normalizePlanKey,
} from '@/lib/plans';

const PlanPrice = ({ plan, currency, billingPeriod }) => {
  const isAnnual = billingPeriod === 'yearly';

  const renderDualOption = (label, opt, emphasize) => {
    const primary = isAnnual ? opt.yearly : opt.monthly;
    const secondary = isAnnual ? opt.monthly : opt.yearly;
    const primarySuffix = isAnnual ? '/yr' : '/mo';
    const secondarySuffix = isAnnual ? '/mo' : '/yr';

    return (
      <div className={emphasize ? 'mb-3' : 'mb-2'}>
        <div className="flex items-baseline gap-2">
          <span className={`font-outfit font-bold ${emphasize ? 'text-4xl' : 'text-3xl'}`}>
            {formatMoney(primary, currency)}
            <span className="text-base text-neutral-500">{primarySuffix}</span>
          </span>
        </div>
        <div className="text-xs text-neutral-500">
          {label}{' '}
          <span className="text-neutral-400">
            ({formatMoney(secondary, currency)}{secondarySuffix})
          </span>
          {isAnnual && (
            <span className="ml-2 text-primary font-medium">Save 17% annually</span>
          )}
        </div>
        {opt.commissionPct ? (
          <div className="text-xs text-neutral-400 mt-1">
            + {opt.commissionPct}% commission on profits
          </div>
        ) : null}
      </div>
    );
  };

  if (plan.pricing.model === 'commission_only') {
    return (
      <div className="mb-4">
        <div className="flex items-baseline gap-2">
          <span className="text-4xl font-outfit font-bold">Free</span>
        </div>
        <div className="text-xs text-neutral-400 mt-1">
          {plan.pricing.commissionPct}% commission on profits
        </div>
      </div>
    );
  }

  // Dual pricing: a flat subscription OR a lower subscription + commission.
  return (
    <div className="mb-4">
      {renderDualOption('Flat', plan.pricing.optionA, true)}
      <div className="h-px bg-neutral-800/70 my-3" />
      {renderDualOption('Hybrid', plan.pricing.optionB, false)}
    </div>
  );
};

const PlanCard = ({ planKey, billingPeriod, currency, variant = 'default', showChoose = true }) => {
  const { user } = useAuth();
  const plan = PLAN_DEFINITIONS[planKey];
  const currentPlanKey = normalizePlanKey(user?.subscription_plan || 'starter');

  const isCurrent = user && currentPlanKey === planKey;

  const button = (() => {
    if (!showChoose) {
      // Landing page CTA behavior.
      if (planKey === PLAN_KEYS.STARTER || planKey === PLAN_KEYS.PERFORMANCE_ONLY) {
        return (
          <Link to="/register" className="btn-secondary w-full">
            {plan.ctaLabel}
          </Link>
        );
      }
      return (
        <Link to={`/register?plan=${plan.key}&interval=${billingPeriod}`} className="btn-primary w-full">
          {plan.ctaLabel}
        </Link>
      );
    }

    if (!user) {
      return (
        <Link
          to={`/register?plan=${plan.key}&interval=${billingPeriod}`}
          className={variant === 'subtle' ? 'btn-secondary w-full' : 'btn-primary w-full'}
        >
          {plan.ctaLabel}
        </Link>
      );
    }

    if (isCurrent) {
      return (
        <button className="btn-secondary w-full cursor-default opacity-70" disabled>
          Current Plan
        </button>
      );
    }

    // Route paid plan changes through the upgrade flow.
    // Starter + Performance-Only are still selectable through the upgrade flow to keep the UX consistent.
    const route = (currentPlanKey === PLAN_KEYS.STARTER && !user?.trial_used) ? '/trial-upgrade' : '/upgrade';
    return (
      <Link
        to={`${route}?plan=${plan.key}&interval=${billingPeriod}&currency=${currency.toLowerCase()}`}
        className="btn-primary w-full"
      >
        Choose Plan
      </Link>
    );
  })();

  const cardClass = (() => {
    if (plan.isMostPopular) return 'card relative border-primary/60 shadow-lg shadow-primary/10';
    if (plan.highlight) return 'card relative border-neutral-700/80 bg-neutral-950/40';
    return 'card';
  })();

  return (
    <div className={cardClass} data-testid={`pricing-card-${plan.key}`}>
      {plan.isMostPopular && (
        <div className="absolute -top-3 right-4 text-xs font-semibold px-3 py-1 rounded-full bg-primary text-background uppercase tracking-wide">
          Most Popular
        </div>
      )}

      {plan.highlight && !plan.isMostPopular && (
        <div className="absolute -top-3 right-4 text-xs font-semibold px-3 py-1 rounded-full bg-neutral-100 text-neutral-950 uppercase tracking-wide">
          Performance-Only
        </div>
      )}

      <div className={`text-sm font-semibold uppercase mb-2 ${plan.isMostPopular ? 'text-primary' : 'text-neutral-400'}`}>
        {plan.label}
        {plan.badge ? <span className="ml-2 text-xs text-neutral-500 normal-case">{plan.badge}</span> : null}
      </div>

      <PlanPrice plan={plan} currency={currency} billingPeriod={billingPeriod} />

      <p className="text-sm text-neutral-400 mb-5">
        {plan.description}
      </p>

      <ul className="space-y-2 mb-6 text-sm text-neutral-300">
        <li>✓ Active bots: {plan.limits.bots}</li>
        <li>✓ Max allocation: {formatMoney(plan.limits.maxAllocation, currency)}</li>
        <li>
          ✓ Scanners: {plan.limits.scanners.length}
          <div className="text-xs text-neutral-500 mt-1">
            {plan.limits.scanners.join(', ')}
          </div>
        </li>
        <li>
          ✓ Strategies: {plan.limits.strategies.length}
          <div className="text-xs text-neutral-500 mt-1">
            {plan.limits.strategies.join(', ')}
          </div>
        </li>
      </ul>

      {button}
    </div>
  );
};

const PlanCTAButton = ({ planKey, billingPeriod, currency, showChooseButtons, variant = 'default' }) => {
  const { user } = useAuth();
  const plan = PLAN_DEFINITIONS[planKey];
  const currentPlanKey = normalizePlanKey(user?.subscription_plan || 'starter');
  const isCurrent = user && currentPlanKey === planKey;

  if (!showChooseButtons) {
    if (planKey === PLAN_KEYS.STARTER || planKey === PLAN_KEYS.PERFORMANCE_ONLY) {
      return (
        <Link to="/register" className="btn-secondary w-full">
          {plan.ctaLabel}
        </Link>
      );
    }
    return (
      <Link to={`/register?plan=${plan.key}&interval=${billingPeriod}`} className="btn-primary w-full">
        {plan.ctaLabel}
      </Link>
    );
  }

  if (!user) {
    return (
      <Link
        to={`/register?plan=${plan.key}&interval=${billingPeriod}`}
        className={variant === 'subtle' ? 'btn-secondary w-full' : 'btn-primary w-full'}
      >
        {plan.ctaLabel}
      </Link>
    );
  }

  if (isCurrent) {
    return (
      <button className="btn-secondary w-full cursor-default opacity-70" disabled>
        Current Plan
      </button>
    );
  }

  const route = (currentPlanKey === PLAN_KEYS.STARTER && !user?.trial_used) ? '/trial-upgrade' : '/upgrade';
  return (
    <Link
      to={`${route}?plan=${plan.key}&interval=${billingPeriod}&currency=${currency.toLowerCase()}`}
      className="btn-primary w-full"
    >
      Choose Plan
    </Link>
  );
};

const PricingSection = ({ showChooseButtons = false }) => {
  const [billingPeriod, setBillingPeriod] = React.useState('yearly');
  const isYearly = billingPeriod === 'yearly';
  const [currency, setCurrency] = React.useState('EUR');

  return (
    <section className="py-20 px-4 sm:px-6 lg:px-8 bg-background-subtle" data-testid="pricing-section">
      <div className="max-w-7xl mx-auto">
        <div className="text-center mb-10">
          <h2 className="text-3xl sm:text-4xl font-outfit font-bold mb-4" data-testid="pricing-heading">
            Pricing that grows with you
          </h2>
          <p className="text-neutral-400 max-w-3xl mx-auto">
            Start free, scale responsibly, and choose whether you prefer a flat subscription or a hybrid plan with a lower fee plus commission.
          </p>
        </div>

        {/* Billing + currency controls */}
        <div className="flex flex-col sm:flex-row items-center justify-center mb-12 gap-4">
          <div className="inline-flex items-center rounded-full bg-neutral-900/60 border border-neutral-800 p-1">
            <button
              type="button"
              onClick={() => setBillingPeriod('yearly')}
              className={`px-4 py-2 rounded-full text-sm font-medium transition ${
                billingPeriod === 'yearly'
                  ? 'bg-primary text-background'
                  : 'text-neutral-400 hover:text-neutral-100'
              }`}
            >
              Annual
              <span className="ml-2 text-xs font-semibold">Save 17%</span>
            </button>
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
          </div>

          <p className="text-xs sm:text-sm text-primary font-medium">
            {isYearly ? 'Annual selected – 2 months free (pay for 10).' : 'Switch to annual and save 17%.'}
          </p>

          <div className="inline-flex items-center rounded-full bg-neutral-900/60 border border-neutral-800 p-1">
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
          </div>
        </div>

        {/* Starter + Performance-Only */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-8 mb-10">
          <PlanCard
            planKey={PLAN_KEYS.STARTER}
            billingPeriod={billingPeriod}
            currency={currency}
            showChoose={showChooseButtons}
            variant="subtle"
          />
          <PlanCard
            planKey={PLAN_KEYS.PERFORMANCE_ONLY}
            billingPeriod={billingPeriod}
            currency={currency}
            showChoose={showChooseButtons}
          />
        </div>

        {/* Guidance */}
        <div className="card border-neutral-800/80 bg-neutral-950/30 mb-10">
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
            <div>
              <h3 className="text-lg font-outfit font-semibold mb-1">Meaningful trading typically starts from Standard</h3>
              <p className="text-sm text-neutral-400">
                Lower tiers are intentionally conservative and capital-limited to protect users. Standard+ unlocks broader scanners, more bots, and diversified logic.
              </p>
            </div>
            <div className="text-sm text-neutral-400">
              No overpromises. Clear limits. Built-in guardrails.
            </div>
          </div>
        </div>

        {/* Main paid plans */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
          <PlanCard
            planKey={PLAN_KEYS.ENTRY}
            billingPeriod={billingPeriod}
            currency={currency}
            showChoose={showChooseButtons}
            variant="subtle"
          />
          <PlanCard
            planKey={PLAN_KEYS.STANDARD}
            billingPeriod={billingPeriod}
            currency={currency}
            showChoose={showChooseButtons}
          />
          <PlanCard
            planKey={PLAN_KEYS.PROFESSIONAL}
            billingPeriod={billingPeriod}
            currency={currency}
            showChoose={showChooseButtons}
            variant="subtle"
          />
        </div>

        {/* Elite */}
        <div className="mt-10">
          <div className="card glow-green relative border-primary/40">
            <div className="grid grid-cols-1 md:grid-cols-[1.4fr,0.9fr] gap-8">
              <div>
                <div className="text-sm text-neutral-400 font-semibold uppercase mb-2">
                  {PLAN_DEFINITIONS[PLAN_KEYS.ELITE].label}
                  <span className="ml-2 text-xs text-neutral-500 normal-case">
                    {PLAN_DEFINITIONS[PLAN_KEYS.ELITE].badge}
                  </span>
                </div>
                <PlanPrice
                  plan={PLAN_DEFINITIONS[PLAN_KEYS.ELITE]}
                  currency={currency}
                  billingPeriod={billingPeriod}
                />
                <p className="text-sm text-neutral-400 mb-5">
                  {PLAN_DEFINITIONS[PLAN_KEYS.ELITE].description}
                </p>
                <ul className="space-y-2 text-sm text-neutral-300">
                  <li>✓ Active bots: {PLAN_DEFINITIONS[PLAN_KEYS.ELITE].limits.bots}</li>
                  <li>✓ Max allocation: {formatMoney(PLAN_DEFINITIONS[PLAN_KEYS.ELITE].limits.maxAllocation, currency)}</li>
                  <li>✓ Scanners: {PLAN_DEFINITIONS[PLAN_KEYS.ELITE].limits.scanners.length}</li>
                  <li>✓ Strategies: {PLAN_DEFINITIONS[PLAN_KEYS.ELITE].limits.strategies.length}</li>
                </ul>
              </div>

              <div className="flex flex-col justify-between gap-4 md:text-right">
                <p className="text-sm text-neutral-400">
                  Built for power users and funds that need scale, event-driven strategies, and high allocation headroom.
                </p>

                <div>
                  <PlanCTAButton
                    planKey={PLAN_KEYS.ELITE}
                    billingPeriod={billingPeriod}
                    currency={currency}
                    showChooseButtons={showChooseButtons}
                    variant="subtle"
                  />
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Comparison link */}
        <div className="mt-10 text-center">
          <Link to="/plan-comparison" className="text-primary hover:text-primary-hover text-sm">
            View full plan comparison
          </Link>
        </div>
      </div>
    </section>
  );
};

export default PricingSection;
