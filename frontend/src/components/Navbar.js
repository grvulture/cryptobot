import React from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';
import { LogOut, Key } from 'lucide-react';
import cryboLogo from '@/assets/crybo-favicon.png';

const Navbar = () => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  // Public header (non-logged-in)
  if (!user) {
    return (
      <nav className="navbar" data-testid="main-navbar">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex justify-between items-center h-16">
            <Link to="/" className="flex items-center gap-2" data-testid="navbar-logo">
              <img src={cryboLogo} alt="Crybo Trader logo" className="h-8 w-8 rounded-md" />
              <span className="text-xl font-outfit font-bold tracking-tight">Crybo Trader</span>
            </Link>
            <div className="flex gap-4">
              <Link
                to="/login"
                className="btn-secondary"
                data-testid="landing-login-btn"
              >
                Log In
              </Link>
              <Link
                to="/register"
                className="btn-primary"
                data-testid="landing-register-btn"
              >
                Get Started
              </Link>
            </div>
          </div>
        </div>
      </nav>
    );
  }

  // Authenticated header (dashboard-style)
  return (
    <nav className="navbar" data-testid="main-navbar">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex justify-between items-center h-16">
          <Link to="/" className="flex items-center gap-2" data-testid="navbar-logo">
            <img src={cryboLogo} alt="Crybo Trader logo" className="h-8 w-8 rounded-md" />
            <span className="text-xl font-outfit font-bold tracking-tight">Crybo Trader</span>
          </Link>

          <div className="flex items-center gap-6">
            <Link
              to="/dashboard"
              className="text-neutral-200 hover:text-primary transition-colors"
              data-testid="nav-dashboard"
            >
              Dashboard
            </Link>
            <Link
              to="/api-keys"
              className="text-neutral-200 hover:text-primary transition-colors flex items-center gap-2"
              data-testid="nav-api-keys"
            >
              <Key size={16} />
              API Keys
            </Link>
            {user?.role === 'admin' && (
              <Link
                to="/admin"
                className="text-neutral-200 hover:text-primary transition-colors"
                data-testid="nav-admin"
              >
                Admin
              </Link>
            )}

            <div className="flex items-center gap-4 pl-4 border-l border-neutral-800">
              <div className="text-sm" data-testid="user-info">
                <div className="text-neutral-400">Signed in as</div>
                <div className="text-neutral-100 font-mono text-xs">{user?.email}</div>
              </div>
              <button
                onClick={handleLogout}
                className="text-neutral-400 hover:text-destructive transition-colors"
                data-testid="logout-button"
              >
                <LogOut size={20} />
              </button>
            </div>
          </div>
        </div>
      </div>
    </nav>
  );
};

export default Navbar;
