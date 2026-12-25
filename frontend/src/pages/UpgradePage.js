import React from 'react';
import { Link, useLocation } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';
import { CreditCard, Lock, User, ArrowRight } from 'lucide-react';
import Navbar from '@/components/Navbar';
import axios from 'axios';
import { PLAN_DEFINITIONS, PLAN_KEYS, formatMoney, normalizePlanKey } from '@/lib/plans';

const UpgradePage = () => {
  const { user } = useAuth();
  const location = useLocation();
  const searchParams = new URLSearchParams(location.search);

  const planKeyRaw = searchParams.get('plan') || PLAN_KEYS.STANDARD;
  const planKey = normalizePlanKey(planKeyRaw);
  const currency = searchParams.get('currency') || 'usd';
  const intervalParam = searchParams.get('interval');
  const interval = intervalParam === 'yearly' ? 'yearly' : 'monthly';

  const plan = PLAN_DEFINITIONS[planKey] || PLAN_DEFINITIONS[PLAN_KEYS.STANDARD];
  const [pricingOption, setPricingOption] = React.useState('optionA');

  const pricingModel = plan.pricing.model;
  const selectedPricing = (() => {
    if (pricingModel === 'commission_only') return { monthly: 0, yearly: 0, commissionPct: plan.pricing.commissionPct };
    return pricingOption === 'optionB' ? plan.pricing.optionB : plan.pricing.optionA;
  })();

  const price = interval === 'yearly' ? selectedPricing.yearly : selectedPricing.monthly;
  const suffix = interval === 'yearly' ? '/yr' : '/mo';

  const handleCheckoutClick = async () => {
    if (!user) return;

    try {
      const response = await axios.post(
        `${process.env.REACT_APP_BACKEND_URL}/api/subscription/create-checkout-session`,
        {
          plan: planKey,
          currency,
          interval,
          pricing_model: pricingModel === 'commission_only'
            ? 'hybrid'
            : (pricingOption === 'optionB' ? 'hybrid' : 'flat'),
        },
        {
          withCredentials: true, // send auth cookies if you’re using them
        }
      );

      if (response.data && response.data.checkout_url) {
        window.location.href = response.data.checkout_url;
      } else {
        console.error('No checkout_url returned from backend:', response.data);
        alert('Could not start checkout. Please try again.');
      }
    } catch (error) {
      console.error('Error creating checkout session', error);
      alert('Something went wrong while starting the checkout. Please try again.');
    }
  };

  return (
    <div className="min-h-screen bg-background flex flex-col" data-testid="upgrade-page">
      <Navbar />

      {/* Main content */}
      <main className="flex-1 px-4 py-10">
        <div className="max-w-4xl mx-auto">
          <div className="text-center mb-10">
            <h1 className="text-3xl sm:text-4xl font-outfit font-bold mb-3">Upgrade to {plan.label}</h1>
            <p className="text-neutral-400">
              You&apos;re choosing the{' '}
              <span className="font-semibold">
                {interval === 'yearly' ? 'Yearly' : 'Monthly'} billing
              </span>{' '}
              option for {plan.label}.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-[1.1fr,1.4fr] gap-8">
            {/* Plan summary */}
            <div className="card">
              <h2 className="text-lg font-outfit font-semibold mb-1">{plan.label}</h2>
              <p className="text-neutral-400 text-sm mb-4">{plan.description}</p>

              {plan.pricing.model === 'dual' && (
                <div className="mb-4">
                  <div className="text-xs text-neutral-500 mb-2">Choose pricing model</div>
                  <div className="inline-flex items-center rounded-full bg-neutral-900/60 border border-neutral-800 p-1">
                    <button
                      type="button"
                      onClick={() => setPricingOption('optionA')}
                      className={`px-3 py-2 rounded-full text-xs sm:text-sm font-medium transition ${
                        pricingOption === 'optionA'
                          ? 'bg-primary text-background'
                          : 'text-neutral-400 hover:text-neutral-100'
                      }`}
                    >
                      Flat
                    </button>
                    <button
                      type="button"
                      onClick={() => setPricingOption('optionB')}
                      className={`px-3 py-2 rounded-full text-xs sm:text-sm font-medium transition ${
                        pricingOption === 'optionB'
                          ? 'bg-primary text-background'
                          : 'text-neutral-400 hover:text-neutral-100'
                      }`}
                    >
                      Hybrid
                    </button>
                  </div>
                  {pricingOption === 'optionB' && selectedPricing.commissionPct ? (
                    <p className="text-xs text-neutral-500 mt-2">
                      Hybrid pricing includes a lower subscription fee plus {selectedPricing.commissionPct}% commission on profits.
                    </p>
                  ) : null}
                </div>
              )}

              <div className="flex items-baseline gap-2 mb-2">
                {pricingModel === 'commission_only' ? (
                  <span className="text-4xl font-outfit font-bold">
                    Free
                    <span className="text-sm text-neutral-500 ml-2">
                      ({selectedPricing.commissionPct}% commission on profits)
                    </span>
                  </span>
                ) : (
                  <span className="text-4xl font-outfit font-bold">
                    {formatMoney(price, currency === 'usd' ? 'USD' : 'EUR')}
                    <span className="text-lg text-neutral-500">{suffix}</span>
                  </span>
                )}
              </div>
              {pricingModel !== 'commission_only' && (
                interval === 'yearly' ? (
                  <p className="text-xs text-primary mb-4">Billed yearly – 2 months free (Save 17% annually).</p>
                ) : (
                  <p className="text-xs text-neutral-500 mb-4">Switch to yearly to save 17% (2 months free).</p>
                )
              )}
              <p className="text-xs text-neutral-500 mb-6">
                You can change or cancel your subscription at any time.
              </p>

              <div className="space-y-3 text-sm text-neutral-300">
                <div className="flex items-center gap-3">
                  <User size={18} className="text-primary" />
                  <span>1 Crybo account with access to all bots in this plan.</span>
                </div>
                <div className="flex items-center gap-3">
                  <CreditCard size={18} className="text-primary" />
                  <span>
                    {pricingModel === 'commission_only'
                      ? 'No recurring fee. You only pay commission on profits.'
                      : 'Secure card payments handled by Stripe.'}
                  </span>
                </div>
                <div className="flex items-center gap-3">
                  <Lock size={18} className="text-primary" />
                  <span>We never get withdrawal access to your exchange funds.</span>
                </div>
              </div>

              {/* Plan-specific limits and capabilities */}
              <div className="mt-6 border-t border-neutral-800 pt-4 text-sm text-neutral-300 space-y-2">
                <p>• Up to {plan.limits.bots} active bots.</p>
                <p>• {plan.limits.scanners.length} scanner strategies: {plan.limits.scanners.join(', ')}.</p>
                <p>• {plan.limits.strategies.length} trading strategies: {plan.limits.strategies.join(', ')}.</p>
                <p>• Max allocation: {formatMoney(plan.limits.maxAllocation, currency === 'usd' ? 'USD' : 'EUR')}.</p>
                {planKey === PLAN_KEYS.PROFESSIONAL && (
                  <p>• Badge tiers (Bronze / Silver / Gold) unlock advanced scanners and event-driven strategies.</p>
                )}
              </div>
            </div>

            {/* Flow / next steps */}
            <div className="card">
              <h2 className="text-lg font-outfit font-semibold mb-4">Next Steps</h2>
              <ol className="space-y-4 text-sm text-neutral-300 mb-6 list-decimal list-inside">
                <li>
                  {user ? (
                    <>
                      You&apos;re already signed in as{' '}
                      <span className="font-semibold">{user.email}</span>.
                    </>
                  ) : (
                    <>
                      <span className="font-semibold">Create your Crybo account</span> or log in.
                    </>
                  )}
                </li>
                <li>
                  <span className="font-semibold">Review your plan &amp; billing period.</span> You
                  can change this later if needed.
                </li>
                <li>
                  {pricingModel === 'commission_only' ? (
                    <>
                      <span className="font-semibold">Confirm and activate</span> your plan. You will only pay a
                      commission on profitable performance.
                    </>
                  ) : (
                    <>
                      <span className="font-semibold">Complete secure payment</span> via Stripe to
                      activate your subscription.
                    </>
                  )}
                </li>
              </ol>

              {user ? (
                <button
                  type="button"
                  onClick={handleCheckoutClick}
                  className="btn-primary w-full inline-flex items-center justify-center gap-2"
                >
                  {pricingModel === 'commission_only' ? 'Activate Plan' : 'Continue to Checkout'}
                  <ArrowRight size={18} />
                </button>
              ) : (
                <div className="space-y-3">
                  <Link
                    to={`/register?plan=${planKey}&interval=${interval}`}
                    className="btn-primary w-full inline-flex items-center justify-center gap-2"
                  >
                    Create Account &amp; Continue
                    <ArrowRight size={18} />
                  </Link>
                  <p className="text-xs text-neutral-500 text-center">
                    Already have an account?{' '}
                    <Link
                      to={`/login?plan=${planKey}&interval=${interval}`}
                      className="text-primary hover:text-primary-hover"
                    >
                      Log in and upgrade
                    </Link>
                    .
                  </p>
                </div>
              )}
            </div>
          </div>
        </div>
      </main>
    </div>
  );
};

export default UpgradePage;