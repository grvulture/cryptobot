import React from 'react';
import { Link, useLocation } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';
import { CreditCard, Lock, User, ArrowRight } from 'lucide-react';
import Navbar from '@/components/Navbar';
import axios from 'axios';

const PLAN_CONFIG = {
  standard: {
    label: 'Standard',
    description: 'Run up to 3 bots with core scanners and strategies for growing accounts.',
    prices: {
      monthly: 49,
      yearly: 490,
    },
  },
  pro: {
    label: 'Pro',
    description: 'For active traders running up to 10 bots across multiple markets and pairs.',
    prices: {
      monthly: 149,
      yearly: 1490,
    },
  },
  elite: {
    label: 'Elite Trader',
    description: 'Serious capital, up to 50 bots, and all Crybo scanner and trading strategies unlocked.',
    prices: {
      monthly: 499,
      yearly: 4990,
    },
  },
};

const UpgradePage = () => {
  const { user } = useAuth();
  const location = useLocation();
  const searchParams = new URLSearchParams(location.search);

  const planKey = searchParams.get('plan') || 'standard';
  const currency = searchParams.get('currency') || 'usd';
  const intervalParam = searchParams.get('interval');
  const interval = intervalParam === 'yearly' ? 'yearly' : 'monthly';

  const plan = PLAN_CONFIG[planKey] || PLAN_CONFIG.standard;
  const price = plan.prices[interval];
  const suffix = interval === 'yearly' ? '/yr' : '/mo';

  const handleCheckoutClick = async () => {
    if (!user) return;

    try {
      const response = await axios.post(
        `${process.env.REACT_APP_BACKEND_URL}/api/subscription/create-checkout-session`,
        {
          plan: planKey,      // "standard" | "pro" | "elite"
          currency,           // USD | EUR
          interval,           // "monthly" | "yearly"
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
            <h1 className="text-3xl sm:text-4xl font-outfit font-bold mb-3">
              Upgrade to {plan.label}
            </h1>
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
              <div className="flex items-baseline gap-2 mb-2">
                <span className="text-4xl font-outfit font-bold">
                  {currency=='usd' ? '$' : '€'}{price}
                  <span className="text-lg text-neutral-500">{suffix}</span>
                </span>
              </div>
              {interval === 'yearly' && (
                <p className="text-xs text-primary mb-4">
                  Billed yearly – 2 months free compared to paying monthly.
                </p>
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
                  <span>Secure card payments handled by Stripe.</span>
                </div>
                <div className="flex items-center gap-3">
                  <Lock size={18} className="text-primary" />
                  <span>We never get withdrawal access to your exchange funds.</span>
                </div>
              </div>

              {/* Plan-specific limits and capabilities */}
              <div className="mt-6 border-t border-neutral-800 pt-4 text-sm text-neutral-300 space-y-2">
                {planKey === 'standard' && (
                  <>
                    <p>• Up to 3 active bots.</p>
                    <p>• 2 scanner strategies: Top-10 Volume, Top-10 Movers.</p>
                    <p>• 2 trading strategies: RSI Scalping, Grid Trading.</p>
                    <p>• Max allocation: $/€ 1,000.</p>
                    <p>• Advanced support: basic support gateway plus email support.</p>
                  </>
                )}
                {planKey === 'pro' && (
                  <>
                    <p>• Up to 10 active bots.</p>
                    <p>• 3 scanner strategies: Top-10 Volume, Top-10 Movers, New Listings.</p>
                    <p>• 3 trading strategies: RSI Scalping, Grid Trading, Bollinger Bands.</p>
                    <p>• Max allocation: $/€ 10,000.</p>
                    <p>• Priority support: Standard plan support plus chat with a support bot.</p>
                  </>
                )}
                {planKey === 'elite' && (
                  <>
                    <p>• Up to 50 active bots.</p>
                    <p>• All current scanner strategies included.</p>
                    <p>• All current trading strategies included.</p>
                    <p>• Max allocation: $/€ 100,000.</p>
                    <p>• Dedicated 24/7 priority support with human agents when available.</p>
                  </>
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
                  <span className="font-semibold">Complete secure payment</span> via Stripe to
                  activate your subscription.
                </li>
              </ol>

              {user ? (
                <button
                  type="button"
                  onClick={handleCheckoutClick}
                  className="btn-primary w-full inline-flex items-center justify-center gap-2"
                >
                  Continue to Checkout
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