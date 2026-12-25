import ta
import pandas as pd
from typing import Optional, Dict, Any, List
import logging

logger = logging.getLogger(__name__)

class BollingerBandsStrategy:
    def __init__(self, params: Dict[str, Any]):
        self.timeframe = params.get('timeframe', '5m')
        self.period = params.get('period', 20)
        self.std_dev = params.get('std_dev', 2.0)
        self.take_profit_percent = params.get('take_profit_percent', 2.0)
        self.stop_loss_percent = params.get('stop_loss_percent', 1.5)

        # Non-negotiable safety: avoid trading in ultra-low volatility regimes
        # where the expected move is often smaller than fees/slippage.
        # `bandwidth` returned by ta.volatility.BollingerBands().bollinger_wband()
        # is expressed in percent.
        self.min_bandwidth_percent = params.get('min_bandwidth_percent', 1.0)

        # Entry tolerance around the lower band.
        self.entry_tolerance_percent = params.get('entry_tolerance_percent', 1.0)
    
    def calculate_bollinger_bands(self, candles: List[List]) -> Optional[Dict]:
        try:
            df = pd.DataFrame(candles, columns=['timestamp', 'open', 'close', 'high', 'low', 'volume', 'turnover'])
            df['close'] = df['close'].astype(float)
            
            if len(df) < self.period + 1:
                logger.warning(f"Not enough data for Bollinger Bands. Need {self.period + 1}, got {len(df)}")
                return None
            
            bollinger = ta.volatility.BollingerBands(
                close=df['close'],
                window=self.period,
                window_dev=self.std_dev
            )
            
            return {
                'upper': bollinger.bollinger_hband().iloc[-1],
                'middle': bollinger.bollinger_mavg().iloc[-1],
                'lower': bollinger.bollinger_lband().iloc[-1],
                'bandwidth': bollinger.bollinger_wband().iloc[-1]
            }
        except Exception as e:
            logger.error(f"Error calculating Bollinger Bands: {str(e)}")
            return None
    
    def should_enter(self, current_price: float, bands: Dict, current_position: Optional[Dict]) -> bool:
        if current_position is not None:
            return False

        # No-trade zone: avoid entries when Bollinger bandwidth is too narrow.
        try:
            bw = float(bands.get('bandwidth', 0.0))
        except Exception:
            bw = 0.0
        if bw < float(self.min_bandwidth_percent):
            return False
        
        # Buy when price touches or goes below lower band
        tol = 1.0 + (float(self.entry_tolerance_percent) / 100.0)
        return current_price <= float(bands['lower']) * tol
    
    def should_exit(self, current_price: float, bands: Dict, current_position: Optional[Dict]) -> bool:
        if current_position is None:
            return False
        
        entry_price = current_position.get('entry_price')
        if not entry_price:
            return False
        
        pnl_percent = ((current_price - entry_price) / entry_price) * 100
        
        # Exit conditions
        if pnl_percent >= self.take_profit_percent:
            return True
        
        if pnl_percent <= -self.stop_loss_percent:
            return True
        
        # Exit when price reaches middle or upper band
        if current_price >= bands['middle']:
            return True
        
        return False
    
    def get_signal(self, candles: List[List], current_price: float, current_position: Optional[Dict]) -> Dict[str, Any]:
        bands = self.calculate_bollinger_bands(candles)
        
        if bands is None:
            return {"action": "hold", "reason": "Unable to calculate Bollinger Bands"}
        
        if self.should_enter(current_price, bands, current_position):
            # Suggest a maker-friendly limit price at/just below the lower band.
            try:
                suggested_limit = min(float(current_price), float(bands['lower']))
            except Exception:
                suggested_limit = current_price
            return {
                "action": "buy",
                "reason": f"Price at lower band (${bands['lower']:.2f})",
                "bands": bands,
                "price": current_price,
                "limit_price": suggested_limit,
            }
        
        if self.should_exit(current_price, bands, current_position):
            entry_price = current_position.get('entry_price')
            pnl_percent = ((current_price - entry_price) / entry_price) * 100
            
            if pnl_percent >= self.take_profit_percent:
                reason = f"Take profit hit ({pnl_percent:.2f}%)"
            elif pnl_percent <= -self.stop_loss_percent:
                reason = f"Stop loss hit ({pnl_percent:.2f}%)"
            else:
                reason = f"Price at middle band (${bands['middle']:.2f})"
            
            return {
                "action": "sell",
                "reason": reason,
                "bands": bands,
                "price": current_price,
                "pnl_percent": pnl_percent
            }
        
        return {
            "action": "hold",
            "reason": f"Price between bands (Lower: ${bands['lower']:.2f}, Upper: ${bands['upper']:.2f})",
            "bands": bands
        }