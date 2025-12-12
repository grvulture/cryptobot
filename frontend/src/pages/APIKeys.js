import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import axios from 'axios';
import { toast } from 'sonner';
import Navbar from '@/components/Navbar';
import { Key, Lock, AlertCircle, CheckCircle, ExternalLink } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const APIKeys = () => {
  const navigate = useNavigate();
  const [loading, setLoading] = useState(false);
  const [status, setStatus] = useState({ has_keys: false });
  const [formData, setFormData] = useState({
    api_key: '',
    api_secret: '',
    api_passphrase: ''
  });

  useEffect(() => {
    fetchStatus();
  }, []);

  const fetchStatus = async () => {
    try {
      const response = await axios.get(`${API}/keys/status`);
      setStatus(response.data);
    } catch (error) {
      console.error('Failed to fetch key status:', error);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);

    try {
      await axios.post(`${API}/keys/update`, formData);
      toast.success('API keys saved and validated successfully!');
      setFormData({ api_key: '', api_secret: '', api_passphrase: '' });
      fetchStatus();
      
      setTimeout(() => {
        navigate('/dashboard');
      }, 1500);
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Failed to save API keys');
    } finally {
      setLoading(false);
    }
  };

  const handleRemove = async () => {
    if (!window.confirm('Are you sure you want to remove your API keys? This will stop all active bots.')) {
      return;
    }

    try {
      await axios.delete(`${API}/keys/remove`);
      toast.success('API keys removed successfully');
      fetchStatus();
    } catch (error) {
      toast.error('Failed to remove API keys');
    }
  };

  return (
    <div className="min-h-screen bg-background" data-testid="api-keys-page">
      <Navbar />

      <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <div className="mb-8">
          <h1 className="text-3xl font-outfit font-bold mb-2 flex items-center gap-3" data-testid="api-keys-heading">
            <Key className="text-primary" size={32} />
            KuCoin API Keys
          </h1>
          <p className="text-neutral-400">Securely connect your KuCoin account</p>
        </div>

        {status.has_keys ? (
          <div className="card glow-green mb-6" data-testid="keys-configured-card">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                <CheckCircle className="text-primary" size={24} />
                <div>
                  <h3 className="font-semibold">API Keys Configured</h3>
                  <p className="text-sm text-neutral-400">Your KuCoin API keys are securely stored</p>
                </div>
              </div>
              <button
                onClick={handleRemove}
                className="btn-danger"
                data-testid="remove-keys-btn"
              >
                Remove Keys
              </button>
            </div>
          </div>
        ) : (
          <div className="card border-secondary mb-6" data-testid="keys-not-configured-card">
            <div className="flex items-center gap-3">
              <AlertCircle className="text-secondary" size={24} />
              <div>
                <h3 className="font-semibold">No API Keys Configured</h3>
                <p className="text-sm text-neutral-400">Add your KuCoin API keys to start trading</p>
              </div>
            </div>
          </div>
        )}

        <div className="card mb-6">
          <h2 className="text-xl font-outfit font-semibold mb-4">How to Get KuCoin API Keys</h2>
          <ol className="space-y-3 text-sm text-neutral-300">
            <li className="flex gap-2">
              <span className="text-primary font-bold">1.</span>
              <span>Log in to your KuCoin account</span>
            </li>
            <li className="flex gap-2">
              <span className="text-primary font-bold">2.</span>
              <span>Go to Account &gt; API Management</span>
            </li>
            <li className="flex gap-2">
              <span className="text-primary font-bold">3.</span>
              <span>Create a new API key with <strong>Trading</strong> permissions only (no withdrawal)</span>
            </li>
            <li className="flex gap-2">
              <span className="text-primary font-bold">4.</span>
              <span>Copy the API Key, Secret, and Passphrase</span>
            </li>
            <li className="flex gap-2">
              <span className="text-primary font-bold">5.</span>
              <span>Paste them below and click Save</span>
            </li>
          </ol>
          <a
            href="https://www.kucoin.com/account/api"
            target="_blank"
            rel="noopener noreferrer"
            className="mt-4 inline-flex items-center gap-2 text-primary hover:text-primary-hover transition-colors"
            data-testid="kucoin-api-link"
          >
            Open KuCoin API Management
            <ExternalLink size={16} />
          </a>
        </div>

        <div className="card">
          <h2 className="text-xl font-outfit font-semibold mb-4">Enter API Keys</h2>
          <form onSubmit={handleSubmit} className="space-y-6">
            <div>
              <label className="block text-sm font-medium mb-2" htmlFor="api_key">
                <Key size={16} className="inline mr-2" />
                API Key
              </label>
              <input
                id="api_key"
                type="text"
                value={formData.api_key}
                onChange={(e) => setFormData({ ...formData, api_key: e.target.value })}
                placeholder="Your KuCoin API Key"
                required
                className="w-full font-mono"
                data-testid="api-key-input"
              />
            </div>

            <div>
              <label className="block text-sm font-medium mb-2" htmlFor="api_secret">
                <Lock size={16} className="inline mr-2" />
                API Secret
              </label>
              <input
                id="api_secret"
                type="password"
                value={formData.api_secret}
                onChange={(e) => setFormData({ ...formData, api_secret: e.target.value })}
                placeholder="Your KuCoin API Secret"
                required
                className="w-full font-mono"
                data-testid="api-secret-input"
              />
            </div>

            <div>
              <label className="block text-sm font-medium mb-2" htmlFor="api_passphrase">
                <Lock size={16} className="inline mr-2" />
                API Passphrase
              </label>
              <input
                id="api_passphrase"
                type="password"
                value={formData.api_passphrase}
                onChange={(e) => setFormData({ ...formData, api_passphrase: e.target.value })}
                placeholder="Your KuCoin API Passphrase"
                required
                className="w-full font-mono"
                data-testid="api-passphrase-input"
              />
            </div>

            <div className="bg-background-subtle p-4 rounded border border-neutral-800">
              <div className="flex items-start gap-3">
                <Lock className="text-secondary flex-shrink-0 mt-1" size={20} />
                <div className="text-sm text-neutral-300">
                  <p className="font-semibold mb-1">Security Notice</p>
                  <p>Your API keys are encrypted at rest and never shared. We only request trading permissions, never withdrawal permissions.</p>
                </div>
              </div>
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
                data-testid="save-keys-btn"
              >
                {loading ? 'Validating & Saving...' : 'Save API Keys'}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
};

export default APIKeys;