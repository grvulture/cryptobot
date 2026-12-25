import React from 'react';
import Navbar from '@/components/Navbar';
import PricingSection from '@/components/PricingSection';

const ChangePlan = () => {
  return (
    <div className="min-h-screen bg-background" data-testid="plan-comparison-page">
      <Navbar />
      <PricingSection showChooseButtons />
    </div>
  );
};

export default ChangePlan;
