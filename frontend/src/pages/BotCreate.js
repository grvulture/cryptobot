import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import axios from 'axios';
import { toast } from 'sonner';
import Navbar from '@/components/Navbar';
import { useAuth } from '@/context/AuthContext';
import { Bot, Settings, DollarSign } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const BotCreate = () => {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [loading, setLoading] = useState(false);
  const [formData, setFormData] = useState({
    strategy: 'rsi_scalping',
    scanner: 'top_volume',
    allocation_amount: 50,
    timeframe: '5m',
    rsi_period: 14,
    oversold_threshold: 30,
    overbought_threshold: 70,
    take_profit_percent: 2,
    stop_loss_percent: 1.5
  });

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
    { value: '24h', label: '24 hours' },
  ];

  const getAvailableStrategies = () => {
    const strategies = {
      free: [{ value: 'rsi_scalping', label: 'RSI Scalping' }],
      standard: [
        { value: 'rsi_scalping', label: 'RSI Scalping' },
        { value: 'grid_trading', label: 'Grid Trading' }
      ],
      pro: [
        { value: 'rsi_scalping', label: 'RSI Scalping' },
        { value: 'grid_trading', label: 'Grid Trading' },
        { value: 'bollinger_bands', label: 'Bollinger Bands' }
      ],
      elite: [
        { value: 'rsi_scalping', label: 'RSI Scalping' },
        { value: 'grid_trading', label: 'Grid Trading' },
        { value: 'bollinger_bands', label: 'Bollinger Bands' },
        { value: 'ma_crossover', label: 'MA Crossover' },
        { value: 'breakout_momentum', label: 'Breakout Momentum' }
      ]
    };
    return strategies[user?.subscription_plan] || strategies.free;
  };

  const getAvailableScanners = () => {
    const scanners = {
      free: [{ value: 'top_volume', label: 'Top-10 Volume' }],
      standard: [
        { value: 'top_volume', label: 'Top-10 Volume' },
        { value: 'top_movers', label: 'Top-10 Movers' }
      ],
      pro: [
        { value: 'top_volume', label: 'Top-10 Volume' },
        { value: 'top_movers', label: 'Top-10 Movers' },
        { value: 'new_listings', label: 'New Listings' }
      ],
      elite: [
        { value: 'top_volume', label: 'Top-10 Volume' },
        { value: 'top_movers', label: 'Top-10 Movers' },
        { value: 'new_listings', label: 'New Listings' },
        { value: 'breakout_watch', label: 'Breakout Watchlist' }
      ]
    };
    return scanners[user?.subscription_plan] || scanners.free;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);

    try {
      let params = { timeframe: formData.timeframe };
      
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
          lower_price: parseFloat(formData.lower_price),
          upper_price: parseFloat(formData.upper_price),
          grid_levels: parseInt(formData.grid_levels || 10)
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
      toast.error(error.response?.data?.detail || 'Failed to create bot');
    } finally {
      setLoading(false);
    }
  };

  const handleChange = (field, value) => {
    setFormData(prev => ({ ...prev, [field]: value }));
  };

  const availableStrategies = getAvailableStrategies();
  const availableScanners = getAvailableScanners();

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
                  {availableStrategies.map(s => (
                    <option key={s.value} value={s.value}>{s.label}</option>
                  ))}
                </select>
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
                  className="w-full"
                  data-testid="trading-pair-select"
                >
                  {availableScanners.map(s => (
                    <option key={s.value} value={s.value}>{s.label}</option>
                  ))}
                </select>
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
              </div>
            </div>
          </div>

          {formData.strategy === 'grid_trading' && (
            <div className="card">
              <h2 className="text-xl font-outfit font-semibold mb-4">Grid Trading Parameters</h2>
              
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                <div>
                  <label className="block text-sm font-medium mb-2">Lower Price Bound (USDT)</label>
                  <input
                    type="number"
                    step="0.01"
                    value={formData.lower_price || ''}
                    onChange={(e) => handleChange('lower_price', e.target.value)}
                    className="w-full"
                    placeholder="e.g., 25000"
                  />
                  <p className="text-xs text-neutral-500 mt-1">Minimum price for grid</p>
                </div>
                <div>
                  <label className="block text-sm font-medium mb-2">Upper Price Bound (USDT)</label>
                  <input
                    type="number"
                    step="0.01"
                    value={formData.upper_price || ''}
                    onChange={(e) => handleChange('upper_price', e.target.value)}
                    className="w-full"
                    placeholder="e.g., 35000"
                  />
                  <p className="text-xs text-neutral-500 mt-1">Maximum price for grid</p>
                </div>
                <div>
                  <label className="block text-sm font-medium mb-2">Number of Grid Levels</label>
                  <input
                    type="number"
                    min="5"
                    max="50"
                    value={formData.grid_levels || 10}
                    onChange={(e) => handleChange('grid_levels', e.target.value)}
                    className="w-full"
                  />
                  <p className="text-xs text-neutral-500 mt-1">More levels = smaller profit per trade</p>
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