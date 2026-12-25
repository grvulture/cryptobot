import React from 'react';
import { useLocation, Link } from 'react-router-dom';
import Navbar from '@/components/Navbar';
import { useAuth } from '@/context/AuthContext';
import axios from 'axios';
import { CreditCard, ShieldCheck, CalendarClock } from 'lucide-react';
import { PLAN_DEFINITIONS, PLAN_KEYS, normalizePlanKey, formatMoney } from '@/lib/plans';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const TRIAL_ELIGIBLE_PLANS = [
  PLAN_KEYS.ENTRY,
  PLAN_KEYS.STANDARD,
  PLAN_KEYS.PROFESSIONAL,
  PLAN_KEYS.ELITE,
];

function useQuery() {
  return new URLSearchParams(useLocation().search);
}

export default function TrialUpgradePage() {
  const { user } = useAuth();
  const query = useQuery();

  const initialPlan = normalizePlanKey(query.get('plan') || PLAN_KEYS.STANDARD);
  const initialInterval = (query.get('interval') || 'monthly').toLowerCase();
  const initialCurrency = (query.get('currency') || 'usd').toLowerCase();

  const [planKey, setPlanKey] = React.useState(
    TRIAL_ELIGIBLE_PLANS.includes(initialPlan) ? initialPlan : PLAN_KEYS.STANDARD
  );
  const [interval, setInterval] = React.useState(initialInterval === 'yearly' ? 'yearly' : 'monthly');
  const [currency, setCurrency] = React.useState(initialCurrency === 'eur' ? 'eur' : 'usd');
  const [submitting, setSubmitting] = React.useState(false);

  const plan = PLAN_DEFINITIONS[planKey];
  // Trial checkout uses the flat subscription (optionA) for dual-pricing plans.
  const flat = plan?.pricing?.model === 'dual' ? plan.pricing.optionA : { monthly: 0, yearly: 0 };
  const price = interval === 'yearly' ? flat.yearly : flat.monthly;
  const suffix = interval === 'yearly' ? '/yr' : '/mo';

  const isFreeUser = normalizePlanKey(user?.subscription_plan || PLAN_KEYS.STARTER) === PLAN_KEYS.STARTER;
  const trialUsed = !!user?.trial_used;

  const handleStartTrial = async () => {
    setSubmitting(true);
    try {
      const res = await axios.post(
        `${API}/subscription/create-trial-checkout-session`,
        { plan: planKey, currency, interval, trial_days: 3 },
        { withCredentials: true }
      );

      if (res.data?.checkout_url) {
        window.location.href = res.data.checkout_url;
      } else {
        alert('Could not start checkout. Please try again.');
      }
    } catch (err) {
      const msg = err?.response?.data?.detail || 'Failed to start trial checkout.';
      alert(msg);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-background flex flex-col" data-testid="trial-upgrade-page">
      <Navbar />

      <div className="flex-1 w-full max-w-5xl mx-auto px-6 py-10">
        <div className="mb-8">
          <h1 className="text-3xl font-outfit font-bold">Start a 3‑day free trial</h1>
          <p className="text-neutral-400 mt-2">
            Choose a paid plan. We’ll collect a payment method now, but you won’t be charged until your trial ends.
          </p>
        </div>

        {!isFreeUser && (
          <div className="card mb-6">
            <p className="text-neutral-200">
              Your account is already on a paid plan. If you want to change plans, use the{' '}
              <Link to="/change-plan" className="text-primary underline">Change Plan</Link> page.
            </p>
          </div>
        )}

        {trialUsed && (
          <div className="card mb-6">
            <p className="text-neutral-200">
              A free trial has already been used on this account. You can still upgrade directly from the{' '}
              <Link to="/upgrade" className="text-primary underline">Upgrade</Link> page.
            </p>
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="card lg:col-span-1">
            <label className="block text-sm text-neutral-300 mb-2">Plan</label>
            <select
              className="w-full input"
              value={planKey}
              onChange={(e) => setPlanKey(e.target.value)}
              disabled={!isFreeUser || trialUsed || submitting}
            >
              <option value={PLAN_KEYS.ENTRY}>Entry</option>
              <option value={PLAN_KEYS.STANDARD}>Standard</option>
              <option value={PLAN_KEYS.PROFESSIONAL}>Professional</option>
              <option value={PLAN_KEYS.ELITE}>Elite</option>
            </select>

            <div className="mt-4 grid grid-cols-2 gap-3">
              <button
                type="button"
                className={interval === 'monthly' ? 'btn-primary' : 'btn-secondary'}
                onClick={() => setInterval('monthly')}
                disabled={!isFreeUser || trialUsed || submitting}
              >
                Monthly
              </button>
              <button
                type="button"
                className={interval === 'yearly' ? 'btn-primary' : 'btn-secondary'}
                onClick={() => setInterval('yearly')}
                disabled={!isFreeUser || trialUsed || submitting}
              >
                Yearly
              </button>
            </div>

            <div className="mt-3 grid grid-cols-2 gap-3">
              <button
                type="button"
                className={currency === 'usd' ? 'btn-primary' : 'btn-secondary'}
                onClick={() => setCurrency('usd')}
                disabled={!isFreeUser || trialUsed || submitting}
              >
                USD
              </button>
              <button
                type="button"
                className={currency === 'eur' ? 'btn-primary' : 'btn-secondary'}
                onClick={() => setCurrency('eur')}
                disabled={!isFreeUser || trialUsed || submitting}
              >
                EUR
              </button>
            </div>

            <div className="mt-6 space-y-3 text-sm text-neutral-300">
              <div className="flex items-start gap-2">
                <CalendarClock className="w-5 h-5 text-primary mt-0.5" />
                <p>3 days free. Cancel anytime before the trial ends to avoid being charged.</p>
              </div>
              <div className="flex items-start gap-2">
                <CreditCard className="w-5 h-5 text-primary mt-0.5" />
                <p>We use Stripe to securely store your payment method (we do not store card numbers in our database).</p>
              </div>
              <div className="flex items-start gap-2">
                <ShieldCheck className="w-5 h-5 text-primary mt-0.5" />
                <p>We email you before your trial ends as a reminder.</p>
              </div>
            </div>
          </div>

          <div className="card lg:col-span-2">
            <h2 className="text-xl font-outfit font-semibold mb-1">{plan.label}</h2>
            <p className="text-neutral-400 text-sm mb-4">{plan.description}</p>

            <div className="flex items-baseline gap-2 mb-3">
              <span className="text-4xl font-outfit font-bold">
                {formatMoney(price, currency === 'usd' ? 'USD' : 'EUR')}
                <span className="text-lg text-neutral-500">{suffix}</span>
              </span>
              <span className="text-sm text-neutral-500">after the trial ends</span>
            </div>

            <div className="border border-neutral-800 rounded-xl p-4 bg-neutral-950/40">
              <p className="text-sm text-neutral-200">
                By starting the trial, you authorize us to charge your payment method at the end of the 3‑day trial
                unless you cancel beforehand. You can cancel from your Stripe billing portal or by contacting support.
              </p>
            </div>

            <div className="mt-6 flex items-center gap-3">
              <button
                type="button"
                className="btn-primary"
                onClick={handleStartTrial}
                disabled={!isFreeUser || trialUsed || submitting}
              >
                {submitting ? 'Starting…' : 'Start free trial'}
              </button>
              <Link to="/change-plan" className="btn-secondary">Compare plans</Link>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
