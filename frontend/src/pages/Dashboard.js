import React, { useState, useEffect, useRef } from 'react';
import { Link } from 'react-router-dom';
import axios from 'axios';
import { toast } from 'sonner';
import Navbar from '@/components/Navbar';
import { useAuth } from '@/context/AuthContext';
import { Plus, TrendingUp, Activity, DollarSign, Play, Square, AlertCircle, ExternalLink } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const openBillingPortal = async () => {
  try {
    const response = await axios.post(
      `${API}/subscription/create-billing-portal-session`,
      { return_url: `${window.location.origin}/dashboard` },
      { withCredentials: true }
    );
    const url = response?.data?.url;
    if (!url) throw new Error('Billing portal URL not returned.');
    window.open(url, '_blank', 'noopener,noreferrer');
  } catch (err) {
    console.error(err);
    toast.error(err?.response?.data?.detail || 'Failed to open billing portal.');
  }
};


const InsufficientFundsBadge = () => {
  const [open, setOpen] = useState(false);
  const containerRef = useRef(null);

  const toggle = () => setOpen((prev) => !prev);

  // Close on outside click
  useEffect(() => {
    const handleClick = (e) => {
      if (!containerRef.current) return;

      // If click is outside the component, close it
      if (!containerRef.current.contains(e.target)) {
        setOpen(false);
      }
    };

    document.addEventListener("mousedown", handleClick);
    return () => {
      document.removeEventListener("mousedown", handleClick);
    };
  }, []);

  return (
    <div ref={containerRef} className="relative inline-flex">
      <button
        type="button"
        onClick={toggle}
        className={`
          inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium
          bg-amber-500/10 text-amber-400 border border-amber-500/40
          cursor-help transition
          hover:bg-amber-500/20 hover:border-amber-400 hover:text-amber-100
          hover:scale-105
        `}
        title="Click for more info"
      >
        ⚠️ Insufficient funds
      </button>

      {open && (
        <div
          onClick={() => setOpen(false)} // Click tooltip → close
          className={`
            absolute left-0 mt-2 w-72 rounded-lg bg-slate-900
            border border-amber-500/60 shadow-lg shadow-amber-500/20
            p-3 text-xs text-amber-50 z-20 animate-fade-in-up
            cursor-pointer
          `}
        >
          <div className="font-semibold mb-1 flex items-center gap-1.5">
            <span>⚠️ Insufficient funds</span>
          </div>

          <p className="mb-1">
            This bot&apos;s allocation is higher than the available USDT in your
            KuCoin <span className="font-semibold">Trading Account</span>.
          </p>

          <p className="mb-1">
            To fix this, move funds to your KuCoin{" "}
            <span className="font-semibold">Trading Account</span> so the bot
            has enough balance to trade.
          </p>

          <p className="text-amber-300/80">
            Funds in <span className="font-semibold">Main Account</span> or{" "}
            <span className="font-semibold">Trading Bot Account</span> are not
            used by Crybo bots.
          </p>
        </div>
      )}
    </div>
  );
};

const Dashboard = () => {
  const { user } = useAuth();
  const [bots, setBots] = useState([]);
  const [loading, setLoading] = useState(true);
  const [hasApiKeys, setHasApiKeys] = useState(!!user?.has_api_keys);
  const [stats, setStats] = useState({
    totalPnL: 0,
    activeBots: 0,
    totalTrades: 0,
    winRate: 0
  });

  const SCANNER_LABELS = {
    range_bound_low_trend: 'Range-Bound / Low-Trend',
    volatility_contraction: 'Volatility Contraction',
    top_volume: 'Top-10 Volume',
    top_movers: 'Top-10 Movers',
    breakout_watch: 'Breakout Watchlist',
    event_detection: 'Event Detection',
    auto: 'Auto'
  };

  useEffect(() => {
    fetchBots();
    fetchApiKeysStatus();
  }, []);

  useEffect(() => {
    setHasApiKeys(!!user?.has_api_keys);
  }, [user]);

  const fetchBots = async () => {
    try {
      const response = await axios.get(`${API}/bots/list`);
      setBots(response.data);
      calculateStats(response.data);
    } catch (error) {
      toast.error('Failed to fetch bots');
    } finally {
      setLoading(false);
    }
  };

  const fetchApiKeysStatus = async () => {
    try {
      const response = await axios.get(`${API}/keys/status`);
      setHasApiKeys(!!response.data?.has_keys);
    } catch (error) {
      console.error('Failed to fetch API keys status:', error);
    }
  };

  const calculateStats = (botsData) => {
    const totalPnL = botsData.reduce((sum, bot) => sum + bot.realized_pnl, 0);
    const activeBots = botsData.filter(bot => bot.status === 'running').length;
    const totalTrades = botsData.reduce((sum, bot) => sum + bot.total_trades, 0);
    const totalWins = botsData.reduce((sum, bot) => sum + bot.winning_trades, 0);
    const winRate = totalTrades > 0 ? (totalWins / totalTrades) * 100 : 0;

    setStats({ totalPnL, activeBots, totalTrades, winRate });
  };

  const handleStartBot = async (bot) => {
    try {
      const url = bot?.id
        ? `${API}/bots/id/${bot.id}/start`
        : `${API}/bots/${bot.strategy}/${bot.scanner}/start`;
      await axios.post(url);
      toast.success('Bot started successfully');
      fetchBots();
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Failed to start bot');
    }
  };

  const handleStopBot = async (bot) => {
    try {
      const url = bot?.id
        ? `${API}/bots/id/${bot.id}/stop`
        : `${API}/bots/${bot.strategy}/${bot.scanner}/stop`;
      await axios.post(url);
      toast.success('Bot stopped successfully');
      fetchBots();
    } catch (error) {
      toast.error('Failed to stop bot');
    }
  };

  const handleDeleteBot = async (bot) => {
    const confirmed = window.confirm(
      'Are you sure you want to delete this bot? This action cannot be undone.'
    );
    if (!confirmed) return;

    try {
      const url = bot?.id
        ? `${API}/bots/id/${bot.id}`
        : `${API}/bots/${bot.strategy}/${bot.scanner}`;
      await axios.delete(url);
      toast.success('Bot deleted successfully');
      // Refresh bots list from the server so stats stay in sync
      fetchBots();
    } catch (error) {
      toast.error(error?.response?.data?.detail || 'Failed to delete bot');
    }
  };

  const getStatusBadge = (status) => {
    const statusMap = {
      running: { class: 'status-badge running', text: 'Running', dot: 'pulse-dot running' },
      stopped: { class: 'status-badge stopped', text: 'Stopped', dot: '' },
      idle: { class: 'status-badge idle', text: 'Idle', dot: '' },
      error: { class: 'status-badge error', text: 'Error', dot: 'pulse-dot error' }
    };
    const statusInfo = statusMap[status] || statusMap.idle;
    
    return (
      <span className={statusInfo.class}>
        {statusInfo.dot && <span className={statusInfo.dot}></span>}
        {statusInfo.text}
      </span>
    );
  };

  const getPlanLimits = () => {
    const limits = {
      starter: { maxBots: 1, strategies: 'RSI Scalping' },
      entry: { maxBots: 2, strategies: 'RSI Scalping, MA Crossover' },
      performance_only: { maxBots: 2, strategies: 'RSI (conservative), MA Crossover, Breakout Momentum' },
      standard: { maxBots: 3, strategies: 'RSI Scalping, Smart Grid (Auto)' },
      professional: { maxBots: 10, strategies: 'RSI Scalping, Smart Grid (Auto), Bollinger Bands' },
      elite: { maxBots: 50, strategies: 'All Strategies' }
    };
    // Backwards compatibility for older stored values.
    const plan = (user?.subscription_plan || 'starter').toLowerCase();
    const normalized = plan === 'free' ? 'starter' : plan;
    return limits[normalized] || limits.starter;
  };

  const limits = getPlanLimits();

  return (
    <div className="min-h-screen bg-background" data-testid="dashboard-page">
      <Navbar />

      {user?.commission_due > 0 && (
        <div className="max-w-5xl mx-auto px-4 mt-4">
          <div className={`rounded-xl border p-4 ${user?.commission_blocked ? 'border-red-500/40 bg-red-500/10' : 'border-amber-500/40 bg-amber-500/10'}`}>
            <div className="flex items-start gap-3">
              <AlertCircle className="w-5 h-5 mt-0.5" />
              <div className="text-sm">
                <div className="font-semibold">
                  {user?.commission_blocked ? 'Commission invoice overdue' : 'Commission invoice pending'}
                </div>
                <div className="opacity-90">
                  Amount due: ${Number(user.commission_due).toFixed(2)}
                  {user?.commission_invoice_due_at ? ` • Due: ${new Date(user.commission_invoice_due_at).toLocaleDateString()}` : ''}
                </div>
                <div className="opacity-80 mt-1">
                  {user?.commission_blocked
                    ? 'Bots are paused until payment is completed.'
                    : 'You have a 7-day grace period. After the due date, bots will be paused until payment.'}
                </div>
                <button
                  type="button"
                  onClick={openBillingPortal}
                  className="mt-3 inline-flex items-center gap-2 px-3 py-1.5 rounded-lg border border-white/10 hover:border-white/20"
                >
                  <ExternalLink className="w-4 h-4" />
                  Open billing portal
                </button>
              </div>
            </div>
          </div>
        </div>
      )}


      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <div className="flex justify-between items-center mb-8">
          <div>
            <h1 className="text-3xl font-outfit font-bold mb-2" data-testid="dashboard-heading">Dashboard</h1>
            <p className="text-neutral-400">Manage your trading bots</p>
          </div>
          {!hasApiKeys ? (
            <Link to="/api-keys" className="btn-primary flex items-center gap-2" data-testid="setup-keys-btn">
              <AlertCircle size={20} />
              Setup API Keys
            </Link>
          ) : (
            <Link to="/bots/create" onClick={(e) => { if (user?.commission_blocked) { e.preventDefault(); toast.error("Commission invoice overdue. Bot actions are paused until payment is completed."); } }} onClick={(e) => { if (user?.commission_blocked) { e.preventDefault(); toast.error("Commission invoice overdue. Bot actions are paused until payment is completed."); } }} className="btn-primary flex items-center gap-2" data-testid="create-bot-btn">
              <Plus size={20} />
              Create Bot
            </Link>
          )}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-8">
          <div className="card" data-testid="stat-card-pnl">
            <div className="flex items-center justify-between mb-2">
              <span className="text-neutral-400 text-sm">Total PnL</span>
              <DollarSign className="text-primary" size={20} />
            </div>
            <div className={`text-2xl font-mono font-bold ${stats.totalPnL >= 0 ? 'profit' : 'loss'}`}>
              {stats.totalPnL >= 0 ? '+' : ''}{stats.totalPnL.toFixed(2)} USDT
            </div>
          </div>

          <div className="card" data-testid="stat-card-active">
            <div className="flex items-center justify-between mb-2">
              <span className="text-neutral-400 text-sm">Active Bots</span>
              <Activity className="text-secondary" size={20} />
            </div>
            <div className="text-2xl font-mono font-bold">
              {stats.activeBots} / {limits.maxBots}
            </div>
          </div>

          <div className="card" data-testid="stat-card-trades">
            <div className="flex items-center justify-between mb-2">
              <span className="text-neutral-400 text-sm">Total Trades</span>
              <TrendingUp className="text-primary" size={20} />
            </div>
            <div className="text-2xl font-mono font-bold">{stats.totalTrades}</div>
          </div>

          <div className="card" data-testid="stat-card-winrate">
            <div className="flex items-center justify-between mb-2">
              <span className="text-neutral-400 text-sm">Win Rate</span>
              <TrendingUp className="text-primary" size={20} />
            </div>
            <div className="text-2xl font-mono font-bold">{stats.winRate.toFixed(1)}%</div>
          </div>
        </div>

        <div className="card" data-testid="subscription-card">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-lg font-semibold mb-1">Current Plan: <span className="text-primary uppercase">{user?.subscription_plan}</span></h3>
              <p className="text-sm text-neutral-400">{limits.strategies} available</p>
            </div>
            <p class="text-sm text-neutral-400">
              <button
                onClick={() => {
                  const p = (user?.subscription_plan || 'starter').toLowerCase();
                  const normalized = (p === 'free') ? 'starter' : p;
                  window.location.href = (normalized === 'starter') ? '/trial-upgrade' : '/change-plan';
                }}
                className="btn-secondary"
                data-testid="upgrade-plan-btn"
              >
                Change Plan
              </button>
              {(() => {
                const p = (user?.subscription_plan || 'starter').toLowerCase();
                const normalized = (p === 'free') ? 'starter' : p;
                return normalized !== 'starter';
              })() && (
                <button
                  onClick={openBillingPortal}
                  className="btn-secondary ml-2 inline-flex items-center gap-2"
                  data-testid="billing-portal-btn"
                  type="button"
                >
                  Manage Billing <ExternalLink size={16} />
                </button>
              )}
              <p class="trial-info">Start a 3‑day free trial</p>
            </p>
          </div>
        </div>

        <div className="mt-8">
          <h2 className="text-2xl font-outfit font-bold mb-4" data-testid="bots-section-heading">Your Bots</h2>
          
          {loading ? (
            <div className="card text-center py-12" data-testid="loading-indicator">
              <p className="text-neutral-400">Loading bots...</p>
            </div>
          ) : bots.length === 0 ? (
            <div className="card text-center py-12" data-testid="no-bots-message">
              <Activity className="text-neutral-600 mx-auto mb-4" size={48} />
              <h3 className="text-xl font-semibold mb-2">No bots yet</h3>
              <p className="text-neutral-400 mb-6">Create your first trading bot to get started</p>
              {user?.has_api_keys ? (
                <Link to="/bots/create" className="btn-primary" data-testid="create-first-bot-btn">
                  Create Your First Bot
                </Link>
              ) : (
                <Link to="/api-keys" className="btn-primary" data-testid="setup-keys-first-btn">
                  Setup API Keys First
                </Link>
              )}
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-4">
              {bots.map((bot) => (
                <div
                  key={bot.id || `${bot.strategy}-${bot.scanner}`}
                  className="card"
                  data-testid={`bot-card-${bot.id || `${bot.strategy}-${bot.scanner}`}`}
                >
                  <div className="flex items-center justify-between">
                    <div className="flex-1">
                      <div className="flex items-center gap-3 mb-2">
                        <h3 className="text-lg font-semibold">
                          {SCANNER_LABELS[bot.scanner] || bot.scanner}
                        </h3>
                        {getStatusBadge(bot.status)}
                        {bot.has_sufficient_funds === false && <InsufficientFundsBadge />}
                      </div>
                      <div className="text-sm text-neutral-400 mb-3">
                        Strategy: <span className="text-neutral-200">{bot.strategy.replace('_', ' ').toUpperCase()}</span> |
                        Risk: <span className="text-neutral-200">{String(bot?.params?.risk_profile || 'balanced').toUpperCase()}</span> |
                        Allocation: <span className="font-mono text-neutral-200">{bot.allocation_amount} USDT</span>
                        {bot.current_position && (
                        <> | Current Trade: <span className="font-mono text-neutral-200">{bot.current_position.symbol}</span></>
                        )}
                      </div>
                      <div className="grid grid-cols-3 gap-4 text-sm">
                        <div>
                          <span className="text-neutral-500">PnL:</span>
                          <span className={`ml-2 font-mono font-semibold ${bot.realized_pnl >= 0 ? 'profit' : 'loss'}`}>
                            {bot.realized_pnl >= 0 ? '+' : ''}{bot.realized_pnl.toFixed(2)} USDT
                          </span>
                        </div>
                        <div>
                          <span className="text-neutral-500">Trades:</span>
                          <span className="ml-2 font-mono">{bot.total_trades}</span>
                        </div>
                        <div>
                          <span className="text-neutral-500">Win Rate:</span>
                          <span className="ml-2 font-mono">
                            {bot.total_trades > 0 ? ((bot.winning_trades / bot.total_trades) * 100).toFixed(1) : 0}%
                          </span>
                        </div>
                      </div>
                    </div>
                    <div className="flex gap-2 ml-4">
                      {bot.status === 'running' ? (
                        <button
                          onClick={() => handleStopBot(bot)}
                          className="btn-danger flex items-center gap-2"
                          data-testid={`stop-bot-${bot.id || `${bot.strategy}-${bot.scanner}`}`}
                        >
                          <Square size={16} />
                          Stop
                        </button>
                      ) : (
                        <button
                          onClick={() => handleStartBot(bot)}
                          className="btn-primary flex items-center gap-2"
                          data-testid={`start-bot-${bot.id || `${bot.strategy}-${bot.scanner}`}`}
                        >
                          <Play size={16} />
                          Start
                        </button>
                      )}
                      <Link
                        to={bot.id ? `/bots/${bot.id}` : `/bots/${bot.strategy}/${bot.scanner}`}
                        className="btn-secondary"
                        data-testid={`view-bot-${bot.id || `${bot.strategy}-${bot.scanner}`}`}
                      >
                        View Details
                      </Link>
                      <button
                        onClick={() => handleDeleteBot(bot)}
                        className="btn-secondary btn-warning"
                        data-testid={`delete-bot-${bot.id || `${bot.strategy}-${bot.scanner}`}`}
                      >
                        Delete Bot
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default Dashboard;