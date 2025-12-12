import pandas as pd
from typing import Optional, Dict, Any, List
import logging

logger = logging.getLogger(__name__)

class MACrossoverStrategy:
    def __init__(self, params: Dict[str, Any]):
        self.timeframe = params.get('timeframe', '5m')
        self.fast_period = params.get('fast_period', 9)
        self.slow_period = params.get('slow_period', 21)
        self.take_profit_percent = params.get('take_profit_percent', 2.0)
        self.stop_loss_percent = params.get('stop_loss_percent', 1.5)
        self.last_signal = None
    
    def calculate_moving_averages(self, candles: List[List]) -> Optional[Dict]:
        try:
            df = pd.DataFrame(candles, columns=['timestamp', 'open', 'close', 'high', 'low', 'volume', 'turnover'])
            df['close'] = df['close'].astype(float)
            
            if len(df) < self.slow_period + 1:
                logger.warning(f"Not enough data for MA calculation. Need {self.slow_period + 1}, got {len(df)}")
                return None
            
            fast_ma = df['close'].rolling(window=self.fast_period).mean()
            slow_ma = df['close'].rolling(window=self.slow_period).mean()
            
            return {
                'fast_ma': fast_ma.iloc[-1],
                'slow_ma': slow_ma.iloc[-1],
                'prev_fast_ma': fast_ma.iloc[-2] if len(fast_ma) >= 2 else None,
                'prev_slow_ma': slow_ma.iloc[-2] if len(slow_ma) >= 2 else None
            }
        except Exception as e:
            logger.error(f"Error calculating Moving Averages: {str(e)}")
            return None
    
    def detect_crossover(self, mas: Dict) -> Optional[str]:
        if mas['prev_fast_ma'] is None or mas['prev_slow_ma'] is None:
            return None
        
        # Bullish crossover: fast MA crosses above slow MA
        if mas['prev_fast_ma'] <= mas['prev_slow_ma'] and mas['fast_ma'] > mas['slow_ma']:
            return 'bullish'
        
        # Bearish crossover: fast MA crosses below slow MA
        if mas['prev_fast_ma'] >= mas['prev_slow_ma'] and mas['fast_ma'] < mas['slow_ma']:
            return 'bearish'
        
        return None
    
    def should_enter(self, mas: Dict, current_position: Optional[Dict]) -> bool:
        if current_position is not None:
            return False
        
        crossover = self.detect_crossover(mas)
        return crossover == 'bullish'
    
    def should_exit(self, current_price: float, mas: Dict, current_position: Optional[Dict]) -> bool:
        if current_position is None:
            return False
        
        entry_price = current_position.get('entry_price')
        if not entry_price:
            return False
        
        pnl_percent = ((current_price - entry_price) / entry_price) * 100
        
        # Exit on stop loss or take profit
        if pnl_percent >= self.take_profit_percent or pnl_percent <= -self.stop_loss_percent:
            return True
        
        # Exit on bearish crossover
        crossover = self.detect_crossover(mas)
        if crossover == 'bearish':
            return True
        
        return False
    
    def get_signal(self, candles: List[List], current_price: float, current_position: Optional[Dict]) -> Dict[str, Any]:
        mas = self.calculate_moving_averages(candles)
        
        if mas is None:
            return {"action": "hold", "reason": "Unable to calculate Moving Averages"}
        
        if self.should_enter(mas, current_position):
            return {
                "action": "buy",
                "reason": f"Bullish crossover (Fast MA: ${mas['fast_ma']:.2f}, Slow MA: ${mas['slow_ma']:.2f})",
                "mas": mas,
                "price": current_price
            }
        
        if self.should_exit(current_price, mas, current_position):
            entry_price = current_position.get('entry_price')
            pnl_percent = ((current_price - entry_price) / entry_price) * 100
            
            crossover = self.detect_crossover(mas)
            if crossover == 'bearish':
                reason = f"Bearish crossover detected"
            elif pnl_percent >= self.take_profit_percent:
                reason = f"Take profit hit ({pnl_percent:.2f}%)"
            else:
                reason = f"Stop loss hit ({pnl_percent:.2f}%)"
            
            return {
                "action": "sell",
                "reason": reason,
                "mas": mas,
                "price": current_price,
                "pnl_percent": pnl_percent
            }
        
        trend = "bullish" if mas['fast_ma'] > mas['slow_ma'] else "bearish"
        return {
            "action": "hold",
            "reason": f"Trend: {trend} (Fast: ${mas['fast_ma']:.2f}, Slow: ${mas['slow_ma']:.2f})",
            "mas": mas
        }