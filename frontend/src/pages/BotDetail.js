import React, { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import axios from 'axios';
import { toast } from 'sonner';
import Navbar from '@/components/Navbar';
import PnLChart from '@/components/PnLChart';
import { ArrowLeft, Play, Square, TrendingUp, Activity } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const BotDetail = () => {
  const { strategy, pair } = useParams();
  const navigate = useNavigate();
  const [bot, setBot] = useState(null);
  const [logs, setLogs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [pnlData, setPnlData] = useState([]);

  useEffect(() => {
    fetchBotDetails();
    fetchLogs();
    generatePnLData();
  }, [strategy, pair]);
  
  const generatePnLData = () => {
    const data = [];
    let cumulative = 0;
    for (let i = 0; i < 10; i++) {
      cumulative += (Math.random() - 0.4) * 5;
      data.push({
        time: `T${i + 1}`,
        pnl: cumulative
      });
    }
    setPnlData(data);
  };

  const fetchBotDetails = async () => {
    try {
      const response = await axios.get(`${API}/bots/${strategy}/${pair}`);
      setBot(response.data);
    } catch (error) {
      toast.error('Failed to fetch bot details');
    } finally {
      setLoading(false);
    }
  };

  const fetchLogs = async () => {
    try {
      const response = await axios.get(`${API}/bots/${strategy}/${pair}/logs`);
      setLogs(response.data);
    } catch (error) {
      console.error('Failed to fetch logs:', error);
    }
  };

  const handleStart = async () => {
    try {
      await axios.post(`${API}/bots/${strategy}/${pair}/start`);
      toast.success('Bot started successfully');
      fetchBotDetails();
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Failed to start bot');
    }
  };

  const handleStop = async () => {
    try {
      await axios.post(`${API}/bots/${strategy}/${pair}/stop`);
      toast.success('Bot stopped successfully');
      fetchBotDetails();
    } catch (error) {
      toast.error('Failed to stop bot');
    }
  };

  const handleDeleteBot = async (strategy, scanner) => {
    const confirmed = window.confirm(
      'Are you sure you want to delete this bot? This action cannot be undone.'
    );
    if (!confirmed) return;

    try {
      await axios.delete(`${API}/bots/${strategy}/${scanner}`);
      toast.success('Bot deleted successfully');
      // Refresh bots list from the server so stats stay in sync
      fetchBots();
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
    return <span className={statusMap[status]?.class || statusMap.idle.class}>{statusMap[status]?.text || 'Idle'}</span>;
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
              {bot.trading_pair}
            </h1>
            <div className="flex items-center gap-3">
              {getStatusBadge(bot.status)}
              <span className="text-neutral-400">
                {bot.strategy.replace('_', ' ').toUpperCase()}
              </span>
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
              onClick={() => handleDeleteBot(bot.strategy, bot.scanner)}
              className="btn-secondary btn-warning"
              data-testid={`delete-bot-${bot.strategy}-${bot.scanner}`}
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
          <PnLChart data={pnlData} />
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
              <div className="space-y-3 text-sm">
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

        <div className="mt-8 card">
          <h2 className="text-xl font-outfit font-semibold mb-4" data-testid="trade-logs-heading">Trade Logs</h2>
          <div className="space-y-2 max-h-96 overflow-y-auto">
            {logs.length === 0 ? (
              <p className="text-neutral-400 text-center py-8" data-testid="no-logs-message">No trade logs yet</p>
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
                    {log.action !== 'hold' && (
                      <span className={`text-xs font-semibold uppercase ${log.side === 'buy' ? 'text-primary' : 'text-destructive'}`}>
                        {log.side}
                      </span>
                    )}
                  </div>
                  <p className="text-sm text-neutral-300">{log.message}</p>
                  {log.pnl !== null && log.pnl !== undefined && (
                    <div className="mt-1">
                      <span className="text-xs text-neutral-500">PnL: </span>
                      <span className={`text-xs font-mono font-semibold ${log.pnl >= 0 ? 'profit' : 'loss'}`}>
                        {log.pnl >= 0 ? '+' : ''}{log.pnl.toFixed(2)} USDT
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