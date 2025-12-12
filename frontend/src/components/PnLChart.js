import React from 'react';
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts';

const PnLChart = ({ data }) => {
  if (!data || data.length === 0) {
    return (
      <div className="h-64 flex items-center justify-center text-neutral-500">
        No PnL data available yet
      </div>
    );
  }

  return (
    <ResponsiveContainer width="100%" height={300}>
      <LineChart data={data}>
        <CartesianGrid strokeDasharray="3 3" stroke="#262626" />
        <XAxis 
          dataKey="time" 
          stroke="#737373"
          style={{ fontSize: '12px', fontFamily: 'JetBrains Mono' }}
        />
        <YAxis 
          stroke="#737373"
          style={{ fontSize: '12px', fontFamily: 'JetBrains Mono' }}
        />
        <Tooltip 
          contentStyle={{ 
            backgroundColor: '#0A0A0A', 
            border: '1px solid #262626',
            borderRadius: '8px',
            fontFamily: 'JetBrains Mono',
            fontSize: '12px'
          }}
          labelStyle={{ color: '#F5F5F5' }}
        />
        <Line 
          type="monotone" 
          dataKey="pnl" 
          stroke="#22C55E" 
          strokeWidth={2}
          dot={false}
        />
      </LineChart>
    </ResponsiveContainer>
  );
};

export default PnLChart;
