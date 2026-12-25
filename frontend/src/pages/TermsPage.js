import React from 'react';
import Navbar from '@/components/Navbar';

const TermsPage = () => {
  return (
    <div className="min-h-screen bg-background flex flex-col" data-testid="terms-page">
      <Navbar />
      <main className="flex-1 px-4 py-12">
        <div className="max-w-3xl mx-auto">
          <h1 className="text-3xl sm:text-4xl font-outfit font-bold mb-6">Terms of Service</h1>
          <p className="text-neutral-400 mb-8">
            These Terms of Service govern your access to and use of Crybo Trader (the "Service").
            By using the Service, you agree to these Terms. If you do not agree, do not use the Service.
          </p>

          <section className="space-y-4 mb-8">
            <h2 className="text-xl font-outfit font-semibold">1. Eligibility and Account</h2>
            <p className="text-neutral-400">
              You must be legally able to enter into a binding agreement in your jurisdiction. You are responsible for
              maintaining the confidentiality of your account credentials and for all activity under your account.
            </p>
          </section>

          <section className="space-y-4 mb-8">
            <h2 className="text-xl font-outfit font-semibold">2. Trading Risk Disclosure</h2>
            <p className="text-neutral-400">
              The Service provides tools for automated trading. Crypto assets are volatile and trading involves significant
              risk, including the risk of total loss. The Service is not financial advice.
            </p>
          </section>

          <section className="space-y-4 mb-8">
            <h2 className="text-xl font-outfit font-semibold">3. Third-Party Services</h2>
            <p className="text-neutral-400">
              The Service may connect to third-party exchanges (e.g., via API keys). Your relationship with any third party is
              governed by that party’s terms. We are not responsible for third-party outages, actions, or policies.
            </p>
          </section>

          <section className="space-y-4 mb-8">
            <h2 className="text-xl font-outfit font-semibold">4. Subscriptions, Fees, and Billing</h2>
            <p className="text-neutral-400">
              Subscription pricing, commissions (if applicable), and plan limits are described in the app. Fees are subject to
              change with notice. You are responsible for any taxes or exchange fees charged by third parties.
            </p>
          </section>

          <section className="space-y-4 mb-8">
            <h2 className="text-xl font-outfit font-semibold">5. Acceptable Use</h2>
            <p className="text-neutral-400">
              You agree not to misuse the Service, attempt unauthorized access, interfere with operation, or use the Service in
              violation of laws or regulations.
            </p>
          </section>

          <section className="space-y-4 mb-8">
            <h2 className="text-xl font-outfit font-semibold">6. Suspension and Termination</h2>
            <p className="text-neutral-400">
              We may suspend or terminate access if we reasonably believe you violated these Terms, created risk to the Service,
              or for security reasons.
            </p>
          </section>

          <section className="space-y-4 mb-8">
            <h2 className="text-xl font-outfit font-semibold">7. Disclaimers and Limitation of Liability</h2>
            <p className="text-neutral-400">
              The Service is provided "as is" and "as available". To the maximum extent permitted by law, we disclaim warranties
              and limit liability for indirect, incidental, special, consequential, or punitive damages.
            </p>
          </section>

          <section className="space-y-4">
            <h2 className="text-xl font-outfit font-semibold">8. Contact</h2>
            <p className="text-neutral-400">
              For questions about these Terms, contact us via the support channel listed in the app.
            </p>
          </section>
        </div>
      </main>
    </div>
  );
};

export default TermsPage;
