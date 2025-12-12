from typing import Optional, Dict, Any, List
import logging

logger = logging.getLogger(__name__)

class GridTradingStrategy:
    def __init__(self, params: Dict[str, Any]):
        self.lower_price = params.get('lower_price')
        self.upper_price = params.get('upper_price')
        self.grid_levels = params.get('grid_levels', 10)
        self.grid_spacing = (self.upper_price - self.lower_price) / self.grid_levels
        self.grid_orders = {}  # Track placed grid orders
    
    def calculate_grid_levels(self):
        levels = []
        for i in range(self.grid_levels + 1):
            price = self.lower_price + (i * self.grid_spacing)
            levels.append(price)
        return levels
    
    def should_place_buy_order(self, current_price: float, grid_level: float) -> bool:
        return current_price <= grid_level and grid_level not in self.grid_orders
    
    def should_place_sell_order(self, current_price: float, grid_level: float) -> bool:
        return current_price >= grid_level and f"buy_{grid_level}" in self.grid_orders
    
    def get_signal(self, candles: List[List], current_price: float, current_position: Optional[Dict]) -> Dict[str, Any]:
        if not self.lower_price or not self.upper_price:
            return {"action": "hold", "reason": "Grid parameters not set"}
        
        if current_price < self.lower_price or current_price > self.upper_price:
            return {"action": "hold", "reason": f"Price ${current_price:.2f} outside grid range"}
        
        grid_levels = self.calculate_grid_levels()
        
        # Find nearest grid level below current price for buy
        buy_level = None
        for level in reversed(grid_levels):
            if level < current_price:
                buy_level = level
                break
        
        # Find nearest grid level above current price for sell
        sell_level = None
        for level in grid_levels:
            if level > current_price:
                sell_level = level
                break
        
        if buy_level and current_position is None:
            return {
                "action": "buy",
                "reason": f"Grid buy at ${buy_level:.2f}",
                "price": buy_level,
                "grid_level": buy_level
            }
        
        if sell_level and current_position:
            entry_price = current_position.get('entry_price')
            if current_price >= sell_level and current_price > entry_price:
                pnl_percent = ((current_price - entry_price) / entry_price) * 100
                return {
                    "action": "sell",
                    "reason": f"Grid sell at ${sell_level:.2f}",
                    "price": sell_level,
                    "grid_level": sell_level,
                    "pnl_percent": pnl_percent
                }
        
        return {"action": "hold", "reason": "Waiting for grid level trigger"}