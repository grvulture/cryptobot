import React from 'react';
import { Link } from 'react-router-dom';
import { Lock } from 'lucide-react';

const Footer = () => {
  return (
    <footer className="py-12 px-4 sm:px-6 lg:px-8 border-t border-neutral-800">
      <div className="max-w-7xl mx-auto text-center text-neutral-500 text-sm">
        <div className="mb-4 flex flex-wrap items-center justify-center gap-4">
          <Link
            to="/terms"
            className="text-neutral-500 hover:text-neutral-200 transition-colors"
            data-testid="footer-terms"
          >
            Terms
          </Link>
          <span className="text-neutral-700">|</span>
          <Link
            to="/privacy"
            className="text-neutral-500 hover:text-neutral-200 transition-colors"
            data-testid="footer-privacy"
          >
            Privacy Policy
          </Link>
        </div>

        <p className="mb-4">
          <Lock size={16} className="inline mr-2" />
          This is not financial advice. Crypto trading involves significant risk. Only trade what you can afford to lose.
          <br />
          © 2025 Crybo Trader. All rights reserved.
        </p>
      </div>
    </footer>
  );
};

export default Footer;
