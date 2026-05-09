#!/usr/bin/env python3
"""
BOT MODULE
==========
Live trading execution module.

⚠️ DISCLAIMER: This is a SIMULATION/MOCK bot for backtesting.
For live trading, you need to connect to a real exchange API.

Features:
- Signal generation from strategies
- Order execution (simulated)
- Position management
- Risk management

Usage:
    from bot import TradingBot
    
    bot = TradingBot()
    bot.run_live(strategy, data_source='demo')
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Optional, Dict, List
from dataclasses import dataclass
import time
import threading

try:
    import queue
except ImportError:
    import Queue as queue  # Python 2 compatibility

try:
    import config.settings as config
except Exception:
    config = None

try:
    from bot.risk_manager import RiskLimits, RiskManager
except ImportError:
    from risk_manager import RiskLimits, RiskManager


@dataclass
class Order:
    """Trading order"""
    id: str
    type: str  # 'market', 'limit', 'stop'
    direction: str  # 'buy', 'sell'
    symbol: str
    quantity: float
    price: Optional[float] = None
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    status: str = 'pending'  # 'pending', 'filled', 'cancelled'
    filled_price: Optional[float] = None
    timestamp: Optional[datetime] = None
    reason: str = ''


@dataclass
class Position:
    """Open position"""
    id: str
    direction: str  # 'long', 'short'
    symbol: str
    entry_price: float
    quantity: float
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    open_time: Optional[datetime] = None
    pnl: float = 0.0
    pnl_pips: float = 0.0


class TradingBot:
    """
    Trading bot for live/simulated execution.
    
    This bot can run in two modes:
    1. SIMULATION mode - generates signals without real execution
    2. LIVE mode - connects to exchange API (requires API keys)
    """
    
    def __init__(
        self,
        mode: str = 'simulation',
        initial_capital: float = 10000.0,
        max_positions: int = 1,
        api_key: Optional[str] = None,
        api_secret: Optional[str] = None
    ):
        """
        Initialize trading bot
        
        Args:
            mode: 'simulation' or 'live'
            initial_capital: Starting capital
            max_positions: Maximum simultaneous positions
            api_key: Exchange API key (for live mode)
            api_secret: Exchange API secret (for live mode)
        """
        self.mode = mode
        self.initial_capital = initial_capital
        self.capital = initial_capital
        self.max_positions = max_positions
        
        # Position tracking
        self.positions: List[Position] = []
        self.orders: List[Order] = []
        self.order_id_counter = 0

        self.risk_manager = RiskManager(
            initial_capital=initial_capital,
            limits=RiskLimits(
                risk_per_trade_percent=(config.RISK_PER_TRADE if config else 1.0),
                max_daily_loss_percent=(config.MAX_DAILY_LOSS if config else 2.0),
                max_daily_trades=(config.MAX_DAILY_TRADES if config else 10),
                max_positions=max_positions,
            )
        )
        
        # Performance tracking
        self.total_trades = 0
        self.winning_trades = 0
        self.losing_trades = 0
        self.total_pnl = 0.0
        
        # Session tracking
        self.session_start = datetime.now()
        self.daily_trades = 0
        self.daily_pnl = 0.0
        
        # State
        self.running = False
        self.current_strategy = None
        
        # Signal queue for live mode
        self.signal_queue = queue.Queue()
        
        # API connection (for live mode)
        self.api_key = api_key
        self.api_secret = api_secret
        self.exchange = None
        
        print(f"🤖 Trading Bot initialized in {mode.upper()} mode")
        print(f"   Capital: ${initial_capital:,.2f}")
        print(f"   Max Positions: {max_positions}")
    
    # =========================================================================
    # EXCHANGE CONNECTION
    # =========================================================================
    
    def connect_exchange(self, exchange: str = 'binance'):
        """
        Connect to exchange API
        
        Args:
            exchange: 'binance', 'ftx', 'alpaca', 'oanda'
        """
        if self.mode == 'simulation':
            print("⚠️ Running in simulation mode - no exchange connection")
            return
        
        print(f"🔗 Connecting to {exchange}...")
        
        if exchange == 'binance':
            try:
                from binance.client import Client
                self.exchange = Client(self.api_key, self.api_secret)
                # Test connection
                self.exchange.ping()
                print(f"✅ Connected to Binance")
            except ImportError:
                print("📦 Installing python-binance...")
                import subprocess
                subprocess.run(['pip', 'install', 'python-binance', '-q'])
                from binance.client import Client
                self.exchange = Client(self.api_key, self.api_secret)
                print(f"✅ Connected to Binance")
        
        elif exchange == 'alpaca':
            try:
                import alpaca_trade_api as api
                self.exchange = api.REST(self.api_key, self.api_secret, base_url='https://paper-api.alpaca.markets')
                print(f"✅ Connected to Alpaca (Paper Trading)")
            except ImportError:
                print("📦 Installing alpaca-trade-api...")
                import subprocess
                subprocess.run(['pip', 'install', 'alpaca-trade-api', '-q'])
                import alpaca_trade_api as api
                self.exchange = api.REST(self.api_key, self.api_secret, base_url='https://paper-api.alpaca.markets')
                print(f"✅ Connected to Alpaca (Paper Trading)")
        
        else:
            print(f"❌ Exchange {exchange} not supported yet")
    
    # =========================================================================
    # ORDER EXECUTION
    # =========================================================================
    
    def place_order(
        self,
        direction: str,
        symbol: str = 'XAUUSD',
        quantity: float = 0.01,
        order_type: str = 'market',
        price: Optional[float] = None,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
        reason: str = ''
    ) -> Order:
        """
        Place a trading order
        
        Args:
            direction: 'buy' or 'sell'
            symbol: Trading symbol
            quantity: Lot size
            order_type: 'market', 'limit', 'stop'
            price: Limit price (for limit orders)
            stop_loss: Stop loss price
            take_profit: Take profit price
            reason: Reason for the order
        
        Returns:
            Order object
        """
        self.order_id_counter += 1
        order_id = f"ORD-{self.order_id_counter:06d}"
        
        order = Order(
            id=order_id,
            type=order_type,
            direction=direction,
            symbol=symbol,
            quantity=quantity,
            price=price,
            stop_loss=stop_loss,
            take_profit=take_profit,
            status='pending',
            timestamp=datetime.now(),
            reason=reason
        )
        
        self.orders.append(order)
        
        # Risk gate before execution
        allowed, reason_text = self.risk_manager.can_open_trade(len(self.positions))
        if not allowed:
            order.status = 'rejected'
            print(f"🛑 Order rejected by risk manager: {reason_text}")
            return order

        # Execute order
        if self.mode == 'simulation':
            self._execute_order_simulation(order)
        else:
            self._execute_order_live(order)

        if order.status in {'filled', 'submitted'}:
            self.risk_manager.record_trade_open()
        
        return order
    
    def _execute_order_simulation(self, order: Order):
        """Execute order in simulation mode"""
        # For market orders, fill immediately at "current" price
        if order.type == 'market':
            # Simulated price (would come from data feed in real mode)
            current_price = order.price or 3100.0  # Placeholder when no live feed is attached
            
            order.status = 'filled'
            order.filled_price = current_price
            
            # Create position
            position = Position(
                id=f"POS-{len(self.positions) + 1:04d}",
                direction='long' if order.direction == 'buy' else 'short',
                symbol=order.symbol,
                entry_price=current_price,
                quantity=order.quantity,
                stop_loss=order.stop_loss,
                take_profit=order.take_profit,
                open_time=datetime.now()
            )
            self.positions.append(position)
            
            print(f"✅ Order filled: {order.direction.upper()} {order.symbol} @ {current_price:.2f}")
        
        else:
            # For limit/stop orders, just log them
            print(f"📝 Order placed: {order.type} {order.direction.upper()} {order.symbol}")
    
    def _execute_order_live(self, order: Order):
        """Execute order through exchange API"""
        if not self.exchange:
            print("❌ No exchange connection")
            return
        
        try:
            if order.direction == 'buy':
                order_type = 'BUY'
            else:
                order_type = 'SELL'
            
            # Place order via API
            if order.type == 'market':
                self.exchange.futures_create_order(
                    symbol=order.symbol,
                    side=order_type,
                    type='MARKET',
                    quantity=int(order.quantity * 100)  # Convert to contracts
                )
            elif order.type == 'limit':
                self.exchange.futures_create_order(
                    symbol=order.symbol,
                    side=order_type,
                    type='LIMIT',
                    quantity=int(order.quantity * 100),
                    price=order.price,
                    time_in_force='GTC'
                )
            
            order.status = 'submitted'
            print(f"📤 Order submitted: {order.direction.upper()} {order.symbol}")
            
        except Exception as e:
            print(f"❌ Order failed: {e}")
            order.status = 'failed'
    
    def close_position(self, position: Position, reason: str = 'manual', current_price: Optional[float] = None):
        """Close an open position"""
        exit_price = current_price or 3100.0  # Placeholder when no live feed is attached
        if position.direction == 'long':
            pnl_pips = (exit_price - position.entry_price) * 100
        else:
            pnl_pips = (position.entry_price - exit_price) * 100
        
        pnl_dollars = self.risk_manager.estimate_pnl_dollars(pnl_pips, position.quantity)
        
        # Update capital
        self.capital += pnl_dollars
        self.total_pnl += pnl_dollars
        self.risk_manager.record_trade_close(pnl_dollars)
        
        # Update trade stats
        self.total_trades += 1
        self.daily_trades += 1
        
        if pnl_pips > 0:
            self.winning_trades += 1
        else:
            self.losing_trades += 1
        
        # Remove position
        self.positions.remove(position)
        
        print(f"🔒 Position closed: {position.direction.upper()} | PnL: {pnl_pips:.1f} pips (${pnl_dollars:.2f}) | Reason: {reason}")
    
    # =========================================================================
    # SIGNAL PROCESSING
    # =========================================================================
    
    def process_signal(self, signal: str, price: float, strategy_name: str):
        """
        Process a trading signal
        
        Args:
            signal: 'buy', 'sell', or 'close'
            price: Current price
            strategy_name: Name of the strategy that generated the signal
        """
        if signal == 'buy' and len(self.positions) < self.max_positions:
            quantity = self.risk_manager.calculate_position_size(self.capital, 10)
            self.place_order(
                direction='buy',
                symbol='XAUUSD',
                quantity=quantity,
                order_type='market',
                price=price,
                stop_loss=price - 10 * 0.01,  # 10 pip SL
                take_profit=price + 15 * 0.01,  # 15 pip TP
                reason=f'{strategy_name} - Buy Signal'
            )
        
        elif signal == 'sell' and len(self.positions) < self.max_positions:
            quantity = self.risk_manager.calculate_position_size(self.capital, 10)
            self.place_order(
                direction='sell',
                symbol='XAUUSD',
                quantity=quantity,
                order_type='market',
                price=price,
                stop_loss=price + 10 * 0.01,
                take_profit=price - 15 * 0.01,
                reason=f'{strategy_name} - Sell Signal'
            )
        
        elif signal == 'close':
            for pos in self.positions[:]:
                self.close_position(pos, reason=f'{strategy_name} - Close Signal', current_price=price)
    
    # =========================================================================
    # POSITION MONITORING
    # =========================================================================
    
    def check_positions(self, current_price: float):
        """Check all positions for stop loss / take profit triggers"""
        positions_to_close = []
        
        for position in self.positions:
            # Calculate current PnL
            if position.direction == 'long':
                pnl_pips = (current_price - position.entry_price) * 100
            else:
                pnl_pips = (position.entry_price - current_price) * 100
            
            position.pnl_pips = pnl_pips
            position.pnl = pnl_pips * position.quantity
            
            # Check stop loss
            if position.direction == 'long' and position.stop_loss:
                if current_price <= position.stop_loss:
                    positions_to_close.append((position, 'stop_loss'))
            
            elif position.direction == 'short' and position.stop_loss:
                if current_price >= position.stop_loss:
                    positions_to_close.append((position, 'stop_loss'))
            
            # Check take profit
            if position.direction == 'long' and position.take_profit:
                if current_price >= position.take_profit:
                    positions_to_close.append((position, 'take_profit'))
            
            elif position.direction == 'short' and position.take_profit:
                if current_price <= position.take_profit:
                    positions_to_close.append((position, 'take_profit'))
        
        # Close triggered positions
        for position, reason in positions_to_close:
            self.close_position(position, reason=reason, current_price=current_price)
    
    # =========================================================================
    # STATUS & REPORTING
    # =========================================================================
    
    def get_status(self) -> Dict:
        """Get current bot status"""
        win_rate = (self.winning_trades / self.total_trades * 100) if self.total_trades > 0 else 0
        
        return {
            'mode': self.mode,
            'capital': self.capital,
            'initial_capital': self.initial_capital,
            'pnl_percent': ((self.capital - self.initial_capital) / self.initial_capital * 100),
            'total_trades': self.total_trades,
            'winning_trades': self.winning_trades,
            'losing_trades': self.losing_trades,
            'win_rate': win_rate,
            'open_positions': len(self.positions),
            'total_pnl': self.total_pnl,
            'daily_trades': self.risk_manager.daily_trades,
            'daily_pnl': self.risk_manager.daily_pnl,
            'daily_loss_percent': self.risk_manager.daily_loss_percent(),
            'running_time': str(datetime.now() - self.session_start)
        }
    
    def print_status(self):
        """Print current bot status"""
        status = self.get_status()
        
        print("\n" + "=" * 50)
        print("🤖 BOT STATUS")
        print("=" * 50)
        print(f"Mode: {status['mode'].upper()}")
        print(f"Capital: ${status['capital']:,.2f} ({status['pnl_percent']:+.2f}%)")
        print(f"Open Positions: {status['open_positions']}")
        print(f"Total Trades: {status['total_trades']}")
        print(f"   Wins: {status['winning_trades']} | Losses: {status['losing_trades']}")
        print(f"Win Rate: {status['win_rate']:.1f}%")
        print(f"Total PnL: ${status['total_pnl']:.2f}")
        print(f"Daily Trades: {status['daily_trades']} | Daily PnL: ${status['daily_pnl']:.2f}")
        print(f"Daily Loss Used: {status['daily_loss_percent']:.2f}%")
        print(f"Running: {status['running_time']}")
        print("=" * 50)
    
    def reset(self):
        """Reset bot to initial state"""
        self.capital = self.initial_capital
        self.positions = []
        self.orders = []
        self.total_trades = 0
        self.winning_trades = 0
        self.losing_trades = 0
        self.total_pnl = 0.0
        self.session_start = datetime.now()
        self.daily_trades = 0
        self.risk_manager = RiskManager(
            initial_capital=self.initial_capital,
            limits=self.risk_manager.limits,
        )
        
        print("🔄 Bot reset to initial state")


def demo():
    """Demonstrate bot functionality"""
    print("=" * 60)
    print("🤖 TRADING BOT - Demo")
    print("=" * 60)
    
    # Initialize bot in simulation mode
    bot = TradingBot(mode='simulation', initial_capital=10000)
    
    # Simulate some trades
    print("\n📊 Simulating trades...")
    
    bot.place_order('buy', 'XAUUSD', 0.01, reason='Test Buy')
    bot.check_positions(3100.50)
    
    # Simulate profit
    bot.close_position(bot.positions[0], reason='take_profit', current_price=3110)
    
    # Print status
    bot.print_status()
    
    # Simulate more trades
    bot.place_order('sell', 'XAUUSD', 0.01, reason='Test Sell')
    bot.close_position(bot.positions[0], reason='stop_loss', current_price=3095)
    
    bot.print_status()
    
    print("\n✅ Trading bot module ready!")


if __name__ == "__main__":
    demo()