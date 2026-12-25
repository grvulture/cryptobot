import React, { useState, useEffect, useMemo } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import axios from 'axios';
import { toast } from 'sonner';
import Navbar from '@/components/Navbar';
import { useAuth } from '@/context/AuthContext';
import PnLChart from '@/components/PnLChart';
import { ArrowLeft, Play, Square, TrendingUp, Activity } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const BotDetail = () => {
  const { user } = useAuth();
  const params = useParams();

  // Primary route: /bots/:botId
  const botId = params.botId;

  // Support BOTH param names:
  // - legacy route: /bots/:strategy/:pair
  // - correct scanner route: /bots/:strategy/:scanner
  const strategy = params.strategy;
  const scanner = params.scanner || params.pair;

  const SCANNER_LABELS = {
    range_bound_low_trend: 'Range-Bound / Low-Trend',
    volatility_contraction: 'Volatility Contraction',
    top_volume: 'Top-10 Volume',
    top_movers: 'Top-10 Movers',
    breakout_watch: 'Breakout Watchlist',
    event_detection: 'Event Detection',
    auto: 'Auto'
  };

  const navigate = useNavigate();
  const [bot, setBot] = useState(null);
  const [logs, setLogs] = useState([]);
  const [trades, setTrades] = useState([]);
  const [loading, setLoading] = useState(true);

  // Real chart data derived from logs.pnl (if available)
  const pnlData = useMemo(() => {
    if (!Array.isArray(logs) || logs.length === 0) return [];

    // Sort oldest -> newest for a cumulative curve
    const sorted = [...logs].sort((a, b) => new Date(a.timestamp) - new Date(b.timestamp));

    let cumulative = 0;
    const data = [];

    for (const log of sorted) {
      // We only add points when pnl exists (typically on SELL/close)
      if (log.pnl !== null && log.pnl !== undefined) {
        const pnlNum = Number(log.pnl);
        if (!Number.isNaN(pnlNum)) cumulative += pnlNum;

        data.push({
          time: new Date(log.timestamp).toLocaleTimeString(),
          pnl: cumulative
        });
      }
    }

    return data;
  }, [logs]);

  useEffect(() => {
    let isMounted = true;

    const load = async () => {
      await Promise.all([fetchBotDetails(isMounted), fetchLogs(isMounted), fetchTrades(isMounted)]);
    };

    load();

    // Poll so the user sees status/log changes without refreshing
    const interval = setInterval(() => {
      load();
    }, 10000);

    return () => {
      isMounted = false;
      clearInterval(interval);
    };
  }, [botId, strategy, scanner]);

  const fetchBotDetails = async (isMounted = true) => {
    try {
      const url = botId ? `${API}/bots/id/${botId}` : `${API}/bots/${strategy}/${scanner}`;
      const response = await axios.get(url);
      if (isMounted) setBot(response.data);
    } catch (error) {
      toast.error('Failed to fetch bot details');
    } finally {
      if (isMounted) setLoading(false);
    }
  };

  const fetchLogs = async (isMounted = true) => {
    try {
      const url = botId
        ? `${API}/bots/id/${botId}/logs`
        : `${API}/bots/${strategy}/${scanner}/logs`;
      const response = await axios.get(url);
      if (isMounted) {
        const arr = Array.isArray(response.data) ? response.data : [];
        // Defensive sorting: always show newest-first even if backend or Mongo type-mixing
        // causes inconsistent ordering.
        const sorted = [...arr].sort((a, b) => {
          const ta = new Date(a.timestamp).getTime();
          const tb = new Date(b.timestamp).getTime();
          return (Number.isFinite(tb) ? tb : 0) - (Number.isFinite(ta) ? ta : 0);
        });
        setLogs(sorted);
      }
    } catch (error) {
      // Don’t toast on polling errors (would spam)
      console.error('Failed to fetch logs:', error);
    }
  };

  const fetchTrades = async (isMounted = true) => {
    try {
      const url = botId
        ? `${API}/bots/id/${botId}/trades`
        : `${API}/bots/${strategy}/${scanner}/trades`;
      const response = await axios.get(url);
      if (isMounted) setTrades(Array.isArray(response.data) ? response.data : []);
    } catch (error) {
      console.error('Failed to fetch trades:', error);
    }
  };

  const handleStart = async () => {
    if (user?.commission_blocked) {
      toast.error('Commission invoice overdue. Bots are paused until payment is completed.');
      return;
    }
    try {
      const url = botId
        ? `${API}/bots/id/${botId}/start`
        : `${API}/bots/${strategy}/${scanner}/start`;
      await axios.post(url);
      toast.success('Bot started successfully');
      await Promise.all([fetchBotDetails(), fetchLogs(), fetchTrades()]);
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Failed to start bot');
    }
  };

  const handleStop = async () => {
    if (user?.commission_blocked) {
      toast.error('Commission invoice overdue. Bots are paused until payment is completed.');
      return;
    }
    try {
      const url = botId
        ? `${API}/bots/id/${botId}/stop`
        : `${API}/bots/${strategy}/${scanner}/stop`;
      await axios.post(url);
      toast.success('Bot stopped successfully');
      await Promise.all([fetchBotDetails(), fetchLogs(), fetchTrades()]);
    } catch (error) {
      toast.error('Failed to stop bot');
    }
  };

  const handleDeleteBot = async () => {
    const confirmed = window.confirm('Are you sure you want to delete this bot? This action cannot be undone.');
    if (!confirmed) return;

    try {
      const url = botId
        ? `${API}/bots/id/${botId}`
        : `${API}/bots/${strategy}/${scanner}`;
      await axios.delete(url);
      toast.success('Bot deleted successfully');
      navigate('/dashboard'); // fetchBots() does not exist in this component
    } catch (error) {
      toast.error(error?.response?.data?.detail || 'Failed to delete bot');
    }
  };

  const getStatusBadge = (status) => {
    const statusMap = {
      running: { class: 'status-badge running', text: 'Running' },
      stopped: { class: 'status-badge stopped', text: 'Stopped' },
      idle: { class: 'status-badge idle', text: 'Idle' },
      error: { class: 'status-badge error', text: 'Error' }
    };
    return (
      <span className={statusMap[status]?.class || statusMap.idle.class}>
        {statusMap[status]?.text || 'Idle'}
      </span>
    );
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-background">
        <Navbar />
        <div className="flex items-center justify-center py-20">
          <p className="text-neutral-400">Loading...</p>
        </div>
      </div>
    );
  }

  if (!bot) {
    return (
      <div className="min-h-screen bg-background">
        <Navbar />
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
          <p className="text-neutral-400">Bot not found</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-background" data-testid="bot-detail-page">
      <Navbar />

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <button
          onClick={() => navigate('/dashboard')}
          className="flex items-center gap-2 text-neutral-400 hover:text-primary mb-6 transition-colors"
          data-testid="back-to-dashboard-btn"
        >
          <ArrowLeft size={20} />
          Back to Dashboard
        </button>

        <div className="flex justify-between items-start mb-8">
          <div>
            <h1 className="text-3xl font-outfit font-bold mb-2" data-testid="bot-detail-heading">
              {bot.trading_pair || 'Scanning…'}
            </h1>
            <div className="flex items-center gap-3">
              {getStatusBadge(bot.status)}
              <span className="text-neutral-400">{bot.strategy.replace('_', ' ').toUpperCase()}</span>
              {bot.scanner && (
                <span className="text-neutral-500">• {SCANNER_LABELS[bot.scanner].toUpperCase()}</span>
              )}
              {bot?.params?.risk_profile && (
                <span className="text-neutral-500">• {String(bot.params.risk_profile).toUpperCase()} RISK</span>
              )}
            </div>
          </div>

          <div className="flex gap-3">
            {bot.status === 'running' ? (
              <button onClick={handleStop} className="btn-danger flex items-center gap-2" data-testid="stop-bot-btn">
                <Square size={18} />
                Stop Bot
              </button>
            ) : (
              <button onClick={handleStart} className="btn-primary flex items-center gap-2" data-testid="start-bot-btn">
                <Play size={18} />
                Start Bot
              </button>
            )}

            <button
              onClick={handleDeleteBot}
              className="btn-secondary btn-warning"
              data-testid={`delete-bot-${bot.id || botId || bot.strategy}`}
            >
              Delete Bot
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-8">
          <div className="card" data-testid="bot-stat-pnl">
            <div className="text-sm text-neutral-400 mb-1">Realized PnL</div>
            <div className={`text-2xl font-mono font-bold ${bot.realized_pnl >= 0 ? 'profit' : 'loss'}`}>
              {bot.realized_pnl >= 0 ? '+' : ''}{bot.realized_pnl.toFixed(2)} USDT
            </div>
          </div>

          <div className="card" data-testid="bot-stat-trades">
            <div className="text-sm text-neutral-400 mb-1">Total Trades</div>
            <div className="text-2xl font-mono font-bold">{bot.total_trades}</div>
          </div>

          <div className="card" data-testid="bot-stat-wins">
            <div className="text-sm text-neutral-400 mb-1">Winning Trades</div>
            <div className="text-2xl font-mono font-bold text-primary">{bot.winning_trades}</div>
          </div>

          <div className="card" data-testid="bot-stat-winrate">
            <div className="text-sm text-neutral-400 mb-1">Win Rate</div>
            <div className="text-2xl font-mono font-bold">
              {bot.total_trades > 0 ? ((bot.winning_trades / bot.total_trades) * 100).toFixed(1) : 0}%
            </div>
          </div>
        </div>

        <div className="card mb-6">
          <h2 className="text-xl font-outfit font-semibold mb-4 flex items-center gap-2">
            <TrendingUp size={20} className="text-primary" />
            Performance Chart
          </h2>

          {pnlData.length > 0 ? (
            <PnLChart data={pnlData} />
          ) : (
            <p className="text-neutral-400 text-center py-8">
              No realized PnL points yet. This chart will populate after closed trades.
            </p>
          )}
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="card">
            <h2 className="text-xl font-outfit font-semibold mb-4 flex items-center gap-2">
              <Activity size={20} className="text-primary" />
              Configuration
            </h2>

            <div className="space-y-3 text-sm">
              <div className="flex justify-between">
                <span className="text-neutral-400">Allocation:</span>
                <span className="font-mono">{bot.allocation_amount} USDT</span>
              </div>

              <div className="flex justify-between">
                <span className="text-neutral-400">Timeframe:</span>
                <span className="font-mono">{bot.params.timeframe}</span>
              </div>

              {bot.params.rsi_period && (
                <>
                  <div className="flex justify-between">
                    <span className="text-neutral-400">RSI Period:</span>
                    <span className="font-mono">{bot.params.rsi_period}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-neutral-400">Oversold:</span>
                    <span className="font-mono">{bot.params.oversold_threshold}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-neutral-400">Overbought:</span>
                    <span className="font-mono">{bot.params.overbought_threshold}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-neutral-400">Take Profit:</span>
                    <span className="font-mono profit">{bot.params.take_profit_percent}%</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-neutral-400">Stop Loss:</span>
                    <span className="font-mono loss">{bot.params.stop_loss_percent}%</span>
                  </div>
                </>
              )}

              <div className="flex justify-between">
                <span className="text-neutral-400">Created:</span>
                <span className="font-mono">{new Date(bot.created_at).toLocaleString()}</span>
              </div>
            </div>
          </div>

          {bot.current_position && (
            <div className="card glow-green border-primary">
              <h2 className="text-xl font-outfit font-semibold mb-4 flex items-center gap-2">
                <TrendingUp size={20} className="text-primary" />
                Current Position
              </h2>

              <div className="space-y-4 text-sm">
                <div className="flex justify-between">
                  <span className="text-neutral-400">Pair:</span>
                  <span className="font-mono">{bot.current_position.symbol}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-neutral-400">Entry Price:</span>
                  <span className="font-mono">{bot.current_position.entry_price} USDT</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-neutral-400">Quantity:</span>
                  <span className="font-mono">{bot.current_position.quantity?.toFixed(8)}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-neutral-400">Entry Time:</span>
                  <span className="font-mono">{new Date(bot.current_position.entry_time).toLocaleString()}</span>
                </div>
              </div>
            </div>
          )}
        </div>

        {trades.length > 0 && (
          <div className="mt-8 card">
            <h2 className="text-xl font-outfit font-semibold mb-4">
              Trade Ledger
            </h2>
            <div className="overflow-x-auto">
              <table className="min-w-full text-sm">
                <thead>
                  <tr className="text-left text-neutral-400">
                    <th className="py-2 pr-4">Time</th>
                    <th className="py-2 pr-4">Side</th>
                    <th className="py-2 pr-4">Status</th>
                    <th className="py-2 pr-4">Avg Price</th>
                    <th className="py-2 pr-4">Filled Size</th>
                    <th className="py-2 pr-4">Fee</th>
                    <th className="py-2 pr-4">PnL</th>
                    <th className="py-2 pr-4">Order</th>
                  </tr>
                </thead>
                <tbody>
                  {trades.slice(0, 50).map((t, idx) => {
                    const time = t.created_at ? new Date(t.created_at).toLocaleString() : '';
                    const pnl = t.pnl !== null && t.pnl !== undefined ? Number(t.pnl) : null;
                    return (
                      <tr key={idx} className="border-t border-white/10">
                        <td className="py-2 pr-4 whitespace-nowrap">{time}</td>
                        <td className="py-2 pr-4 whitespace-nowrap capitalize">{t.side}</td>
                        <td className="py-2 pr-4 whitespace-nowrap">{t.status}</td>
                        <td className="py-2 pr-4 whitespace-nowrap">{t.avg_fill_price?.toFixed ? t.avg_fill_price.toFixed(6) : t.avg_fill_price}</td>
                        <td className="py-2 pr-4 whitespace-nowrap">{t.filled_size}</td>
                        <td className="py-2 pr-4 whitespace-nowrap">{t.fee_paid}</td>
                        <td className="py-2 pr-4 whitespace-nowrap">{pnl === null || Number.isNaN(pnl) ? '-' : pnl.toFixed(4)}</td>
                        <td className="py-2 pr-4 whitespace-nowrap font-mono">{(t.order_id || '').slice(0, 10)}{t.order_id && t.order_id.length > 10 ? '…' : ''}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Live runtime status (not persisted to Activity Logs) */}
        {bot?.runtime_status?.message && (
          <div className="mt-8 card">
            <h2 className="text-xl font-outfit font-semibold mb-4">
              Live Status
            </h2>

            <div className="space-y-2 text-sm">
              <div className="flex justify-between">
                <span className="text-neutral-400">Updated:</span>
                <span className="font-mono text-neutral-300">
                  {bot.runtime_status.timestamp
                    ? new Date(bot.runtime_status.timestamp).toLocaleString()
                    : '-'}
                </span>
              </div>

              <div className="flex justify-between">
                <span className="text-neutral-400">Stage:</span>
                <span className="font-mono text-neutral-300">{bot.runtime_status.stage || '-'}</span>
              </div>

              {bot.runtime_status.bot_pair && (
                <div className="flex justify-between">
                  <span className="text-neutral-400">Pair:</span>
                  <span className="font-mono text-neutral-300">{bot.runtime_status.bot_pair}</span>
                </div>
              )}

              <div className="mt-3 p-3 bg-background-subtle rounded border border-neutral-800">
                <p className="text-neutral-200">{bot.runtime_status.message}</p>
              </div>
            </div>
          </div>
        )}

        <div className="mt-8 card">
          <h2 className="text-xl font-outfit font-semibold mb-4" data-testid="trade-logs-heading">
            Activity Logs
          </h2>

          <div className="space-y-2 max-h-96 overflow-y-auto">
            {logs.length === 0 ? (
              <p className="text-neutral-400 text-center py-8" data-testid="no-logs-message">
                No activity yet.
              </p>
            ) : (
              logs.map((log, index) => (
                <div
                  key={index}
                  className="p-3 bg-background-subtle rounded border border-neutral-800 hover:border-neutral-700 transition-colors"
                  data-testid={`log-entry-${index}`}
                >
                  <div className="flex justify-between items-start mb-1">
                    <span className="font-mono text-xs text-neutral-500">
                      {new Date(log.timestamp).toLocaleString()}
                    </span>

                    {log.action && log.action !== 'hold' && (
                      <span
                        className={`text-xs font-semibold uppercase ${
                          log.side === 'buy' ? 'text-primary' : log.side === 'sell' ? 'text-destructive' : 'text-neutral-400'
                        }`}
                      >
                        {log.side || log.action}
                      </span>
                    )}
                  </div>

                  <p className="text-sm text-neutral-300">{log.message}</p>

                  {log.bot_pair && (
                    <p className="text-xs text-neutral-500 mt-1">
                      Pair: <span className="font-mono">{log.bot_pair}</span>
                    </p>
                  )}

                  {log.pnl !== null && log.pnl !== undefined && (
                    <div className="mt-1">
                      <span className="text-xs text-neutral-500">PnL: </span>
                      <span className={`text-xs font-mono font-semibold ${log.pnl >= 0 ? 'profit' : 'loss'}`}>
                        {log.pnl >= 0 ? '+' : ''}{Number(log.pnl).toFixed(2)} USDT
                      </span>
                    </div>
                  )}
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export default BotDetail;
