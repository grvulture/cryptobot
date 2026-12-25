import React, { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import axios from 'axios';
import { toast } from 'sonner';
import Navbar from '@/components/Navbar';
import { useAuth } from '@/context/AuthContext';
import { Bot, Settings, DollarSign, Info } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const BotCreate = () => {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [loading, setLoading] = useState(false);

  /**
   * Risk Profile presets:
   * - Applied to TP/SL for strategies that support them (RSI, Bollinger, MA Crossover)
   * - Applied to RSI thresholds only for RSI Scalping
   *
   * NOTE: We keep RSI period stable (14) across profiles by default (scanner-friendly).
   */
  const RISK_PROFILES = useMemo(
    () => [
      { value: 'defensive', label: 'Defensive' },
      { value: 'balanced', label: 'Balanced' },
      { value: 'aggressive', label: 'Aggressive' }
    ],
    []
  );

  const RISK_DEFAULTS = useMemo(
    () => ({
      rsi_scalping: {
        defensive: {
          rsi_period: 14,
          oversold_threshold: 35,
          overbought_threshold: 65,
          take_profit_percent: 1.0,
          stop_loss_percent: 0.8
        },
        balanced: {
          rsi_period: 14,
          oversold_threshold: 33,
          overbought_threshold: 67,
          take_profit_percent: 1.5,
          stop_loss_percent: 1.0
        },
        aggressive: {
          rsi_period: 14,
          oversold_threshold: 30,
          overbought_threshold: 70,
          take_profit_percent: 2.0,
          stop_loss_percent: 1.5
        }
      },
      bollinger_bands: {
        defensive: { take_profit_percent: 1.0, stop_loss_percent: 0.8 },
        balanced: { take_profit_percent: 1.5, stop_loss_percent: 1.0 },
        aggressive: { take_profit_percent: 2.0, stop_loss_percent: 1.5 }
      },
      ma_crossover: {
        defensive: { take_profit_percent: 1.0, stop_loss_percent: 0.8 },
        balanced: { take_profit_percent: 1.5, stop_loss_percent: 1.0 },
        aggressive: { take_profit_percent: 2.0, stop_loss_percent: 1.5 }
      },
      // Grid Trading is automatic (scanner-selected pairs), so risk presets map to
      // ATR-based range width + grid density.
      grid_trading: {
        defensive: { atr_period: 14, atr_multiplier: 3.0, grid_levels: 12 },
        balanced: { atr_period: 14, atr_multiplier: 2.0, grid_levels: 18 },
        aggressive: { atr_period: 14, atr_multiplier: 1.2, grid_levels: 30 }
      }
    }),
    []
  );

  const applyRiskDefaults = (strategy, riskProfile) => {
    const stratDefaults = RISK_DEFAULTS[strategy];
    if (!stratDefaults) return {};
    const profileDefaults = stratDefaults[riskProfile];
    return profileDefaults || {};
  };

  const [formData, setFormData] = useState({
    strategy: 'rsi_scalping',
    scanner: 'range_bound_low_trend',

    // New field: always default to Balanced
    risk_profile: 'balanced',

    allocation_amount: 50,
    timeframe: '5m',

    // RSI fields (will be updated by risk profile for RSI strategy)
    rsi_period: 14,
    oversold_threshold: 33,
    overbought_threshold: 67,

    // Shared TP/SL fields (used by multiple strategies)
    take_profit_percent: 1.5,
    stop_loss_percent: 1.0,

    // Grid Trading (automatic bounds)
    atr_period: 14,
    atr_multiplier: 2.0,
    grid_levels: 18
  });

  const EVENT_STRATEGIES = useMemo(
    () => new Set(['new_listing_momentum', 'listing_event_breakout']),
    []
  );

  /**
   * AI-assisted guardrails
   * Only allow strategy/scanner combinations that are meaningful and empirically aligned.
   * (We still enforce this server-side as well, but the UI should prevent misconfiguration.)
   */
  const STRATEGY_SCANNER_RULES = useMemo(
    () => ({
      adaptive_orchestrator: {
        recommended: 'auto',
        allowed: ['auto'],
        notes: {
          auto: 'Locked: Adaptive Auto-Select (Orchestrator).'
        }
      },
      rsi_scalping: {
        recommended: 'range_bound_low_trend',
        allowed: ['range_bound_low_trend', 'top_volume'],
        notes: {
          range_bound_low_trend: 'Best-fit for RSI Scalping (range environments).',
          top_volume: 'Secondary fit when ranges exist but liquidity is the priority.'
        }
      },
      grid_trading: {
        recommended: 'range_bound_low_trend',
        allowed: ['range_bound_low_trend', 'top_volume'],
        notes: {
          range_bound_low_trend: 'Best-fit for Smart Grid (Auto) (mean-reversion / low-trend).',
          top_volume: 'Secondary fit when ranges exist but you want higher liquidity.'
        }
      },
      bollinger_bands: {
        recommended: 'volatility_contraction',
        allowed: ['volatility_contraction', 'breakout_watch'],
        notes: {
          volatility_contraction: 'Best-fit: squeeze detection aligns with Bollinger logic.',
          breakout_watch:
            'Secondary fit only if your Bollinger logic trades squeeze-breakout setups (not mid-band fades).'
        }
      },
      ma_crossover: {
        recommended: 'top_movers',
        allowed: ['top_movers', 'breakout_watch'],
        notes: {
          top_movers: 'Best-fit: trending regimes are where MA crossovers perform best.',
          breakout_watch:
            'Secondary fit when volume confirmation is enforced; otherwise whipsaws dominate.'
        }
      },
      breakout_momentum: {
        recommended: 'breakout_watch',
        allowed: ['breakout_watch', 'volatility_contraction', 'top_movers'],
        notes: {
          breakout_watch: 'Best-fit: purpose-built for breakout entries with structure.',
          volatility_contraction: 'Secondary fit: squeeze-to-expansion breakouts.',
          top_movers:
            'Optional: requires filters (exclude extreme spikes, require volume expansion, smaller size, tighter exits).'
        }
      },
      // Event-driven (isolated) strategies: scanner is locked.
      new_listing_momentum: {
        recommended: 'event_detection',
        allowed: ['event_detection'],
        notes: {
          event_detection: 'Locked: Event Detection (no manual scanner selection).'
        }
      },
      listing_event_breakout: {
        recommended: 'event_detection',
        allowed: ['event_detection'],
        notes: {
          event_detection: 'Locked: Event Detection (no manual scanner selection).'
        }
      }
    }),
    []
  );

  
  useEffect(() => {
    // Lock scanner to Auto for Adaptive (Auto).
    if (formData.strategy !== 'adaptive_orchestrator') return;

    setFormData((prev) => ({ ...prev, scanner: 'auto' }));
  }, [formData.strategy]);
useEffect(() => {
    // Lock scanner to Event Detection for event-driven strategies.
    if (!EVENT_STRATEGIES.has(formData.strategy)) return;

    setFormData((prev) => {
      const next = { ...prev, scanner: 'event_detection' };
      // Provide sensible, isolated defaults without increasing UI complexity.
      if (prev.strategy === 'new_listing_momentum') {
        next.timeframe = '1m';
        next.allocation_amount = Math.min(Number(prev.allocation_amount) || 0, 20);
        next.take_profit_percent = 12;
        next.stop_loss_percent = 5;
      } else if (prev.strategy === 'listing_event_breakout') {
        next.timeframe = '5m';
        next.take_profit_percent = 4;
        next.stop_loss_percent = 2;
      }
      return next;
    });
  }, [formData.strategy, EVENT_STRATEGIES]);

  const TIMEFRAMES = [
    { value: '1m', label: '1 minute' },
    { value: '5m', label: '5 minutes' },
    { value: '15m', label: '15 minutes' },
    { value: '30m', label: '30 minutes' },
    { value: '1h', label: '1 hour' },
    { value: '2h', label: '2 hours' },
    { value: '4h', label: '4 hours' },
    { value: '6h', label: '6 hours' },
    { value: '12h', label: '12 hours' },
    { value: '24h', label: '24 hours' }
  ];

  const getAvailableStrategies = () => {
    const strategies = {
      starter: [
        { value: 'rsi_scalping', label: 'RSI Scalping' },
        { value: 'adaptive_orchestrator', label: 'Adaptive (Auto)' },
      ],
      entry: [
        { value: 'rsi_scalping', label: 'RSI Scalping' },
        { value: 'adaptive_orchestrator', label: 'Adaptive (Auto)' },
        { value: 'ma_crossover', label: 'MA Crossover' }
      ],
      performance_only: [
        { value: 'rsi_scalping', label: 'RSI Scalping' },
        { value: 'adaptive_orchestrator', label: 'Adaptive (Auto)' },
        { value: 'ma_crossover', label: 'MA Crossover' },
        { value: 'breakout_momentum', label: 'Breakout Momentum' }
      ],
      standard: [
        { value: 'rsi_scalping', label: 'RSI Scalping' },
        { value: 'adaptive_orchestrator', label: 'Adaptive (Auto)' },
        { value: 'grid_trading', label: 'Smart Grid (Auto)' },
        { value: 'bollinger_bands', label: 'Bollinger Bands' },
        { value: 'ma_crossover', label: 'MA Crossover' },
        { value: 'breakout_momentum', label: 'Breakout Momentum' }
      ],
      professional: [
        { value: 'rsi_scalping', label: 'RSI Scalping' },
        { value: 'adaptive_orchestrator', label: 'Adaptive (Auto)' },
        { value: 'grid_trading', label: 'Smart Grid (Auto)' },
        { value: 'bollinger_bands', label: 'Bollinger Bands' },
        { value: 'ma_crossover', label: 'MA Crossover' },
        { value: 'breakout_momentum', label: 'Breakout Momentum' }
      ],
      elite: [
        { value: 'rsi_scalping', label: 'RSI Scalping' },
        { value: 'adaptive_orchestrator', label: 'Adaptive (Auto)' },
        { value: 'grid_trading', label: 'Smart Grid (Auto)' },
        { value: 'bollinger_bands', label: 'Bollinger Bands' },
        { value: 'ma_crossover', label: 'MA Crossover' },
        { value: 'breakout_momentum', label: 'Breakout Momentum' },
        { value: 'new_listing_momentum', label: 'New Listing Momentum (Extreme Risk)' },
        { value: 'listing_event_breakout', label: 'Listing Event Breakout (High Risk)' }
      ]
    };
    return strategies[user?.subscription_plan] || strategies.starter;
  };

  const getAvailableScanners = () => {
    const scanners = {
      starter: [{ value: 'range_bound_low_trend', label: 'Range-Bound / Low-Trend' }],
      entry: [
        { value: 'range_bound_low_trend', label: 'Range-Bound / Low-Trend' },
        { value: 'auto', label: 'Adaptive Auto-Select (Orchestrator)' },
        { value: 'top_volume', label: 'Top-10 Volume' },
        { value: 'top_movers', label: 'Top-10 Movers' }
      ],
      performance_only: [
        { value: 'range_bound_low_trend', label: 'Range-Bound / Low-Trend' },
        { value: 'auto', label: 'Adaptive Auto-Select (Orchestrator)' },
        { value: 'top_volume', label: 'Top-10 Volume' },
        { value: 'top_movers', label: 'Top-10 Movers' },
        { value: 'breakout_watch', label: 'Breakout Watchlist' }
      ],
      standard: [
        { value: 'range_bound_low_trend', label: 'Range-Bound / Low-Trend' },
        { value: 'auto', label: 'Adaptive Auto-Select (Orchestrator)' },
        { value: 'volatility_contraction', label: 'Volatility Contraction' },
        { value: 'top_volume', label: 'Top-10 Volume' },
        { value: 'top_movers', label: 'Top-10 Movers' }
      ],
      professional: [
        { value: 'range_bound_low_trend', label: 'Range-Bound / Low-Trend' },
        { value: 'auto', label: 'Adaptive Auto-Select (Orchestrator)' },
        { value: 'volatility_contraction', label: 'Volatility Contraction' },
        { value: 'top_volume', label: 'Top-10 Volume' },
        { value: 'top_movers', label: 'Top-10 Movers' }
      ],
      elite: [
        { value: 'range_bound_low_trend', label: 'Range-Bound / Low-Trend' },
        { value: 'auto', label: 'Adaptive Auto-Select (Orchestrator)' },
        { value: 'volatility_contraction', label: 'Volatility Contraction' },
        { value: 'top_volume', label: 'Top-10 Volume' },
        { value: 'top_movers', label: 'Top-10 Movers' },
        { value: 'breakout_watch', label: 'Breakout Watchlist' },
        { value: 'event_detection', label: 'Event Detection' }
      ]
    };
    return scanners[user?.subscription_plan] || scanners.starter;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (user?.commission_blocked) {
      toast.error('Commission invoice overdue. Bot actions are paused until payment is completed.');
      setLoading(false);
      return;
    }
    setLoading(true);

    try {
      // Defensive: ensure the selected scanner is valid for the strategy.
      const rule = STRATEGY_SCANNER_RULES[formData.strategy];
      if (rule?.allowed?.length && !rule.allowed.includes(formData.scanner)) {
        toast.error('Invalid strategy/scanner combination. Please use the recommended settings.');
        return;
      }

      const risk_profile =
        ['adaptive_orchestrator', 'new_listing_momentum', 'listing_event_breakout']
          .includes(formData.strategy)
          ? 'auto'
          : formData.risk_profile;

      let params = {
        timeframe: formData.timeframe,
        risk_profile
      };

      if (formData.strategy === 'rsi_scalping') {
        params = {
          ...params,
          rsi_period: parseInt(formData.rsi_period),
          oversold_threshold: parseFloat(formData.oversold_threshold),
          overbought_threshold: parseFloat(formData.overbought_threshold),
          take_profit_percent: parseFloat(formData.take_profit_percent),
          stop_loss_percent: parseFloat(formData.stop_loss_percent)
        };
      } else if (formData.strategy === 'grid_trading') {
        params = {
          ...params,
          atr_period: parseInt(formData.atr_period || 14),
          atr_multiplier: parseFloat(formData.atr_multiplier || 2.0),
          grid_levels: parseInt(formData.grid_levels || 18)
        };
      } else if (formData.strategy === 'bollinger_bands') {
        params = {
          ...params,
          period: parseInt(formData.period || 20),
          std_dev: parseFloat(formData.std_dev || 2),
          take_profit_percent: parseFloat(formData.take_profit_percent),
          stop_loss_percent: parseFloat(formData.stop_loss_percent)
        };
      } else if (formData.strategy === 'ma_crossover') {
        params = {
          ...params,
          fast_period: parseInt(formData.fast_period || 9),
          slow_period: parseInt(formData.slow_period || 21),
          take_profit_percent: parseFloat(formData.take_profit_percent),
          stop_loss_percent: parseFloat(formData.stop_loss_percent)
        };
      } else if (formData.strategy === 'new_listing_momentum') {
        const funds = Math.min(parseFloat(formData.allocation_amount), 20);
        params = {
          timeframe: '1m',
          fixed_funds: funds,
          entry_momentum_percent: 5,
          momentum_lookback: 3,
          volume_multiplier: 2,
          volume_lookback: 20,
          take_profit_percent: 12,
          stop_loss_percent: 5,
          max_holding_minutes: 30,
          event_limit: 10
        };
      } else if (formData.strategy === 'listing_event_breakout') {
        params = {
          timeframe: '5m',
          lookback: 20,
          breakout_buffer_percent: 0,
          volume_multiplier: 2,
          take_profit_percent: 4,
          stop_loss_percent: 2,
          exit_on_failed_breakout: true,
          max_holding_minutes: 240,
          event_limit: 10
        };
      }

      const botData = {
        strategy: formData.strategy,
        scanner: formData.scanner,
        allocation_amount: parseFloat(formData.allocation_amount),
        params
      };

      await axios.post(`${API}/bots/create`, botData);
      toast.success('Bot created successfully!');
      navigate('/dashboard');
    } catch (error) {
      console.error("CREATE BOT ERROR:", {
        message: error.message,
        code: error.code,
        status: error.response?.status,
        data: error.response?.data,
        headers: error.response?.headers,
        url: error.config?.url,
      });

      const status = error.response?.status;
      const detail = error.response?.data?.detail;

      // Duplicate bot (exact same config fingerprint)
      if (status === 409 && detail && typeof detail === 'object') {
        const msg = detail.message || 'You already have a bot with these exact settings.';
        toast.error(msg);

        const existingId = detail.existing_bot_id;
        if (existingId) {
          const go = window.confirm('Open the existing bot instead?');
          if (go) {
            navigate(`/bots/${existingId}`);
            return;
          }
        }
      } else {
        const backendMsg =
          (typeof error.response?.data === "string" ? error.response.data : null) ||
          (typeof detail === 'string' ? detail : null) ||
          error.response?.data?.message ||
          error.message;

        toast.error(backendMsg || "Failed to create bot");
      }
    } finally {
      setLoading(false);
    }
  };

  const handleChange = (field, value) => {
    // Special handling: switching strategy should reset risk profile to Balanced
    if (field === 'strategy') {
      const nextStrategy = value;
      const nextRiskProfile = 'balanced';
      const riskDefaults = applyRiskDefaults(nextStrategy, nextRiskProfile);

      // AI-assisted scanner selection: lock to the recommended scanner for the strategy
      // (within the user's plan), and prevent invalid pairings.
      const rule = STRATEGY_SCANNER_RULES[nextStrategy];
      const planScanners = getAvailableScanners();
      const allowedByRule = (rule?.allowed || []).length ? rule.allowed : planScanners.map((s) => s.value);
      const filtered = planScanners.filter((s) => allowedByRule.includes(s.value));
      const preferred = rule?.recommended;

      setFormData((prev) => {
        const nextScanner =
          filtered.find((s) => s.value === preferred)?.value ||
          filtered[0]?.value ||
          prev.scanner;

        return {
          ...prev,
          strategy: nextStrategy,
          scanner: nextScanner,
          risk_profile: nextRiskProfile,
          ...riskDefaults
        };
      });
      return;
    }

    // Special handling: changing risk profile should apply presets for the current strategy
    if (field === 'risk_profile') {
      const nextRiskProfile = value;
      const riskDefaults = applyRiskDefaults(formData.strategy, nextRiskProfile);

      setFormData((prev) => ({
        ...prev,
        risk_profile: nextRiskProfile,
        ...riskDefaults
      }));
      return;
    }

    setFormData((prev) => ({ ...prev, [field]: value }));
  };

  const availableStrategies = getAvailableStrategies();
  const availableScanners = getAvailableScanners();

  // Apply strategy/scanner guardrails on top of plan availability.
  const strategyScannerRule = STRATEGY_SCANNER_RULES[formData.strategy] || null;
  const filteredScanners = useMemo(() => {
    if (!strategyScannerRule?.allowed?.length) return availableScanners;
    return availableScanners.filter((s) => strategyScannerRule.allowed.includes(s.value));
  }, [availableScanners, strategyScannerRule]);

  const scannerGuidance = useMemo(() => {
    if (!strategyScannerRule) return null;
    const recommendedValue = strategyScannerRule.recommended;
    const recommendedLabel = filteredScanners.find((s) => s.value === recommendedValue)?.label;
    const others = filteredScanners
      .filter((s) => s.value !== recommendedValue)
      .map((s) => s.label);

    return {
      recommendedLabel: recommendedLabel || null,
      alternativeLabels: others,
      note: strategyScannerRule.notes?.[formData.scanner] || null
    };
  }, [strategyScannerRule, filteredScanners, formData.scanner]);

  // If the current scanner becomes invalid (e.g., plan change, strategy change), auto-correct.
  useEffect(() => {
    if (EVENT_STRATEGIES.has(formData.strategy)) return;
    if (!strategyScannerRule?.allowed?.length) return;
    if (filteredScanners.length === 0) return;

    const allowed = new Set(strategyScannerRule.allowed);
    if (!allowed.has(formData.scanner)) {
      const preferred = strategyScannerRule.recommended;
      const nextScanner =
        filteredScanners.find((s) => s.value === preferred)?.value || filteredScanners[0]?.value;
      if (nextScanner && nextScanner !== formData.scanner) {
        setFormData((prev) => ({ ...prev, scanner: nextScanner }));
      }
    }
  }, [formData.strategy, formData.scanner, filteredScanners, strategyScannerRule, EVENT_STRATEGIES]);

  return (
    <div className="min-h-screen bg-background" data-testid="bot-create-page">
      <Navbar />

      <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <div className="mb-8">
          <h1 className="text-3xl font-outfit font-bold mb-2 flex items-center gap-3" data-testid="create-bot-heading">
            <Bot className="text-primary" size={32} />
            Create Trading Bot
          </h1>
          <p className="text-neutral-400">Configure your automated trading bot</p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-6">
          <div className="card">
            <h2 className="text-xl font-outfit font-semibold mb-4 flex items-center gap-2">
              <Settings size={20} className="text-primary" />
              Basic Settings
            </h2>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              <div>
                <label className="block text-sm font-medium mb-2" htmlFor="strategy">
                  Trading Strategy
                </label>
                <select
                  id="strategy"
                  value={formData.strategy}
                  onChange={(e) => handleChange('strategy', e.target.value)}
                  className="w-full"
                  data-testid="strategy-select"
                >
                  {availableStrategies.map((s) => (
                    <option key={s.value} value={s.value}>
                      {s.label}
                    </option>
                  ))}
                </select>
                {formData.strategy === 'grid_trading' && (
                  <div className="text-xs text-neutral-500 mt-2 flex items-start gap-2">
                    <Info size={14} className="mt-[2px] text-neutral-400" />
                    <span title="This strategy uses an automatically calculated grid range to generate entry/exit signals; it does not place multiple simultaneous ladder orders.">
                      This strategy uses an automatically calculated grid range to generate entry/exit signals; it does not place multiple simultaneous ladder orders.
                    </span>
                  </div>
                )}
                <p className="text-xs text-neutral-500 mt-1">
                  Current plan: <span className="text-primary uppercase">{user?.subscription_plan}</span>
                </p>
              </div>

              <div>
                <label className="block text-sm font-medium mb-2" htmlFor="scanner">
                  Scanner Strategy
                </label>
                <select
                  id="scanner"
                  value={formData.scanner}
                  onChange={(e) => handleChange('scanner', e.target.value)}
                  disabled={EVENT_STRATEGIES.has(formData.strategy) || formData.strategy === 'adaptive_orchestrator'}
                  className="w-full"
                  data-testid="trading-pair-select"
                >
                  {filteredScanners.map((s) => (
                    <option key={s.value} value={s.value}>
                      {s.label}
                    </option>
                  ))}
                </select>
                {formData.strategy === 'adaptive_orchestrator' && (
                  <p className="text-xs text-neutral-500 mt-2">
                    Adaptive mode selects the best pair and strategy available in your plan. Scanner selection is automatic.
                  </p>
                )}
{EVENT_STRATEGIES.has(formData.strategy) && (
                  <p className="text-xs text-neutral-500 mt-2">
                    Locked to <span className="text-neutral-200">Event Detection</span> for event-driven strategies.
                  </p>
                )}

                {!EVENT_STRATEGIES.has(formData.strategy) && scannerGuidance && (
                  <div className="mt-2 space-y-1 text-xs text-neutral-500">
                    {scannerGuidance.recommendedLabel && (
                      <p>
                        Recommended: <span className="text-neutral-200">{scannerGuidance.recommendedLabel}</span>
                      </p>
                    )}
                    {scannerGuidance.alternativeLabels?.length > 0 && (
                      <p>
                        Alternative: <span className="text-neutral-200">{scannerGuidance.alternativeLabels.join(', ')}</span>
                      </p>
                    )}
                    {scannerGuidance.note && (
                      <p className="text-amber-300/80">{scannerGuidance.note}</p>
                    )}
                  </div>
                )}
              </div>

              {/* New: Risk Profile */}
              <div>
                <label className="block text-sm font-medium mb-2" htmlFor="risk_profile">
                  Risk Profile
                </label>
                <select
                  id="risk_profile"
                  value={formData.risk_profile}
                  onChange={(e) => handleChange('risk_profile', e.target.value)}
                  disabled={EVENT_STRATEGIES.has(formData.strategy) || formData.strategy === 'adaptive_orchestrator'}
                  className="w-full"
                  data-testid="risk-profile-select"
                >
                  {RISK_PROFILES.map((rp) => (
                    <option key={rp.value} value={rp.value}>
                      {rp.label}
                    </option>
                  ))}
                </select>
                <p className="text-xs text-neutral-500 mt-1">
                  Selecting a profile updates strategy parameters automatically.
                </p>
              </div>

              <div>
                <label className="block text-sm font-medium mb-2" htmlFor="timeframe">
                  Timeframe
                </label>
                <select
                  id="timeframe"
                  value={formData.timeframe}
                  onChange={(e) => handleChange('timeframe', e.target.value)}
                  className="w-full"
                  data-testid="timeframe-select"
                >
                  {TIMEFRAMES.map((tf) => (
                    <option key={tf.value} value={tf.value}>
                      {tf.label}
                    </option>
                  ))}
                </select>
                {EVENT_STRATEGIES.has(formData.strategy) && (
                  <p className="text-xs text-amber-300/80 mt-2">
                    Scanner is locked to <span className="font-semibold">Event Detection</span> for event-driven strategies.
                  </p>
                )}
              </div>

              <div>
                <label className="block text-sm font-medium mb-2" htmlFor="allocation_amount">
                  <DollarSign size={16} className="inline" /> Allocation Amount (USDT)
                </label>
                <input
                  id="allocation_amount"
                  type="number"
                  min="1"
                  step="0.01"
                  value={formData.allocation_amount}
                  onChange={(e) => handleChange('allocation_amount', e.target.value)}
                  className="w-full"
                  data-testid="allocation-input"
                />
                <p className="mt-2 text-xs text-amber-400 width-200">
                  ⚠️ Crybo does not lock or reserve funds on KuCoin. Your bot will use USDT from your KuCoin
                  <span className="font-semibold"> Trading Account</span> when placing orders. Make sure you keep at
                  least this allocation amount available there, otherwise orders may fail due to insufficient balance.
                </p>
              </div>
            </div>
          </div>

{formData.strategy === 'grid_trading' && (
  <div className="card">
    <h2 className="text-xl font-outfit font-semibold mb-4">Smart Grid (Auto) Parameters</h2>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                <div>
                  <label className="block text-sm font-medium mb-2" htmlFor="atr_period">
                    ATR Period
                  </label>
                  <input
                    id="atr_period"
                    type="number"
                    min="5"
                    max="50"
                    value={formData.atr_period}
                    onChange={(e) => handleChange('atr_period', e.target.value)}
                    className="w-full"
                  />
                  <p className="text-xs text-neutral-500 mt-1">Typical: 14. Used to measure volatility.</p>
                </div>

                <div>
                  <label className="block text-sm font-medium mb-2" htmlFor="atr_multiplier">
                    ATR Multiplier
                  </label>
                  <input
                    id="atr_multiplier"
                    type="number"
                    min="0.5"
                    max="10"
                    step="0.1"
                    value={formData.atr_multiplier}
                    onChange={(e) => handleChange('atr_multiplier', e.target.value)}
                    className="w-full"
                  />
                  <p className="text-xs text-neutral-500 mt-1">Higher = wider grid range.</p>
                </div>

                <div>
                  <label className="block text-sm font-medium mb-2" htmlFor="grid_levels">
                    Number of Grid Levels
                  </label>
                  <input
                    id="grid_levels"
                    type="number"
                    min="5"
                    max="60"
                    value={formData.grid_levels}
                    onChange={(e) => handleChange('grid_levels', e.target.value)}
                    className="w-full"
                  />
                  <p className="text-xs text-neutral-500 mt-1">More levels = tighter spacing and more trades.</p>
                </div>

                <div className="text-xs text-neutral-500 leading-relaxed">
                  <p className="mb-2">The bot derives bounds automatically after the scanner selects a pair:</p>
                  <p className="font-mono">
                    lower = price − (ATR × multiplier)
                    <br />
                    upper = price + (ATR × multiplier)
                  </p>
                </div>
              </div>
            </div>
          )}

          {formData.strategy === 'bollinger_bands' && (
            <div className="card">
              <h2 className="text-xl font-outfit font-semibold mb-4">Bollinger Bands Parameters</h2>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                <div>
                  <label className="block text-sm font-medium mb-2">Period</label>
                  <input
                    type="number"
                    min="10"
                    max="50"
                    value={formData.period || 20}
                    onChange={(e) => handleChange('period', e.target.value)}
                    className="w-full"
                  />
                  <p className="text-xs text-neutral-500 mt-1">Typical: 20</p>
                </div>
                <div>
                  <label className="block text-sm font-medium mb-2">Standard Deviation</label>
                  <input
                    type="number"
                    min="1"
                    max="3"
                    step="0.1"
                    value={formData.std_dev || 2}
                    onChange={(e) => handleChange('std_dev', e.target.value)}
                    className="w-full"
                  />
                  <p className="text-xs text-neutral-500 mt-1">Typical: 2.0</p>
                </div>
                <div>
                  <label className="block text-sm font-medium mb-2">Take Profit %</label>
                  <input
                    type="number"
                    min="0.5"
                    max="20"
                    step="0.1"
                    value={formData.take_profit_percent}
                    onChange={(e) => handleChange('take_profit_percent', e.target.value)}
                    className="w-full"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium mb-2">Stop Loss %</label>
                  <input
                    type="number"
                    min="0.5"
                    max="20"
                    step="0.1"
                    value={formData.stop_loss_percent}
                    onChange={(e) => handleChange('stop_loss_percent', e.target.value)}
                    className="w-full"
                  />
                </div>
              </div>
            </div>
          )}

          {formData.strategy === 'ma_crossover' && (
            <div className="card">
              <h2 className="text-xl font-outfit font-semibold mb-4">MA Crossover Parameters</h2>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                <div>
                  <label className="block text-sm font-medium mb-2">Fast MA Period</label>
                  <input
                    type="number"
                    min="3"
                    max="50"
                    value={formData.fast_period || 9}
                    onChange={(e) => handleChange('fast_period', e.target.value)}
                    className="w-full"
                  />
                  <p className="text-xs text-neutral-500 mt-1">Typical: 9</p>
                </div>
                <div>
                  <label className="block text-sm font-medium mb-2">Slow MA Period</label>
                  <input
                    type="number"
                    min="10"
                    max="200"
                    value={formData.slow_period || 21}
                    onChange={(e) => handleChange('slow_period', e.target.value)}
                    className="w-full"
                  />
                  <p className="text-xs text-neutral-500 mt-1">Typical: 21</p>
                </div>
                <div>
                  <label className="block text-sm font-medium mb-2">Take Profit %</label>
                  <input
                    type="number"
                    min="0.5"
                    max="20"
                    step="0.1"
                    value={formData.take_profit_percent}
                    onChange={(e) => handleChange('take_profit_percent', e.target.value)}
                    className="w-full"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium mb-2">Stop Loss %</label>
                  <input
                    type="number"
                    min="0.5"
                    max="20"
                    step="0.1"
                    value={formData.stop_loss_percent}
                    onChange={(e) => handleChange('stop_loss_percent', e.target.value)}
                    className="w-full"
                  />
                </div>
              </div>
            </div>
          )}

          {formData.strategy === 'rsi_scalping' && (
            <div className="card">
              <h2 className="text-xl font-outfit font-semibold mb-4">RSI Scalping Parameters</h2>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                <div>
                  <label className="block text-sm font-medium mb-2" htmlFor="rsi_period">
                    RSI Period
                  </label>
                  <input
                    id="rsi_period"
                    type="number"
                    min="5"
                    max="50"
                    value={formData.rsi_period}
                    onChange={(e) => handleChange('rsi_period', e.target.value)}
                    className="w-full"
                    data-testid="rsi-period-input"
                  />
                  <p className="text-xs text-neutral-500 mt-1">Typical: 14</p>
                </div>

                <div>
                  <label className="block text-sm font-medium mb-2" htmlFor="oversold_threshold">
                    Oversold Threshold
                  </label>
                  <input
                    id="oversold_threshold"
                    type="number"
                    min="10"
                    max="50"
                    value={formData.oversold_threshold}
                    onChange={(e) => handleChange('oversold_threshold', e.target.value)}
                    className="w-full"
                    data-testid="oversold-input"
                  />
                  <p className="text-xs text-neutral-500 mt-1">Entry signal when RSI crosses above this level</p>
                </div>

                <div>
                  <label className="block text-sm font-medium mb-2" htmlFor="overbought_threshold">
                    Overbought Threshold
                  </label>
                  <input
                    id="overbought_threshold"
                    type="number"
                    min="50"
                    max="90"
                    value={formData.overbought_threshold}
                    onChange={(e) => handleChange('overbought_threshold', e.target.value)}
                    className="w-full"
                    data-testid="overbought-input"
                  />
                  <p className="text-xs text-neutral-500 mt-1">Exit signal when RSI reaches this level</p>
                </div>

                <div>
                  <label className="block text-sm font-medium mb-2" htmlFor="take_profit_percent">
                    Take Profit %
                  </label>
                  <input
                    id="take_profit_percent"
                    type="number"
                    min="0.5"
                    max="20"
                    step="0.1"
                    value={formData.take_profit_percent}
                    onChange={(e) => handleChange('take_profit_percent', e.target.value)}
                    className="w-full"
                    data-testid="take-profit-input"
                  />
                  <p className="text-xs text-neutral-500 mt-1">Exit when profit reaches this %</p>
                </div>

                <div>
                  <label className="block text-sm font-medium mb-2" htmlFor="stop_loss_percent">
                    Stop Loss %
                  </label>
                  <input
                    id="stop_loss_percent"
                    type="number"
                    min="0.5"
                    max="20"
                    step="0.1"
                    value={formData.stop_loss_percent}
                    onChange={(e) => handleChange('stop_loss_percent', e.target.value)}
                    className="w-full"
                    data-testid="stop-loss-input"
                  />
                  <p className="text-xs text-neutral-500 mt-1">Exit when loss reaches this %</p>
                </div>
              </div>
            </div>
          )}

          <div className="card bg-background-subtle border-secondary">
            <p className="text-sm text-neutral-400">
              ⚠️ <strong>Risk Disclaimer:</strong> Automated trading involves significant risk.
              Only allocate funds you can afford to lose. Past performance does not guarantee future results.
            </p>
          </div>

          <div className="flex gap-4">
            <button
              type="button"
              onClick={() => navigate('/dashboard')}
              className="btn-secondary"
              data-testid="cancel-btn"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={loading}
              className="btn-primary flex-1"
              data-testid="create-bot-submit-btn"
            >
              {loading ? 'Creating Bot...' : 'Create Bot'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};

export default BotCreate;
