import React from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';
import { TrendingUp, Shield, Zap, BarChart3, Lock } from 'lucide-react';
import Navbar from '@/components/Navbar';

const login_links = () => (
  <>
    <Link
      to="/register"
      className="btn-primary text-lg px-8 py-4"
      data-testid="hero-cta-primary"
    >
      Start for Free
    </Link>

    <Link
      to="/login"
      className="btn-secondary text-lg px-8 py-4"
      data-testid="hero-cta-secondary"
    >
      Log In
    </Link>
  </>
);

const login_links2 = () => (
  <>
      {/* Call to Action */}
      <div className="py-16 px-4 sm:px-6 lg:px-8">
        <div className="max-w-3xl mx-auto text-center">
          <h2 className="text-3xl sm:text-4xl font-outfit font-bold mb-4">
            Start Trading Smarter Today
          </h2>
          <p className="text-neutral-400 mb-8">
            Join other traders who automate their edge with CRYBO Trader.<br/>
            Let bots handle the grind while you focus on high-level decisions.
          </p>
          <div className="flex flex-col sm:flex-row gap-4 justify-center">
            <Link to="/register" className="btn-primary text-lg px-8 py-3">
              Get Started with CRYBO
            </Link>
            <Link to="/login" className="btn-secondary text-lg px-8 py-3">
              Log In to Your Account
            </Link>
          </div>
        </div>
      </div>
  </>
);

const LandingPage = () => {
  const { user, logout } = useAuth();
  const [billingPeriod, setBillingPeriod] = React.useState('monthly');
  const isYearly = billingPeriod === 'yearly';
  const [currency, setCurrency] = React.useState('USD');
  const currencySymbol = currency === 'EUR' ? '€' : '$';

  const currentPlanKey = (user?.subscription_plan || 'free').toLowerCase();

  const renderPlanButton = (planKey) => {
    if (!user) return 'Get Started';

    const isCurrent = currentPlanKey === planKey;

    if (isCurrent) return 'Current Plan';

    if (planKey === 'free') return null;

    return 'Choose Plan';
  };

  return (
    <div className="min-h-screen bg-background" data-testid="landing-page">
      <Navbar />

      <div className="hero-glow py-20">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 text-center">
          <h1
            className="text-5xl sm:text-6xl lg:text-7xl font-outfit font-bold mb-6"
            data-testid="hero-heading"
          >
            Automated Crypto Trading,
            <br />
            <span className="text-primary">Simplified</span>
          </h1>
          <p
            className="text-lg sm:text-xl text-neutral-400 mb-12 max-w-3xl mx-auto"
            data-testid="hero-subheading"
          >
            Deploy professional trading bots on KuCoin with the power of AI. Your bots scan the
            market 24/7 and rotate between pairs automatically, so you don&apos;t have to.<br />
            Without hesitation, emotion, or delay.
          </p>
          <div className="flex gap-4 justify-center">
            {!user ? login_links() : null}
          </div>
        </div>
      </div>

      <div id="features" className="py-20 px-4 sm:px-6 lg:px-8">
        <div className="max-w-7xl mx-auto">
          <h2
            className="text-3xl sm:text-4xl font-outfit font-bold text-center mb-16"
            data-testid="features-heading"
          >
            Powerful Features
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
            <div className="card glow-green" data-testid="feature-card-1">
              <Zap className="text-primary mb-4" size={40} />
              <h3 className="text-xl font-outfit font-semibold mb-3">Pro Trading &amp; Scanner Strategies</h3>
              <p className="text-neutral-400">
                RSI Scalping, Grid Trading, Top-10s, New listings, and other strategies ready to
                deploy.
              </p>
              <p class="text-neutral-400"><br />
              <Link to="/learn-more" className="btn-secondary btn-third w-full">
                Learn more
              </Link>
              </p>
            </div>
            <div className="card glow-green" data-testid="feature-card-2">
              <BarChart3 className="text-primary mb-4" size={40} />
              <h3 className="text-xl font-outfit font-semibold mb-3">Real-Time Analytics</h3>
              <p className="text-neutral-400">
                Track your bots&apos; performance, PnL, and trades in real-time from a professional
                dashboard.
              </p>
              <p class="text-neutral-400"><br />
              <Link to="/learn-more" className="btn-secondary btn-third w-full">
                Learn more
              </Link>
              </p>
            </div>
            <div className="card glow-green" data-testid="feature-card-3">
              <Shield className="text-primary mb-4" size={40} />
              <h3 className="text-xl font-outfit font-semibold mb-3">Secure &amp; Private</h3>
              <p className="text-neutral-400">
                Your API keys are encrypted at rest. We never have withdrawal permissions on your
                account.
              </p>
              <p class="text-neutral-400"><br />
              <Link to="/learn-more" className="btn-secondary btn-third w-full">
                Learn more
              </Link>
              </p>
            </div>
          </div>
        </div>
      </div>


      {/* Why CRYBO? */}
      <div className="py-20 px-4 sm:px-6 lg:px-8 bg-background-alt">
        <div className="max-w-7xl mx-auto">
          <h2 className="text-3xl sm:text-4xl font-outfit font-bold text-center mb-12">
            Why CRYBO?
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-10">
            <div className="space-y-6">
              <div>
                <h3 className="text-xl font-outfit font-semibold mb-1">
                  Speed Beyond Human Capability
                </h3>
                <p className="text-neutral-400">
                  Your bot reacts instantly to market signals — faster than any manual trader.
                </p>
              </div>
              <div>
                <h3 className="text-xl font-outfit font-semibold mb-1">
                  Emotionless, Consistent Execution
                </h3>
                <p className="text-neutral-400">
                  No fear. No greed. No hesitation. Just pure rules-based trading.
                </p>
              </div>
              <div>
                <h3 className="text-xl font-outfit font-semibold mb-1">
                  Multiple Proven Strategies
                </h3>
                <p className="text-neutral-400">
                  RSI scalping, Grid Trading, Bollinger Bands, MA Trend — switch anytime with a single
                  click.
                </p>
              </div>
            </div>
            <div className="space-y-6">
              <div>
                <h3 className="text-xl font-outfit font-semibold mb-1">
                  Multi-Pair Auto-Scanning
                </h3>
                <p className="text-neutral-400">
                  Let CRYBO monitor top-performing pairs automatically and enter trades the moment
                  opportunities appear.
                </p>
              </div>
              <div>
                <h3 className="text-xl font-outfit font-semibold mb-1">
                  Your Keys. Your Control. Your Profits.
                </h3>
                <p className="text-neutral-400">
                  We never withdraw your funds. You connect trade-only API keys and remain in full
                  control at all times.
                </p>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* How It Works */}
      <div className="py-20 px-4 sm:px-6 lg:px-8">
        <div className="max-w-7xl mx-auto">
          <h2 className="text-3xl sm:text-4xl font-outfit font-bold text-center mb-12">
            How It Works
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-8">
            <div className="card text-center">
              <div className="text-3xl font-outfit font-bold text-primary mb-2">1</div>
              <h3 className="text-lg font-semibold mb-2">Connect Your Exchange</h3>
              <p className="text-neutral-400 text-sm">
                Securely add your KuCoin API keys (trade-only, no withdrawals).
              </p>
            </div>
            <div className="card text-center">
              <div className="text-3xl font-outfit font-bold text-primary mb-2">2</div>
              <h3 className="text-lg font-semibold mb-2">Choose Your Strategy</h3>
              <p className="text-neutral-400 text-sm">
                Pick from battle-tested algorithms — or switch daily as the market changes.
              </p>
            </div>
            <div className="card text-center">
              <div className="text-3xl font-outfit font-bold text-primary mb-2">3</div>
              <h3 className="text-lg font-semibold mb-2">Set Risk &amp; Allocation</h3>
              <p className="text-neutral-400 text-sm">
                You decide how much capital each bot can use and how aggressive it should be.
              </p>
            </div>
            <div className="card text-center">
              <div className="text-3xl font-outfit font-bold text-primary mb-2">4</div>
              <h3 className="text-lg font-semibold mb-2">Let CRYBO Handle the Rest</h3>
              <p className="text-neutral-400 text-sm">
                Your bots start analyzing, trading, and managing positions automatically — 24/7.
              </p>
            </div>
          </div>
        </div>
      </div>

      {/* Built for All Traders */}
      <div className="py-20 px-4 sm:px-6 lg:px-8 bg-background-subtle/60">
        <div className="max-w-7xl mx-auto">
          <h2 className="text-3xl sm:text-4xl font-outfit font-bold text-center mb-12">
            Built for All Traders
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
            <div className="card" data-testid="built-beginner">
              <h3 className="text-xl font-outfit font-semibold mb-3">Beginner Friendly</h3>
              <p className="text-neutral-400">
                Simple setup. Safe defaults. No experience needed — launch your first bot in minutes.
              </p>
            </div>
            <div className="card" data-testid="built-pro">
              <h3 className="text-xl font-outfit font-semibold mb-3">Pro Trader Power</h3>
              <p className="text-neutral-400">
                Multi-pair scanning, capital limits, and advanced metrics for serious traders.
              </p>
            </div>
            <div className="card" data-testid="built-scale">
              <h3 className="text-xl font-outfit font-semibold mb-3">Scalable Automation</h3>
              <p className="text-neutral-400">
                Run multiple bots simultaneously — each with its own strategy, scanner, and risk
                profile.
              </p>
            </div>
          </div>
        </div>
      </div>

      {/* Call to Action */}
      {!user ? login_links2() : null}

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
              <Link
                to="/register"
                className="btn-secondary w-full"
                data-testid="pricing-free-cta"
              >
                {renderPlanButton('free')}
              </Link>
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
              <ul className="space-y-3 mb-8 text-neutral-300">
                <li>✓ 3 Active Bots</li>
                <li>✓ 2 Auto-rotated Scanner Strategies</li>
                <li>✓ 2 Trading Strategies</li>
                <li>✓ {currencySymbol}1,000 Max Allocation</li>
                <li>✓ Advanced Support</li>
              </ul>
              {/* Standard plan */}
              <Link
                to={`/upgrade?plan=standard&interval=${isYearly ? 'yearly' : 'monthly'}&currency=${currency.toLowerCase()}`}
                className="btn-secondary w-full"
                data-testid="pricing-standard-cta"
              >
                {renderPlanButton('standard')}
              </Link>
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
              <ul className="space-y-3 mb-8 text-neutral-300">
                <li>✓ 10 Active Bots</li>
                <li>✓ 3 Auto-rotated Scanner Strategies</li>
                <li>✓ 3 Trading Strategies</li>
                <li>✓ {currencySymbol}10,000 Max Allocation</li>
                <li>✓ Priority Support</li>
              </ul>
              {/* Pro plan */}
              <Link
                to={`/upgrade?plan=pro&interval=${isYearly ? 'yearly' : 'monthly'}&currency=${currency.toLowerCase()}`}
                className="btn-secondary w-full"
                data-testid="pricing-pro-cta"
              >
                {renderPlanButton('pro')}
              </Link>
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
                <Link
                  to={`/upgrade?plan=elite&interval=${isYearly ? 'yearly' : 'monthly'}&currency=${currency.toLowerCase()}`}
                  className="btn-primary w-full md:w-auto"
                  data-testid="pricing-enterprise-cta"
                >
                  {renderPlanButton('elite')}
                </Link>
              </div>
            </div>
          </div>
        </div>
      </div>

      <footer className="py-12 px-4 sm:px-6 lg:px-8 border-t border-neutral-800">
        <div className="max-w-7xl mx-auto text-center text-neutral-500 text-sm">
          <p className="mb-4">
            <Lock size={16} className="inline mr-2" />
            This is not financial advice. Crypto trading involves significant risk. Only trade what
            you can afford to lose.
            <br />
            © 2025 Crybo Trader. All rights reserved.
          </p>
        </div>
      </footer>
    </div>
  );
};

export default LandingPage;