import React from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';
import { TrendingUp, Shield, Zap, BarChart3 } from 'lucide-react';
import Navbar from '@/components/Navbar';
import PricingSection from '@/components/PricingSection';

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
                RSI Scalping, Smart Grid (Auto), Top-10s, New listings, and other strategies ready to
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
                  RSI scalping, Smart Grid (Auto), Bollinger Bands, MA Trend — switch anytime with a single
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

      <PricingSection showChooseButtons={false} />

    </div>
  );
};

export default LandingPage;