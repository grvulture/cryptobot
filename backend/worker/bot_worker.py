import asyncio
import schedule
import time
import logging
from motor.motor_asyncio import AsyncIOMotorClient
import os
from datetime import datetime, timezone
from typing import Optional, Dict, Any

from models import BotStatus, StrategyType, ScannerType
from services.kucoin_service import KuCoinService
from strategies.rsi_scalping import RSIScalpingStrategy
from strategies.grid_trading import GridTradingStrategy
from strategies.bollinger_bands import BollingerBandsStrategy
from strategies.ma_crossover import MACrossoverStrategy
from encryption import decrypt_data

logger = logging.getLogger(__name__)

mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

async def resolve_trading_pair(bot: Dict[str, Any], kucoin: KuCoinService) -> Optional[str]:
    """
    Decide which symbol this bot should trade for this cycle, based on its scanner.

    For now we implement only TOP_VOLUME:
    - Fetch top N USDT symbols by 24h volume.
    - Pick the top one.
    - Persist it as bot['trading_pair'] in Mongo so UI & logs can see it.
    """
    scanner = bot.get("scanner")
    current_pair = bot.get("trading_pair")

    # If no scanner is defined, or scanner is not TOP_VOLUME, just reuse whatever is set.
    if scanner != ScannerType.TOP_VOLUME.value:
        return current_pair

    symbols = await kucoin.get_top_volume_symbols(base_currency="USDT", limit=10)

    if not symbols:
        logger.error(
            f"[Scanner] Top-volume scan failed for user={bot.get('user_email')} "
            f"strategy={bot.get('strategy')}, falling back to trading_pair={current_pair!r}"
        )
        return current_pair

    selected_symbol = symbols[0]

    # Persist on the bot document so the dashboard and logs can show it.
    await db.bots.update_one(
        {
            "user_email": bot["user_email"],
            "strategy": bot["strategy"],
            "scanner": bot.get("scanner"),
        },
        {"$set": {"trading_pair": selected_symbol}},
    )

    # Also update the in-memory dict for this cycle
    bot["trading_pair"] = selected_symbol

    logger.info(
        f"[Scanner] {scanner} selected {selected_symbol} for "
        f"user={bot['user_email']} strategy={bot['strategy']}"
    )

    return selected_symbol

async def process_bot(bot: Dict[str, Any]):
    try:
        user = await db.users.find_one({"email": bot["user_email"]}, {"_id": 0})
        if not user or not user.get("kucoin_api_key"):
            logger.warning(f"User {bot['user_email']} has no API keys configured")
            return

        api_key = decrypt_data(user["kucoin_api_key"])
        api_secret = decrypt_data(user["kucoin_api_secret"])
        api_passphrase = decrypt_data(user["kucoin_api_passphrase"])

        kucoin = KuCoinService(api_key, api_secret, api_passphrase)

        # Select the trading strategy
        if bot["strategy"] == StrategyType.RSI_SCALPING.value:
            strategy = RSIScalpingStrategy(bot["params"])
        elif bot["strategy"] == StrategyType.GRID_TRADING.value:
            strategy = GridTradingStrategy(bot["params"])
        elif bot["strategy"] == StrategyType.BOLLINGER_BANDS.value:
            strategy = BollingerBandsStrategy(bot["params"])
        elif bot["strategy"] == StrategyType.MA_CROSSOVER.value:
            strategy = MACrossoverStrategy(bot["params"])
        else:
            logger.warning(f"Strategy {bot['strategy']} not implemented yet")
            return

        # 🔍 Decide which trading pair to use based on scanner (Top Volume, etc.)
        resolved_pair = await resolve_trading_pair(bot, kucoin)
        if not resolved_pair:
            logger.error(
                f"Could not resolve trading pair for bot user={bot['user_email']} "
                f"strategy={bot['strategy']} scanner={bot.get('scanner')}"
            )
            return

        # Fetch candles and ticker for the resolved trading pair
        candles = await kucoin.get_candles(
            resolved_pair,
            bot["params"].get("timeframe", "5min"),
        )
        if not candles:
            logger.error(f"Failed to fetch candles for {resolved_pair}")
            return

        ticker = await kucoin.get_ticker(resolved_pair)
        if not ticker:
            logger.error(f"Failed to fetch ticker for {resolved_pair}")
            return

        current_price = float(ticker["price"])

        signal = strategy.get_signal(candles, current_price, bot.get("current_position"))

        log_entry = {
            "bot_user_email": bot["user_email"],
            "bot_strategy": bot["strategy"],
            "bot_scanner": bot.get("scanner"),
            "bot_pair": resolved_pair,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": signal["action"],
            "side": signal["action"] if signal["action"] in ["buy", "sell"] else "none",
            "price": current_price,
            "quantity": 0.0,
            "message": signal.get("reason", "No action"),
        }
        
        if signal['action'] == 'buy':
            balance = await kucoin.get_balance("USDT")
            if balance and balance >= bot['allocation_amount']:
                order = await kucoin.place_market_order(
                    symbol=bot['trading_pair'],
                    side="buy",
                    funds=bot['allocation_amount']
                )
                
                if order:
                    position = {
                        "entry_price": current_price,
                        "entry_time": datetime.now(timezone.utc).isoformat(),
                        "quantity": bot['allocation_amount'] / current_price,
                        "order_id": order.get('orderId')
                    }
                    
                    await db.bots.update_one(
                        {"user_email": bot['user_email'], "strategy": bot['strategy'], "trading_pair": bot['trading_pair']},
                        {"$set": {"current_position": position}, "$inc": {"total_trades": 1}}
                    )
                    
                    log_entry['order_id'] = order.get('orderId')
                    log_entry['quantity'] = position['quantity']
                    log_entry['message'] = f"BUY order executed: {signal.get('reason')}"
                    
                    logger.info(f"Bot {bot['trading_pair']} - BUY executed at {current_price}")
                else:
                    log_entry['message'] = "BUY signal but order failed"
        
        elif signal['action'] == 'sell' and bot.get('current_position'):
            position = bot['current_position']
            order = await kucoin.place_market_order(
                symbol=bot['trading_pair'],
                side="sell",
                size=position['quantity']
            )
            
            if order:
                entry_price = position['entry_price']
                pnl = (current_price - entry_price) * position['quantity']
                pnl_percent = ((current_price - entry_price) / entry_price) * 100
                
                await db.bots.update_one(
                    {"user_email": bot['user_email'], "strategy": bot['strategy'], "trading_pair": bot['trading_pair']},
                    {
                        "$set": {"current_position": None},
                        "$inc": {
                            "realized_pnl": pnl,
                            "winning_trades": 1 if pnl > 0 else 0,
                            "losing_trades": 1 if pnl < 0 else 0
                        }
                    }
                )
                
                log_entry['order_id'] = order.get('orderId')
                log_entry['quantity'] = position['quantity']
                log_entry['pnl'] = pnl
                log_entry['message'] = f"SELL order executed: {signal.get('reason')} | PnL: {pnl_percent:.2f}%"
                
                logger.info(f"Bot {bot['trading_pair']} - SELL executed at {current_price}, PnL: {pnl:.2f} USDT")
            else:
                log_entry['message'] = "SELL signal but order failed"
        
        await db.trade_logs.insert_one(log_entry)
        
    except Exception as e:
        logger.error(f"Error processing bot {bot.get('trading_pair')}: {str(e)}")
        await db.bots.update_one(
            {"user_email": bot['user_email'], "strategy": bot['strategy'], "trading_pair": bot['trading_pair']},
            {"$set": {"status": BotStatus.ERROR.value, "error_message": str(e)}}
        )

async def run_bot_cycle():
    try:
        running_bots = await db.bots.find({"status": BotStatus.RUNNING.value}, {"_id": 0}).to_list(100)
        
        logger.info(f"Processing {len(running_bots)} active bots")
        
        for bot in running_bots:
            await process_bot(bot)
        
    except Exception as e:
        logger.error(f"Error in bot cycle: {str(e)}")

def job():
    asyncio.run(run_bot_cycle())

def start_worker():
    logger.info("Starting bot worker...")
    schedule.every(60).seconds.do(job)
    
    while True:
        schedule.run_pending()
        time.sleep(1)