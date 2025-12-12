import React, { useState } from 'react';
import cryboLogo from '@/assets/crybo-favicon.png';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';
import { toast } from 'sonner';
import { Mail, Lock } from 'lucide-react';

const LoginPage = () => {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const { login } = useAuth();
  const navigate = useNavigate();

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);

    try {
      await login(email, password);
      toast.success('Login successful!');
      navigate('/dashboard');
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Login failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-background flex flex-col" data-testid="login-page">
      <header className="navbar">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex justify-between items-center h-16">
            <Link to="/" className="flex items-center gap-2">
              <img src={cryboLogo} alt="Crybo Trader logo" className="h-8 w-8 rounded-md" />
              <span className="text-xl font-outfit font-bold tracking-tight">Crybo Trader</span>
            </Link>
        </div>
      </div>
    </header>

      <main className="flex-1 flex items-center justify-center px-4">
        <div className="w-full max-w-md">
        <div className="text-center mb-8">
          <div className="flex justify-center mb-4">
            <img
              src={cryboLogo}
              alt="Crybo Trader logo"
              className="h-12 w-12 rounded-xl"
            />
          </div>
          <h1 className="text-3xl font-outfit font-bold mb-2" data-testid="login-heading">
            Welcome Back
          </h1>
          <p className="text-neutral-400">Sign in to your Crybo Trader account</p>
        </div>

        <div className="bg-neutral-900/60 border border-neutral-800 rounded-2xl p-6 shadow-xl">
          <form onSubmit={handleSubmit} className="space-y-6">
            <div>
              <label className="block text-sm font-medium mb-2" htmlFor="email">
                <Mail size={16} className="inline mr-2" />
                Email address
              </label>
              <input
                id="email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                required
                className="w-full"
                data-testid="login-email-input"
              />
            </div>

            <div>
              <div className="flex items-center justify-between mb-2">
                <label className="block text-sm font-medium" htmlFor="password">
                  <Lock size={16} className="inline mr-2" />
                  Password
                </label>
                <button
                  type="button"
                  className="text-xs text-neutral-400 hover:text-primary transition-colors"
                >
                  Forgot password?
                </button>
              </div>
              <input
                id="password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                required
                minLength={6}
                className="w-full"
                data-testid="login-password-input"
              />
            </div>

            <button
              type="submit"
              disabled={loading}
              className="btn-primary w-full flex justify-center items-center gap-2"
              data-testid="login-submit"
            >
              {loading ? 'Signing in...' : 'Sign in'}
            </button>
          </form>

          <div className="mt-6 text-center">
            <p className="text-neutral-400">
              Don't have an account?{' '}
              <Link
                to="/register"
                className="text-primary hover:text-primary-hover"
                data-testid="login-register-link"
              >
                Sign up
              </Link>
            </p>
          </div>
        </div>
      </div>
    </main>
  </div>
);
};

export default LoginPage;