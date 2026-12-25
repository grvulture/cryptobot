import React, { useState, useEffect } from 'react';
import axios from 'axios';
import { toast } from 'sonner';
import Navbar from '@/components/Navbar';
import { Users, Activity, DollarSign, TrendingUp, ShieldCheck } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const AdminDashboard = () => {
  const [metrics, setMetrics] = useState(null);
  const [users, setUsers] = useState([]);
  const [bots, setBots] = useState([]);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState('overview');

  useEffect(() => {
    fetchData();
  }, []);

  const fetchData = async () => {
    try {
      const [metricsRes, usersRes, botsRes] = await Promise.all([
        axios.get(`${API}/admin/metrics`),
        axios.get(`${API}/admin/users`),
        axios.get(`${API}/admin/bots/all`)
      ]);
      
      setMetrics(metricsRes.data);
      setUsers(usersRes.data);
      setBots(botsRes.data);
    } catch (error) {
      toast.error('Failed to load admin data');
    } finally {
      setLoading(false);
    }
  };

  const handleUpdatePlan = async (email, plan) => {
    try {
      await axios.post(`${API}/admin/users/${email}/plan?plan=${plan}`);
      toast.success('User plan updated');
      fetchData();
    } catch (error) {
      toast.error('Failed to update plan');
    }
  };

  const handleForceStop = async (userEmail, strategy, pair) => {
    try {
      await axios.post(`${API}/admin/bots/${userEmail}/${strategy}/${pair}/force-stop`);
      toast.success('Bot force-stopped');
      fetchData();
    } catch (error) {
      toast.error('Failed to stop bot');
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-background">
        <Navbar />
        <div className="flex items-center justify-center py-20">
          <p className="text-neutral-400">Loading admin dashboard...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-background" data-testid="admin-dashboard">
      <Navbar />

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <div className="mb-8">
          <h1 className="text-3xl font-outfit font-bold mb-2 flex items-center gap-3">
            <ShieldCheck className="text-primary" size={32} />
            Admin Dashboard
          </h1>
          <p className="text-neutral-400">System overview and management</p>
        </div>

        {metrics && (
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-8">
            <div className="card glow-blue">
              <div className="flex items-center justify-between mb-2">
                <span className="text-neutral-400 text-sm">Total Users</span>
                <Users className="text-secondary" size={20} />
              </div>
              <div className="text-2xl font-mono font-bold">{metrics.total_users}</div>
              <div className="text-xs text-neutral-500 mt-2">
                {metrics.recent_signups} new (7 days)
              </div>
            </div>

            <div className="card">
              <div className="flex items-center justify-between mb-2">
                <span className="text-neutral-400 text-sm">Active Bots</span>
                <Activity className="text-primary" size={20} />
              </div>
              <div className="text-2xl font-mono font-bold">{metrics.active_bots}</div>
              <div className="text-xs text-neutral-500 mt-2">
                {metrics.total_bots} total
              </div>
            </div>

            <div className="card">
              <div className="flex items-center justify-between mb-2">
                <span className="text-neutral-400 text-sm">Total Trades</span>
                <TrendingUp className="text-primary" size={20} />
              </div>
              <div className="text-2xl font-mono font-bold">{metrics.total_trades}</div>
            </div>

            <div className="card glow-green">
              <div className="flex items-center justify-between mb-2">
                <span className="text-neutral-400 text-sm">MRR</span>
                <DollarSign className="text-primary" size={20} />
              </div>
              <div className="text-2xl font-mono font-bold profit">${metrics.mrr}</div>
              <div className="text-xs text-neutral-500 mt-2">
                Monthly recurring revenue
              </div>
            </div>
          </div>
        )}

        <div className="card mb-6">
          <div className="flex gap-4 border-b border-neutral-800 pb-4 mb-4">
            <button
              onClick={() => setActiveTab('overview')}
              className={`px-4 py-2 rounded ${activeTab === 'overview' ? 'bg-primary text-background' : 'text-neutral-400 hover:text-neutral-200'}`}
            >
              Overview
            </button>
            <button
              onClick={() => setActiveTab('users')}
              className={`px-4 py-2 rounded ${activeTab === 'users' ? 'bg-primary text-background' : 'text-neutral-400 hover:text-neutral-200'}`}
            >
              Users ({users.length})
            </button>
            <button
              onClick={() => setActiveTab('bots')}
              className={`px-4 py-2 rounded ${activeTab === 'bots' ? 'bg-primary text-background' : 'text-neutral-400 hover:text-neutral-200'}`}
            >
              Bots ({bots.length})
            </button>
          </div>

          {activeTab === 'overview' && metrics && (
            <div className="space-y-4">
              <h3 className="text-lg font-semibold mb-3">Subscription Breakdown</h3>
              <div className="grid grid-cols-6 gap-4">
                <div className="p-4 bg-background-subtle rounded">
                  <div className="text-neutral-400 text-sm">Starter</div>
                  <div className="text-2xl font-mono font-bold">{metrics.user_breakdown.starter ?? metrics.user_breakdown.free ?? 0}</div>
                </div>
                <div className="p-4 bg-background-subtle rounded">
                  <div className="text-neutral-400 text-sm">Entry</div>
                  <div className="text-2xl font-mono font-bold">{metrics.user_breakdown.entry ?? 0}</div>
                </div>
                <div className="p-4 bg-background-subtle rounded">
                  <div className="text-neutral-400 text-sm">Performance-Only</div>
                  <div className="text-2xl font-mono font-bold">{metrics.user_breakdown.performance_only ?? metrics.user_breakdown.performance ?? 0}</div>
                </div>
                <div className="p-4 bg-background-subtle rounded">
                  <div className="text-neutral-400 text-sm">Standard</div>
                  <div className="text-2xl font-mono font-bold">{metrics.user_breakdown.standard ?? 0}</div>
                </div>
                <div className="p-4 bg-background-subtle rounded">
                  <div className="text-neutral-400 text-sm">Professional</div>
                  <div className="text-2xl font-mono font-bold">{metrics.user_breakdown.professional ?? metrics.user_breakdown.pro ?? 0}</div>
                </div>
                <div className="p-4 bg-background-subtle rounded">
                  <div className="text-neutral-400 text-sm">Elite</div>
                  <div className="text-2xl font-mono font-bold">{metrics.user_breakdown.elite ?? 0}</div>
                </div>
              </div>
            </div>
          )}

          {activeTab === 'users' && (
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead>
                  <tr className="text-left text-sm text-neutral-400 border-b border-neutral-800">
                    <th className="pb-3">Email</th>
                    <th className="pb-3">Plan</th>
                    <th className="pb-3">Bots</th>
                    <th className="pb-3">Active</th>
                    <th className="pb-3">Joined</th>
                    <th className="pb-3">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {users.map((user) => (
                    <tr key={user.email} className="border-b border-neutral-800 hover:bg-background-subtle">
                      <td className="py-3 font-mono text-sm">{user.email}</td>
                      <td className="py-3">
                        <span className={`px-2 py-1 rounded text-xs uppercase ${user.subscription_plan === 'professional' ? 'bg-primary text-background' : user.subscription_plan === 'standard' ? 'bg-secondary text-background' : 'bg-neutral-800'}`}> 
                          {user.subscription_plan}
                        </span>
                      </td>
                      <td className="py-3">{user.total_bots}</td>
                      <td className="py-3">{user.active_bots}</td>
                      <td className="py-3 text-sm">{new Date(user.created_at).toLocaleDateString()}</td>
                      <td className="py-3">
                        <select
                          onChange={(e) => handleUpdatePlan(user.email, e.target.value)}
                          className="text-sm px-2 py-1"
                          defaultValue=""
                        >
                          <option value="" disabled>Change Plan</option>
                          <option value="starter">Starter</option>
                          <option value="entry">Entry</option>
                          <option value="performance_only">Performance-Only</option>
                          <option value="standard">Standard</option>
                          <option value="professional">Professional</option>
                          <option value="elite">Elite</option>
                        </select>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {activeTab === 'bots' && (
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead>
                  <tr className="text-left text-sm text-neutral-400 border-b border-neutral-800">
                    <th className="pb-3">User</th>
                    <th className="pb-3">Scanner</th>
                    <th className="pb-3">Strategy</th>
                    <th className="pb-3">Status</th>
                    <th className="pb-3">PnL</th>
                    <th className="pb-3">Trades</th>
                    <th className="pb-3">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {bots.map((bot, idx) => (
                    <tr key={idx} className="border-b border-neutral-800 hover:bg-background-subtle">
                      <td className="py-3 font-mono text-xs">{bot.user_email}</td>
                      <td className="py-3">{bot.scanner}</td>
                      <td className="py-3 text-sm">{bot.strategy}</td>
                      <td className="py-3">
                        <span className={`status-badge ${bot.status}`}>{bot.status}</span>
                      </td>
                      <td className="py-3 font-mono">
                        <span className={bot.realized_pnl >= 0 ? 'profit' : 'loss'}>
                          {bot.realized_pnl >= 0 ? '+' : ''}{bot.realized_pnl.toFixed(2)}
                        </span>
                      </td>
                      <td className="py-3">{bot.total_trades}</td>
                      <td className="py-3">
                        {bot.status === 'running' && (
                          <button
                            onClick={() => handleForceStop(bot.user_email, bot.strategy, bot.scanner)}
                            className="text-destructive hover:text-destructive-hover text-sm"
                          >
                            Force Stop
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default AdminDashboard;