#!/usr/bin/env python3
"""
DATABASE MODULE
===============
Stores trading strategies, backtest results, and performance history.

Uses SQLite for local storage - no external database required!

Tables:
- strategies: Trading strategy definitions
- backtests: Backtest results
- trades: Historical trade records
- performance: Daily performance tracking

Usage:
    from database import Database
    
    db = Database()
    db.save_strategy(my_strategy)
    db.save_backtest(results)
"""

import sqlite3
import json
from datetime import datetime
from typing import Optional, List, Dict
from dataclasses import asdict
import os

try:
    import config.settings as config
except Exception:
    config = None


class Database:
    """SQLite database for trading bot data"""
    
    def __init__(self, db_path: Optional[str] = None):
        """Initialize database connection"""
        if db_path is None:
            db_path = config.DATABASE_PATH if config else "database/trading_bot.db"
        self.db_path = str(db_path)
        
        # Create directory if not exists
        directory = os.path.dirname(self.db_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        
        self.conn = None
        self._connect()
        self._init_tables()
        
        print(f"🗄️ Database initialized: {db_path}")
    
    def _connect(self):
        """Establish database connection"""
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
    
    def _init_tables(self):
        """Create database tables if they don't exist"""
        cursor = self.conn.cursor()
        
        # Strategies table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS strategies (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT,
                asset TEXT,
                timeframe TEXT,
                config_json TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Backtests table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS backtests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                strategy_id TEXT,
                test_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                data_range TEXT,
                initial_capital REAL,
                final_capital REAL,
                total_trades INTEGER,
                win_rate REAL,
                profit_factor REAL,
                sharpe_ratio REAL,
                max_drawdown REAL,
                total_pnl_pips REAL,
                results_json TEXT,
                FOREIGN KEY (strategy_id) REFERENCES strategies (id)
            )
        """)
        
        # Trades table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                strategy_id TEXT,
                backtest_id INTEGER,
                entry_date TIMESTAMP,
                exit_date TIMESTAMP,
                direction TEXT,
                entry_price REAL,
                exit_price REAL,
                pnl_pips REAL,
                pnl_percent REAL,
                entry_reason TEXT,
                exit_reason TEXT,
                commission REAL,
                FOREIGN KEY (strategy_id) REFERENCES strategies (id),
                FOREIGN KEY (backtest_id) REFERENCES backtests (id)
            )
        """)
        
        # Performance tracking table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS performance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date DATE UNIQUE,
                strategy_id TEXT,
                equity REAL,
                daily_pnl REAL,
                trades_count INTEGER,
                win_count INTEGER,
                loss_count INTEGER
            )
        """)
        
        self.conn.commit()
        print("✅ Database tables initialized")
    
    # =========================================================================
    # STRATEGY OPERATIONS
    # =========================================================================
    
    def save_strategy(self, strategy_dict: Dict):
        """Save or update a strategy"""
        cursor = self.conn.cursor()
        
        cursor.execute("""
            INSERT OR REPLACE INTO strategies (id, name, description, asset, timeframe, config_json, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """, (
            strategy_dict['id'],
            strategy_dict['name'],
            strategy_dict['description'],
            strategy_dict.get('asset', 'XAUUSD'),
            strategy_dict.get('timeframe', '5m'),
            json.dumps(strategy_dict)
        ))
        
        self.conn.commit()
        print(f"💾 Strategy saved: {strategy_dict['name']}")
    
    def get_strategy(self, strategy_id: str) -> Optional[Dict]:
        """Get a strategy by ID"""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM strategies WHERE id = ?", (strategy_id,))
        row = cursor.fetchone()
        
        if row:
            return dict(row)
        return None
    
    def get_all_strategies(self) -> List[Dict]:
        """Get all strategies"""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM strategies ORDER BY name")
        return [dict(row) for row in cursor.fetchall()]
    
    def delete_strategy(self, strategy_id: str) -> bool:
        """Delete a strategy"""
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM strategies WHERE id = ?", (strategy_id,))
        self.conn.commit()
        return cursor.rowcount > 0
    
    # =========================================================================
    # BACKTEST OPERATIONS
    # =========================================================================
    
    def save_backtest(self, results, strategy_id: str, data_range: str, initial_capital: float):
        """Save backtest results"""
        cursor = self.conn.cursor()
        
        # Save backtest record
        cursor.execute("""
            INSERT INTO backtests (
                strategy_id, data_range, initial_capital, final_capital,
                total_trades, win_rate, profit_factor, sharpe_ratio,
                max_drawdown, total_pnl_pips, results_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            strategy_id,
            data_range,
            initial_capital,
            initial_capital * (1 + results.total_pnl_percent / 100),
            results.total_trades,
            results.win_rate,
            results.profit_factor,
            results.sharpe_ratio,
            results.max_drawdown_percent,
            results.total_pnl_pips,
            json.dumps({
                'avg_win_pips': results.avg_win_pips,
                'avg_loss_pips': results.avg_loss_pips,
                'largest_win_pips': results.largest_win_pips,
                'largest_loss_pips': results.largest_loss_pips,
                'expectancy': results.expectancy,
                'avg_trades_per_day': results.avg_trades_per_day,
            })
        ))
        
        backtest_id = cursor.lastrowid
        
        # Save individual trades
        for trade in results.trades:
            cursor.execute("""
                INSERT INTO trades (
                    strategy_id, backtest_id, entry_date, exit_date,
                    direction, entry_price, exit_price, pnl_pips,
                    pnl_percent, entry_reason, exit_reason, commission
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                strategy_id,
                backtest_id,
                trade.entry_date.isoformat() if hasattr(trade.entry_date, 'isoformat') else str(trade.entry_date),
                trade.exit_date.isoformat() if hasattr(trade.exit_date, 'isoformat') else str(trade.exit_date),
                trade.direction,
                trade.entry_price,
                trade.exit_price,
                trade.pnl_pips,
                trade.pnl_percent,
                trade.entry_reason,
                trade.exit_reason,
                trade.commission
            ))
        
        self.conn.commit()
        print(f"💾 Backtest saved (ID: {backtest_id}, {results.total_trades} trades)")
        return backtest_id
    
    def get_backtest_history(self, strategy_id: Optional[str] = None, limit: int = 10) -> List[Dict]:
        """Get backtest history"""
        cursor = self.conn.cursor()
        
        if strategy_id:
            cursor.execute("""
                SELECT * FROM backtests 
                WHERE strategy_id = ? 
                ORDER BY test_date DESC 
                LIMIT ?
            """, (strategy_id, limit))
        else:
            cursor.execute("""
                SELECT * FROM backtests 
                ORDER BY test_date DESC 
                LIMIT ?
            """, (limit,))
        
        return [dict(row) for row in cursor.fetchall()]
    
    def get_trades(self, backtest_id: int) -> List[Dict]:
        """Get trades for a specific backtest"""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM trades WHERE backtest_id = ?", (backtest_id,))
        return [dict(row) for row in cursor.fetchall()]
    
    def get_all_trades(self, strategy_id: Optional[str] = None) -> List[Dict]:
        """Get all trades, optionally filtered by strategy"""
        cursor = self.conn.cursor()
        
        if strategy_id:
            cursor.execute("SELECT * FROM trades WHERE strategy_id = ? ORDER BY entry_date", (strategy_id,))
        else:
            cursor.execute("SELECT * FROM trades ORDER BY entry_date")
        
        return [dict(row) for row in cursor.fetchall()]
    
    # =========================================================================
    # PERFORMANCE TRACKING
    # =========================================================================
    
    def log_performance(self, date: str, strategy_id: str, equity: float, 
                       daily_pnl: float, trades_count: int, 
                       win_count: int, loss_count: int):
        """Log daily performance"""
        cursor = self.conn.cursor()
        
        cursor.execute("""
            INSERT OR REPLACE INTO performance (
                date, strategy_id, equity, daily_pnl, trades_count,
                win_count, loss_count
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (date, strategy_id, equity, daily_pnl, trades_count, win_count, loss_count))
        
        self.conn.commit()
    
    def get_performance_history(self, days: int = 30) -> List[Dict]:
        """Get performance history for last N days"""
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT * FROM performance 
            ORDER BY date DESC 
            LIMIT ?
        """, (days,))
        return [dict(row) for row in cursor.fetchall()]
    
    # =========================================================================
    # STATISTICS
    # =========================================================================
    
    def get_statistics(self) -> Dict:
        """Get overall database statistics"""
        cursor = self.conn.cursor()
        
        stats = {}
        
        # Total strategies
        cursor.execute("SELECT COUNT(*) as count FROM strategies")
        stats['total_strategies'] = cursor.fetchone()['count']
        
        # Total backtests
        cursor.execute("SELECT COUNT(*) as count FROM backtests")
        stats['total_backtests'] = cursor.fetchone()['count']
        
        # Total trades
        cursor.execute("SELECT COUNT(*) as count FROM trades")
        stats['total_trades'] = cursor.fetchone()['count']
        
        # Best strategy by win rate
        cursor.execute("""
            SELECT strategy_id, win_rate, total_trades, profit_factor
            FROM backtests 
            WHERE total_trades >= 10
            ORDER BY win_rate DESC 
            LIMIT 1
        """)
        best = cursor.fetchone()
        if best:
            stats['best_win_rate'] = {
                'strategy_id': best['strategy_id'],
                'win_rate': best['win_rate'],
                'trades': best['total_trades']
            }
        
        # Best strategy by profit factor
        cursor.execute("""
            SELECT strategy_id, profit_factor, total_trades
            FROM backtests 
            WHERE total_trades >= 10
            ORDER BY profit_factor DESC 
            LIMIT 1
        """)
        best_pf = cursor.fetchone()
        if best_pf:
            stats['best_profit_factor'] = {
                'strategy_id': best_pf['strategy_id'],
                'profit_factor': best_pf['profit_factor'],
                'trades': best_pf['total_trades']
            }
        
        return stats
    
    def clear_all(self):
        """Clear all data from database (for testing)"""
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM trades")
        cursor.execute("DELETE FROM backtests")
        cursor.execute("DELETE FROM performance")
        cursor.execute("DELETE FROM strategies")
        self.conn.commit()
        print("🗑️ Database cleared")


def demo():
    """Demonstrate database functionality"""
    print("=" * 60)
    print("🗄️ DATABASE MODULE - Demo")
    print("=" * 60)
    
    # Initialize
    db = Database()
    
    # Clear for demo
    db.clear_all()
    
    # Save a sample strategy
    sample_strategy = {
        'id': 'ema_crossover_gold',
        'name': 'EMA Crossover Gold Scalping',
        'description': 'Classic 9/21 EMA crossover strategy for gold',
        'asset': 'XAUUSD',
        'timeframe': '5m',
        'risk_management': {
            'stop_loss_pips': 10,
            'take_profit_pips': 15,
            'max_daily_trades': 10
        }
    }
    db.save_strategy(sample_strategy)
    
    # Get all strategies
    print("\n📋 All Strategies:")
    for s in db.get_all_strategies():
        print(f"   - {s['name']}")
    
    # Get statistics
    stats = db.get_statistics()
    print(f"\n📊 Database Statistics: {stats}")
    
    print("\n✅ Database module ready!")


if __name__ == "__main__":
    demo()