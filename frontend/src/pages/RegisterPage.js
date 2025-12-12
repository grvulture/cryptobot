import React, { useState } from 'react';
import cryboLogo from '@/assets/crybo-favicon.png';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';
import { toast } from 'sonner';
import { Mail, Lock } from 'lucide-react';

const RegisterPage = () => {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const { register } = useAuth();
  const navigate = useNavigate();

  const handleSubmit = async (e) => {
    e.preventDefault();

    if (password !== confirmPassword) {
      toast.error('Passwords do not match');
      return;
    }

    if (password.length < 6) {
      toast.error('Password must be at least 6 characters');
      return;
    }

    setLoading(true);

    try {
      await register(email, password);
      toast.success('Account created successfully!');
      navigate('/dashboard');
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Registration failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-background flex flex-col" data-testid="register-page">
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
          <h1 className="text-3xl font-outfit font-bold mb-2" data-testid="register-heading">
            Create your account
          </h1>
          <p className="text-neutral-400">Start building and managing your trading bots</p>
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
                data-testid="register-email-input"
              />
            </div>

            <div>
              <label className="block text-sm font-medium mb-2" htmlFor="password">
                <Lock size={16} className="inline mr-2" />
                Password
              </label>
              <input
                id="password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                required
                minLength={6}
                className="w-full"
                data-testid="register-password-input"
              />
            </div>

            <div>
              <label className="block text-sm font-medium mb-2" htmlFor="confirmPassword">
                <Lock size={16} className="inline mr-2" />
                Confirm Password
              </label>
              <input
                id="confirmPassword"
                type="password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="••••••••"
                required
                className="w-full"
                data-testid="register-confirm-password-input"
              />
            </div>

            <button
              type="submit"
              disabled={loading}
              className="btn-primary w-full flex justify-center items-center gap-2"
              data-testid="register-submit"
            >
              {loading ? 'Creating account...' : 'Create account'}
            </button>
          </form>

          <div className="mt-6 text-center">
            <p className="text-neutral-400">
              Already have an account?{' '}
              <Link
                to="/login"
                className="text-primary hover:text-primary-hover"
                data-testid="register-login-link"
              >
                Sign in
              </Link>
            </p>
          </div>
        </div>
      </div>
    </main>
  </div>
);
};

export default RegisterPage;