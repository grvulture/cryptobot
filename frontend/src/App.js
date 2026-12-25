import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { Toaster } from 'sonner';
import '@/App.css';
import '@/index.css';

import LandingPage from '@/pages/LandingPage';
import LoginPage from '@/pages/LoginPage';
import RegisterPage from '@/pages/RegisterPage';
import LearnMorePage from '@/pages/LearnMorePage';
import PlanComparisonPage from '@/pages/PlanComparisonPage';
import ChangePlan from '@/pages/ChangePlan'
import UpgradePage from '@/pages/UpgradePage';
import TrialUpgradePage from '@/pages/TrialUpgradePage';
import Dashboard from '@/pages/Dashboard';
import BotCreate from '@/pages/BotCreate';
import BotDetail from '@/pages/BotDetail';
import APIKeys from '@/pages/APIKeys';
import AdminDashboard from '@/pages/AdminDashboard';
import TermsPage from '@/pages/TermsPage';
import PrivacyPolicyPage from '@/pages/PrivacyPolicyPage';
import ProtectedRoute from '@/components/ProtectedRoute';
import { AuthProvider } from '@/context/AuthContext';
import Footer from '@/components/Footer';
import CookieConsentBanner from '@/components/CookieConsentBanner';
import ScrollToTop from '@/components/ScrollToTop';

function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <ScrollToTop />
        <div className="App">
          <Routes>
            <Route path="/" element={<LandingPage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />
          <Route path="/plan-comparison" element={<PlanComparisonPage />} />
          <Route path="/change-plan" element={<ChangePlan />} />
          <Route path="/learn-more" element={<LearnMorePage />} />
          <Route path="/upgrade" element={<UpgradePage />} />
          <Route path="/trial-upgrade" element={<ProtectedRoute><TrialUpgradePage /></ProtectedRoute>} />
          <Route path="/terms" element={<TermsPage />} />
          <Route path="/privacy" element={<PrivacyPolicyPage />} />
            <Route
              path="/dashboard"
              element={
                <ProtectedRoute>
                  <Dashboard />
                </ProtectedRoute>
              }
            />
            <Route
              path="/bots/create"
              element={
                <ProtectedRoute>
                  <BotCreate />
                </ProtectedRoute>
              }
            />
            <Route
              path="/bots/:botId"
              element={
                <ProtectedRoute>
                  <BotDetail />
                </ProtectedRoute>
              }
            />
            <Route
              path="/bots/:strategy/:pair"
              element={
                <ProtectedRoute>
                  <BotDetail />
                </ProtectedRoute>
              }
            />
            <Route
              path="/api-keys"
              element={
                <ProtectedRoute>
                  <APIKeys />
                </ProtectedRoute>
              }
            />
            <Route
              path="/admin"
              element={
                <ProtectedRoute>
                  <AdminDashboard />
                </ProtectedRoute>
              }
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
          <Footer />
          <CookieConsentBanner />
          <Toaster position="top-right" theme="dark" />
        </div>
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;