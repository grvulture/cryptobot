// Centralized plan definitions for pricing pages, upgrade flows, and comparison tables.
// NOTE: Plan keys are used across the frontend (and typically the backend) and should remain stable.

export const PLAN_KEYS = {
  STARTER: 'starter',
  ENTRY: 'entry',
  PERFORMANCE_ONLY: 'performance_only',
  STANDARD: 'standard',
  PROFESSIONAL: 'professional',
  ELITE: 'elite',
};

// "2 free months" annually = pay for 10 months.
const annualFromMonthly = (monthly) => Math.round(monthly * 10 * 100) / 100;

export const normalizePlanKey = (rawPlanKey) => {
  const key = (rawPlanKey || '').toString().trim().toLowerCase();
  if (!key) return PLAN_KEYS.STARTER;

  // Backwards compatibility with older plan names.
  if (key === 'free') return PLAN_KEYS.STARTER;
  if (key === 'pro') return PLAN_KEYS.PROFESSIONAL;
  if (key === 'elite_trader') return PLAN_KEYS.ELITE;

  // Accept both "performance-only" and internal key.
  if (key === 'performance-only' || key === 'performance_only') return PLAN_KEYS.PERFORMANCE_ONLY;

  // Pass-through for new keys.
  if (Object.values(PLAN_KEYS).includes(key)) return key;

  return PLAN_KEYS.STARTER;
};

export const PLAN_DEFINITIONS = {
  [PLAN_KEYS.STARTER]: {
    key: PLAN_KEYS.STARTER,
    label: 'Starter',
    shortLabel: 'Starter',
    badge: 'Free / Trial',
    highlight: false,
    ctaLabel: 'Start Free',
    pricing: {
      model: 'commission_only',
      monthly: 0,
      yearly: 0,
      commissionPct: 15,
    },
    limits: {
      bots: 1,
      maxAllocation: 100,
      scanners: [
        'Range-Bound / Low-Trend Scanner',
      ],
      strategies: [
        'Adaptive Orchestrator (Auto-select within your plan limits)',
        'RSI Signals (low-frequency mode)',
      ],
    },
    positioning: 'Onboarding & trust',
    description:
      'Start with safe defaults and small capital limits. Learn the system and validate behavior in live markets.',
  },

  [PLAN_KEYS.ENTRY]: {
    key: PLAN_KEYS.ENTRY,
    label: 'Entry',
    shortLabel: 'Entry',
    badge: 'Casual users',
    highlight: false,
    ctaLabel: 'Upgrade to Entry',
    pricing: {
      model: 'dual',
      optionA: { monthly: 9, yearly: annualFromMonthly(9) },
      optionB: { monthly: 4.9, yearly: annualFromMonthly(4.9), commissionPct: 15 },
    },
    limits: {
      bots: 2,
      maxAllocation: 250,
      scanners: [
        'Range-Bound / Low-Trend Scanner',
        'Top-10 Movers Scanner',
      ],
      strategies: [
        'Adaptive Orchestrator (Auto-select within your plan limits)',
        'Limited RSI Scalping (cooldown / wider targets)',
        'MA Crossover',
      ],
    },
    positioning: 'Testing multiple strategies',
    description:
      'For casual users who want two bots and a controlled set of strategies and scanners.',
  },

  [PLAN_KEYS.PERFORMANCE_ONLY]: {
    key: PLAN_KEYS.PERFORMANCE_ONLY,
    label: 'Performance-Only',
    shortLabel: 'Performance-Only',
    badge: 'Highlighted',
    highlight: true,
    ctaLabel: 'Trade Performance-Only',
    pricing: {
      model: 'commission_only',
      monthly: 0,
      yearly: 0,
      commissionPct: 20,
    },
    limits: {
      bots: 2,
      maxAllocation: 500,
      scanners: [
        'Range-Bound / Low-Trend Scanner',
        'Top-10 Movers Scanner',
        'Breakout Watchlist Scanner',
      ],
      strategies: [
        'Adaptive Orchestrator (Auto-select within your plan limits)',
        'RSI (non-scalping / conservative configuration)',
        'MA Crossover',
        'Breakout Momentum',
      ],
    },
    positioning: 'We earn only if you earn',
    description:
      'No fixed monthly fee. You pay only a commission on profitable performance — direct incentive alignment.',
  },

  [PLAN_KEYS.STANDARD]: {
    key: PLAN_KEYS.STANDARD,
    label: 'Standard',
    shortLabel: 'Standard',
    badge: 'MOST POPULAR',
    highlight: false,
    isMostPopular: true,
    ctaLabel: 'Start Trading Seriously',
    pricing: {
      model: 'dual',
      optionA: { monthly: 19, yearly: annualFromMonthly(19) },
      optionB: { monthly: 9.9, yearly: annualFromMonthly(9.9), commissionPct: 15 },
    },
    limits: {
      bots: 4,
      maxAllocation: 1000,
      scanners: [
        'Range-Bound / Low-Trend Scanner',
        'Top-10 Movers Scanner',
        'Breakout Watchlist Scanner',
        'Top-10 Volume Scanner',
      ],
      strategies: [
        'Adaptive Orchestrator (Auto-select within your plan limits)',
        'RSI Scalping',
        'MA Crossover',
        'Breakout Momentum',
        'Smart Grid (Auto)',
      ],
    },
    positioning: 'Conversion engine',
    description:
      'Meaningful automation starts here: diversified logic, more bots, and enough allocation headroom to reduce noise.',
  },

  [PLAN_KEYS.PROFESSIONAL]: {
    key: PLAN_KEYS.PROFESSIONAL,
    label: 'Professional',
    shortLabel: 'Professional',
    badge: 'Bronze / Silver / Gold',
    highlight: false,
    ctaLabel: 'Go Professional',
    pricing: {
      model: 'dual',
      optionA: { monthly: 49, yearly: annualFromMonthly(49) },
      optionB: { monthly: 29.9, yearly: annualFromMonthly(29.9), commissionPct: 15 },
    },
    limits: {
      bots: 10,
      maxAllocation: 10000,
      scanners: [
        'Range-Bound / Low-Trend Scanner',
        'Top-10 Movers Scanner',
        'Breakout Watchlist Scanner',
        'Top-10 Volume Scanner',
        'Volatility Contraction Scanner (Silver & Gold)',
      ],
      strategies: [
        'Adaptive Orchestrator (Auto-select within your plan limits)',
        'RSI Scalping',
        'MA Crossover',
        'Breakout Momentum',
        'Smart Grid (Auto)',
        'Bollinger Bands',
        'New Listing Momentum (Gold)',
      ],
    },
    positioning: 'Serious traders',
    description:
      'More bots, more market coverage, and badge-tier unlocks for advanced scanners and event-driven logic.',
  },

  [PLAN_KEYS.ELITE]: {
    key: PLAN_KEYS.ELITE,
    label: 'Elite',
    shortLabel: 'Elite',
    badge: 'Power users / funds',
    highlight: false,
    ctaLabel: 'Unlock Elite',
    pricing: {
      model: 'dual',
      optionA: { monthly: 149, yearly: annualFromMonthly(149) },
      optionB: { monthly: 49.9, yearly: annualFromMonthly(49.9), commissionPct: 15 },
    },
    limits: {
      bots: 50,
      maxAllocation: 100000,
      scanners: [
        'Range-Bound / Low-Trend Scanner',
        'Top-10 Movers Scanner',
        'Breakout Watchlist Scanner',
        'Top-10 Volume Scanner',
        'Volatility Contraction Scanner',
      ],
      strategies: [
        'Adaptive Orchestrator (Auto-select within your plan limits)',
        'RSI Scalping',
        'MA Crossover',
        'Breakout Momentum',
        'Smart Grid (Auto)',
        'Bollinger Bands',
        'New Listing Momentum',
        'Listing Event Breakout',
      ],
    },
    positioning: 'Scale + event-driven strategies',
    description:
      'For power users running many bots with large allocations, including event-driven strategies and maximum scalability.',
  },
};

export const formatMoney = (value, currency) => {
  const symbol = currency === 'EUR' ? '€' : '$';
  const n = Number(value);
  if (Number.isNaN(n)) return `${symbol}${value}`;
  // Keep 2 decimals only when needed.
  const str = n % 1 === 0 ? n.toFixed(0) : n.toFixed(2);
  return `${symbol}${str}`;
};
