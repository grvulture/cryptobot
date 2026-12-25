import React from 'react';

// Banner is shown ONLY when the app uses non-essential cookies.
// Enable by setting: REACT_APP_USE_NON_ESSENTIAL_COOKIES=true
const SHOULD_SHOW_BANNER = String(process.env.REACT_APP_USE_NON_ESSENTIAL_COOKIES || '').toLowerCase() === 'true';

const STORAGE_KEY = 'cookie_consent_v1';

const CookieConsentBanner = () => {
  const [isVisible, setIsVisible] = React.useState(false);

  React.useEffect(() => {
    if (!SHOULD_SHOW_BANNER) return;
    const existing = localStorage.getItem(STORAGE_KEY);
    if (!existing) setIsVisible(true);
  }, []);

  const setConsent = (value) => {
    localStorage.setItem(STORAGE_KEY, value);
    setIsVisible(false);
  };

  if (!SHOULD_SHOW_BANNER || !isVisible) return null;

  return (
    <div
      className="fixed bottom-0 left-0 right-0 z-50 border-t border-neutral-800 bg-background/95 backdrop-blur px-4 py-4"
      data-testid="cookie-banner"
      role="dialog"
      aria-live="polite"
      aria-label="Cookie consent"
    >
      <div className="max-w-7xl mx-auto flex flex-col md:flex-row md:items-center md:justify-between gap-4">
        <div className="text-sm text-neutral-300">
          <div className="font-semibold text-neutral-100 mb-1">Cookies & Privacy</div>
          <div className="text-neutral-400">
            We use cookies only where necessary to run the service. If we add non-essential cookies (e.g., analytics), you can
            choose to accept or reject them here.
            {' '}
            <span className="text-neutral-500">You can update your choice anytime by clearing your browser storage.</span>
          </div>
        </div>

        <div className="flex flex-col sm:flex-row gap-3 sm:items-center sm:justify-end">
          <button
            type="button"
            className="btn-secondary"
            onClick={() => setConsent('rejected')}
            data-testid="cookie-reject"
          >
            Reject
          </button>
          <button
            type="button"
            className="btn-primary"
            onClick={() => setConsent('accepted')}
            data-testid="cookie-accept"
          >
            Accept
          </button>
        </div>
      </div>
    </div>
  );
};

export default CookieConsentBanner;
