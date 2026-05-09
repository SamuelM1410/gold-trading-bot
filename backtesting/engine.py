#!/usr/bin/env python3
"""
BACKTESTING MODULE
==================
Tests trading strategies against historical data.

Features:
- Multi-strategy comparison
- Commission/spread simulation
- Performance metrics (Sharpe, max drawdown, etc.)
- Visual charts

Usage:
    from backtesting import Backtester
    
    bt = Backtester()
    results = bt.run(strategy, data, initial_capital=10000)
"""

import pandas as pd
import numpy as np
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from strategies.definitions import Strategy, get_strategy_by_id
import warnings

warnings.filterwarnings('ignore')


@dataclass
class Trade:
    """Single trade record"""
    entry_date: datetime
    entry_price: float
    exit_date: datetime
    exit_price: float
    direction: str  # 'long' or 'short'
    pnl_pips: float
    pnl_percent: float
    commission: float
    strategy: str
    entry_reason: str
    exit_reason: str


@dataclass
class BacktestResults:
    """Complete backtest results"""
    strategy_id: str
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    total_pnl_pips: float
    total_pnl_percent: float
    avg_win_pips: float
    avg_loss_pips: float
    max_drawdown_pips: float
    max_drawdown_percent: float
    sharpe_ratio: float
    profit_factor: float
    avg_trades_per_day: float
    largest_win_pips: float
    largest_loss_pips: float
    expectancy: float  # Pips per trade
    trades: List[Trade]
    equity_curve: pd.DataFrame


class Backtester:
    """Backtesting engine for trading strategies"""
    
    def __init__(
        self,
        spread_pips: float = 2.0,  # Default 2 pip spread for gold
        commission_per_lot: float = 0.0,  # Commission per standard lot
        slippage_pips: float = 0.5  # Average slippage
    ):
        """
        Initialize backtester
        
        Args:
            spread_pips: Bid/ask spread in pips (2 pip default for gold)
            commission_per_lot: Commission per lot traded
            slippage_pips: Average slippage on execution
        """
        self.spread_pips = spread_pips
        self.commission = commission_per_lot
        self.slippage = slippage_pips
        
        print(f"📊 Backtester initialized (Spread: {spread_pips} pips)")
    
    def run(
        self,
        strategy: Strategy,
        data: pd.DataFrame,
        initial_capital: float = 10000.0,
        position_size: float = 0.01  # 0.01 lots (micro)
    ) -> BacktestResults:
        """
        Run backtest for a strategy on historical data
        
        Args:
            strategy: Strategy object to test
            data: DataFrame with OHLC data + indicators
            initial_capital: Starting capital
            position_size: Lot size per trade
        
        Returns:
            BacktestResults with all performance metrics
        """
        print(f"\n🔬 Running backtest: {strategy.name}")
        print(f"   Data points: {len(data)}")
        print(f"   Capital: ${initial_capital:,.2f}")
        print("-" * 50)
        
        # Initialize tracking variables
        trades = []
        equity = [initial_capital]
        dates = [data.index[0]]
        
        capital = initial_capital
        position = None  # Current open position
        daily_trades = 0
        daily_loss = 0
        
        # Get strategy parameters
        rm = strategy.risk_management
        
        # Iterate through data
        for i in range(1, len(data)):
            row = data.iloc[i]
            prev_row = data.iloc[i-1]
            
            current_time = data.index[i]
            
            # Check for new day
            if i > 1 and current_time.date() != data.index[i-1].date():
                daily_trades = 0
                daily_loss = 0
            
            # Skip if session filter is active and not matching
            if strategy.session_filter:
                if 'Session' not in data.columns:
                    pass  # No session filter available
                elif strategy.session_filter == 'london_ny_overlap':
                    if data.iloc[i]['Session'] not in ['London', 'NY_Overlap']:
                        continue
                elif strategy.session_filter == 'ny':
                    if data.iloc[i]['Session'] != 'NY':
                        continue
            
            # ============================================================
            # ENTRY LOGIC
            # ============================================================
            if position is None:
                pip_value = position_size / 0.01
                daily_loss_percent = (daily_loss * pip_value) / initial_capital * 100
                if daily_loss_percent >= rm.max_daily_loss:
                    continue

                # Check entry conditions
                signal = self._check_entry(strategy, prev_row, row)
                
                if signal:
                    # Apply spread + slippage (entry price adjusted)
                    entry_price = row['Close']
                    execution_cost = (self.spread_pips + self.slippage) * 0.01  # Gold pip convention
                    if signal == 'long':
                        entry_price += execution_cost
                    else:
                        entry_price -= execution_cost
                    
                    position = {
                        'direction': signal,
                        'entry_date': current_time,
                        'entry_price': entry_price,
                        'entry_reason': self._get_entry_reason(strategy, signal),
                    }
                    
                    daily_trades += 1
                    
                    # Check if max daily trades exceeded
                    if daily_trades > rm.max_daily_trades:
                        position = None
                        continue
            
            # ============================================================
            # EXIT LOGIC
            # ============================================================
            elif position:
                exit_reason = None
                exit_price = row['Close']
                
                # Calculate PnL in pips including realistic exit cost
                execution_cost = (self.spread_pips + self.slippage) * 0.01
                if position['direction'] == 'long':
                    exit_price -= execution_cost
                    pnl_pips = (exit_price - position['entry_price']) * 100  # Convert to pips
                    sl_price = position['entry_price'] - rm.stop_loss_pips * 0.01
                    tp_price = position['entry_price'] + rm.take_profit_pips * 0.01
                else:
                    exit_price += execution_cost
                    pnl_pips = (position['entry_price'] - exit_price) * 100
                    sl_price = position['entry_price'] + rm.stop_loss_pips * 0.01
                    tp_price = position['entry_price'] - rm.take_profit_pips * 0.01
                
                # Check stop loss
                if position['direction'] == 'long' and row['Low'] <= sl_price:
                    exit_reason = 'stop_loss'
                    exit_price = sl_price
                    pnl_pips = -rm.stop_loss_pips
                elif position['direction'] == 'short' and row['High'] >= sl_price:
                    exit_reason = 'stop_loss'
                    exit_price = sl_price
                    pnl_pips = -rm.stop_loss_pips
                
                # Check take profit
                elif position['direction'] == 'long' and row['High'] >= tp_price:
                    exit_reason = 'take_profit'
                    exit_price = tp_price
                    pnl_pips = rm.take_profit_pips
                elif position['direction'] == 'short' and row['Low'] <= tp_price:
                    exit_reason = 'take_profit'
                    exit_price = tp_price
                    pnl_pips = rm.take_profit_pips
                
                # Check opposite signal exit only if SL/TP did not already trigger.
                # This prevents a later signal from overwriting a protective stop.
                if exit_reason is None:
                    opposite_signal = self._check_entry(strategy, prev_row, row)
                    if opposite_signal and opposite_signal != position['direction']:
                        exit_reason = 'signal'
                        # Exit at current price with spread + slippage
                        execution_cost = (self.spread_pips + self.slippage) * 0.01
                        if position['direction'] == 'long':
                            exit_price = row['Close'] - execution_cost
                            pnl_pips = (exit_price - position['entry_price']) * 100
                        else:
                            exit_price = row['Close'] + execution_cost
                            pnl_pips = (position['entry_price'] - exit_price) * 100
                
                # Execute exit if triggered
                if exit_reason:
                    trade = Trade(
                        entry_date=position['entry_date'],
                        entry_price=position['entry_price'],
                        exit_date=current_time,
                        exit_price=exit_price,
                        direction=position['direction'],
                        pnl_pips=pnl_pips,
                        pnl_percent=(pnl_pips / position['entry_price']) * 100,
                        commission=self.commission * position_size,
                        strategy=strategy.id,
                        entry_reason=position['entry_reason'],
                        exit_reason=exit_reason
                    )
                    trades.append(trade)
                    
                    # Update capital. Project convention: 0.01 lot ≈ $1 per pip.
                    pip_value = position_size / 0.01
                    commission_cost = self.commission * position_size
                    capital += (pnl_pips * pip_value) - commission_cost
                    
                    # Track daily loss
                    if pnl_pips < 0:
                        daily_loss += abs(pnl_pips)
                    
                    # Check max daily loss
                    if rm.max_daily_loss > 0:
                        daily_loss_percent = (daily_loss * pip_value) / initial_capital * 100
                        if daily_loss_percent >= rm.max_daily_loss:
                            print(f"⚠️ Max daily loss reached ({daily_loss_percent:.1f}%)")
                            # Close all positions
                            position = None
                    
                    position = None
                    equity.append(capital)
                    dates.append(current_time)
            
            # Safety check for capital
            if capital <= 0:
                print("❌ Capital depleted!")
                break
        
        # Close any open position at the end
        if position:
            last_row = data.iloc[-1]
            exit_price = last_row['Close']
            if position['direction'] == 'long':
                pnl_pips = (exit_price - position['entry_price']) * 100
            else:
                pnl_pips = (position['entry_price'] - exit_price) * 100
            
            trade = Trade(
                entry_date=position['entry_date'],
                entry_price=position['entry_price'],
                exit_date=data.index[-1],
                exit_price=exit_price,
                direction=position['direction'],
                pnl_pips=pnl_pips,
                pnl_percent=(pnl_pips / position['entry_price']) * 100,
                commission=self.commission * position_size,
                strategy=strategy.id,
                entry_reason=position['entry_reason'],
                exit_reason='end_of_data'
            )
            trades.append(trade)
            commission_cost = self.commission * position_size
            capital += (pnl_pips * (position_size / 0.01)) - commission_cost
        
        # Calculate results
        results = self._calculate_results(
            strategy.id,
            trades,
            equity,
            dates,
            initial_capital,
            capital
        )
        
        # Print summary
        self._print_results(results)
        
        return results
    
    def _check_entry(self, strategy: Strategy, prev_row: pd.Series, row: pd.Series) -> Optional[str]:
        """Check if entry conditions are met"""
        for entry_rule in strategy.entry_rules:
            # EMA Crossover detection
            if 'fast_ema_crosses_above_slow_ema' in entry_rule.condition:
                if prev_row['EMA_9'] <= prev_row['EMA_21'] and row['EMA_9'] > row['EMA_21']:
                    # Check confirmations
                    confirmations = self._check_confirmations(entry_rule, prev_row, row)
                    if confirmations >= entry_rule.min_confirmations:
                        return 'long'
            
            elif 'fast_ema_crosses_below_slow_ema' in entry_rule.condition:
                if prev_row['EMA_9'] >= prev_row['EMA_21'] and row['EMA_9'] < row['EMA_21']:
                    confirmations = self._check_confirmations(entry_rule, prev_row, row)
                    if confirmations >= entry_rule.min_confirmations:
                        return 'short'
            
            # RSI levels
            elif 'rsi_below_30' in entry_rule.condition:
                if row['RSI'] < 30:
                    confirmations = self._check_confirmations(entry_rule, prev_row, row)
                    if confirmations >= entry_rule.min_confirmations:
                        return 'long'
            
            elif 'rsi_above_70' in entry_rule.condition:
                if row['RSI'] > 70:
                    confirmations = self._check_confirmations(entry_rule, prev_row, row)
                    if confirmations >= entry_rule.min_confirmations:
                        return 'short'

            # MACD trend following
            elif 'macd_histogram_positive' in entry_rule.condition:
                if prev_row.get('MACD_Histogram', 0) <= 0 and row.get('MACD_Histogram', 0) > 0:
                    confirmations = self._check_confirmations(entry_rule, prev_row, row)
                    if confirmations >= entry_rule.min_confirmations:
                        return 'long'

            elif 'macd_histogram_negative' in entry_rule.condition:
                if prev_row.get('MACD_Histogram', 0) >= 0 and row.get('MACD_Histogram', 0) < 0:
                    confirmations = self._check_confirmations(entry_rule, prev_row, row)
                    if confirmations >= entry_rule.min_confirmations:
                        return 'short'

            # Support/resistance breakouts
            elif 'breakout_above_resistance' in entry_rule.condition:
                resistance = row.get('Resistance_20')
                prev_resistance = prev_row.get('Resistance_20')
                if pd.notna(resistance) and pd.notna(prev_resistance):
                    if prev_row['Close'] <= prev_resistance and row['Close'] > resistance:
                        confirmations = self._check_confirmations(entry_rule, prev_row, row)
                        if confirmations >= entry_rule.min_confirmations:
                            return 'long'

            elif 'breakout_below_support' in entry_rule.condition:
                support = row.get('Support_20')
                prev_support = prev_row.get('Support_20')
                if pd.notna(support) and pd.notna(prev_support):
                    if prev_row['Close'] >= prev_support and row['Close'] < support:
                        confirmations = self._check_confirmations(entry_rule, prev_row, row)
                        if confirmations >= entry_rule.min_confirmations:
                            return 'short'

            # VWAP bounce/rejection
            elif 'price_bounces_from_vwap' in entry_rule.condition:
                if pd.notna(row.get('VWAP')) and pd.notna(prev_row.get('VWAP')):
                    if prev_row['Low'] <= prev_row['VWAP'] and row['Close'] > row['VWAP'] and row['Close'] > row['Open']:
                        confirmations = self._check_confirmations(entry_rule, prev_row, row)
                        if confirmations >= entry_rule.min_confirmations:
                            return 'long'

            elif 'price_rejected_from_vwap' in entry_rule.condition:
                if pd.notna(row.get('VWAP')) and pd.notna(prev_row.get('VWAP')):
                    if prev_row['High'] >= prev_row['VWAP'] and row['Close'] < row['VWAP'] and row['Close'] < row['Open']:
                        confirmations = self._check_confirmations(entry_rule, prev_row, row)
                        if confirmations >= entry_rule.min_confirmations:
                            return 'short'
        
        return None
    
    def _check_confirmations(self, entry_rule, prev_row: pd.Series, row: pd.Series) -> int:
        """Check how many confirmations are present"""
        count = 0
        
        for conf in entry_rule.confirmation:
            if conf == 'engulfing_candle':
                # Bullish engulfing
                if row['Close'] > row['Open'] and prev_row['Close'] < prev_row['Open']:
                    if row['Close'] > prev_row['Open'] and row['Open'] < prev_row['Close']:
                        count += 1
                # Bearish engulfing
                elif row['Close'] < row['Open'] and prev_row['Close'] > prev_row['Open']:
                    if row['Close'] < prev_row['Open'] and row['Open'] > prev_row['Close']:
                        count += 1
            
            elif conf == 'rsi_above_50':
                if row['RSI'] > 50:
                    count += 1
            
            elif conf == 'rsi_below_50':
                if row['RSI'] < 50:
                    count += 1
            
            elif conf == 'price_above_ema200':
                if row['Close'] > row['EMA_200']:
                    count += 1
            
            elif conf == 'price_below_ema200':
                if row['Close'] < row['EMA_200']:
                    count += 1
            
            elif conf == 'bullish_candle':
                if row['Close'] > row['Open']:
                    count += 1
            
            elif conf == 'bearish_candle':
                if row['Close'] < row['Open']:
                    count += 1
            
            elif conf == 'candle_close_above':
                if pd.notna(row.get('Resistance_20')) and row['Close'] > row['Resistance_20']:
                    count += 1
            
            elif conf == 'candle_close_below':
                if pd.notna(row.get('Support_20')) and row['Close'] < row['Support_20']:
                    count += 1
            
            elif conf == 'volume_surge':
                if pd.notna(row.get('Volume_MA')) and row['Volume'] > row['Volume_MA'] * 1.2:
                    count += 1
            
            elif conf == 'ema_alignment':
                if (row.get('EMA_9', row['Close']) > row.get('EMA_21', row['Close'])) or (row.get('EMA_9', row['Close']) < row.get('EMA_21', row['Close'])):
                    count += 1
            
            elif conf == 'rsi_50_to_70':
                if 50 <= row.get('RSI', 0) <= 70:
                    count += 1
            
            elif conf == 'rsi_30_to_50':
                if 30 <= row.get('RSI', 100) <= 50:
                    count += 1
            
            elif conf == 'ema_cross_above':
                if prev_row.get('EMA_9', 0) <= prev_row.get('EMA_21', 0) and row.get('EMA_9', 0) > row.get('EMA_21', 0):
                    count += 1
            
            elif conf == 'ema_cross_below':
                if prev_row.get('EMA_9', 0) >= prev_row.get('EMA_21', 0) and row.get('EMA_9', 0) < row.get('EMA_21', 0):
                    count += 1
            
            elif conf == 'price_above_ema50':
                if row['Close'] > row['EMA_50']:
                    count += 1
            
            elif conf == 'price_below_ema50':
                if row['Close'] < row['EMA_50']:
                    count += 1
            
            elif conf == 'volume_increase':
                if row['Volume'] > row['Volume_MA']:
                    count += 1
        
        return count
    
    def _get_entry_reason(self, strategy: Strategy, direction: str) -> str:
        """Get human-readable entry reason"""
        for rule in strategy.entry_rules:
            if direction == 'long' and 'above' in rule.condition:
                return rule.condition
            elif direction == 'short' and 'below' in rule.condition:
                return rule.condition
        return 'signal'
    
    def _calculate_results(
        self,
        strategy_id: str,
        trades: List[Trade],
        equity: List[float],
        dates: List[datetime],
        initial_capital: float,
        final_capital: float
    ) -> BacktestResults:
        """Calculate all performance metrics"""
        
        if not trades:
            return BacktestResults(
                strategy_id=strategy_id,
                total_trades=0,
                winning_trades=0,
                losing_trades=0,
                win_rate=0,
                total_pnl_pips=0,
                total_pnl_percent=0,
                avg_win_pips=0,
                avg_loss_pips=0,
                max_drawdown_pips=0,
                max_drawdown_percent=0,
                sharpe_ratio=0,
                profit_factor=0,
                avg_trades_per_day=0,
                largest_win_pips=0,
                largest_loss_pips=0,
                expectancy=0,
                trades=[],
                equity_curve=pd.DataFrame()
            )
        
        # Basic stats
        total_trades = len(trades)
        winning_trades = [t for t in trades if t.pnl_pips > 0]
        losing_trades = [t for t in trades if t.pnl_pips < 0]
        
        win_rate = len(winning_trades) / total_trades * 100 if total_trades > 0 else 0
        
        total_pnl = sum(t.pnl_pips for t in trades)
        
        # Average win/loss
        avg_win = np.mean([t.pnl_pips for t in winning_trades]) if winning_trades else 0
        avg_loss = abs(np.mean([t.pnl_pips for t in losing_trades])) if losing_trades else 0
        
        # Largest win/loss
        largest_win = max([t.pnl_pips for t in trades]) if trades else 0
        largest_loss = min([t.pnl_pips for t in trades]) if trades else 0
        
        # Profit factor
        gross_profit = sum(t.pnl_pips for t in winning_trades) if winning_trades else 0
        gross_loss = abs(sum(t.pnl_pips for t in losing_trades)) if losing_trades else 0
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else 0
        
        # Expectancy
        expectancy = total_pnl / total_trades if total_trades > 0 else 0
        
        # Drawdown calculation
        equity_series = pd.Series(equity)
        running_max = equity_series.cummax()
        drawdown = equity_series - running_max
        max_drawdown_dollars = abs(drawdown.min()) if len(drawdown) > 0 else 0
        max_drawdown_percent = max_drawdown_dollars / initial_capital * 100
        
        # Sharpe ratio (simplified)
        if len(trades) > 1:
            returns = [t.pnl_percent for t in trades]
            sharpe = np.mean(returns) / np.std(returns) * np.sqrt(252) if np.std(returns) > 0 else 0
        else:
            sharpe = 0
        
        # Avg trades per day
        if len(dates) > 1:
            days_span = (dates[-1] - dates[0]).days
            avg_trades_per_day = total_trades / max(days_span, 1)
        else:
            avg_trades_per_day = 0
        
        # Create equity curve DataFrame
        equity_curve = pd.DataFrame({
            'Date': dates,
            'Equity': equity
        }).set_index('Date')
        
        return BacktestResults(
            strategy_id=strategy_id,
            total_trades=total_trades,
            winning_trades=len(winning_trades),
            losing_trades=len(losing_trades),
            win_rate=win_rate,
            total_pnl_pips=total_pnl,
            total_pnl_percent=(final_capital - initial_capital) / initial_capital * 100,
            avg_win_pips=avg_win,
            avg_loss_pips=avg_loss,
            max_drawdown_pips=max_drawdown_dollars,
            max_drawdown_percent=max_drawdown_percent,
            sharpe_ratio=sharpe,
            profit_factor=profit_factor,
            avg_trades_per_day=avg_trades_per_day,
            largest_win_pips=largest_win,
            largest_loss_pips=largest_loss,
            expectancy=expectancy,
            trades=trades,
            equity_curve=equity_curve
        )
    
    def _print_results(self, results: BacktestResults):
        """Print backtest results summary"""
        print("\n" + "=" * 50)
        print(f"📊 BACKTEST RESULTS: {results.strategy_id}")
        print("=" * 50)
        print(f"📈 Total Trades: {results.total_trades}")
        print(f"   Wins: {results.winning_trades} | Losses: {results.losing_trades}")
        print(f"   Win Rate: {results.win_rate:.1f}%")
        print()
        print(f"💰 PnL: {results.total_pnl_pips:.1f} pips ({results.total_pnl_percent:.2f}%)")
        print(f"   Avg Win: {results.avg_win_pips:.1f} pips")
        print(f"   Avg Loss: {results.avg_loss_pips:.1f} pips")
        print(f"   Largest Win: {results.largest_win_pips:.1f} pips")
        print(f"   Largest Loss: {results.largest_loss_pips:.1f} pips")
        print()
        print(f"📉 Risk Metrics:")
        print(f"   Max Drawdown: ${results.max_drawdown_pips:.2f} ({results.max_drawdown_percent:.2f}%)")
        print(f"   Profit Factor: {results.profit_factor:.2f}")
        print(f"   Sharpe Ratio: {results.sharpe_ratio:.2f}")
        print(f"   Expectancy: {results.expectancy:.2f} pips/trade")
        print()
        print(f"📅 Activity: {results.avg_trades_per_day:.1f} trades/day")
        print("=" * 50)
    
    def compare_strategies(
        self,
        strategies: List[Strategy],
        data: pd.DataFrame,
        initial_capital: float = 10000
    ) -> pd.DataFrame:
        """
        Compare multiple strategies on the same data
        
        Returns:
            DataFrame with comparison metrics
        """
        print("\n" + "=" * 60)
        print("🏆 STRATEGY COMPARISON")
        print("=" * 60)
        
        results_list = []
        
        for strategy in strategies:
            try:
                result = self.run(strategy, data, initial_capital)
                
                results_list.append({
                    'Strategy': strategy.name,
                    'Total Trades': result.total_trades,
                    'Win Rate %': result.win_rate,
                    'Total PnL (pips)': result.total_pnl_pips,
                    'Profit %': result.total_pnl_percent,
                    'Profit Factor': result.profit_factor,
                    'Max Drawdown %': result.max_drawdown_percent,
                    'Sharpe Ratio': result.sharpe_ratio,
                    'Expectancy': result.expectancy,
                    'Avg Trades/Day': result.avg_trades_per_day,
                })
            except Exception as e:
                print(f"❌ Error testing {strategy.name}: {e}")
        
        # Create comparison DataFrame
        if results_list:
            comparison_df = pd.DataFrame(results_list)
            comparison_df = comparison_df.sort_values('Profit %', ascending=False)
            
            print("\n📊 Strategy Rankings (by Profit):")
            print(comparison_df.to_string(index=False))
            
            return comparison_df
        
        return pd.DataFrame()


def quick_test():
    """Quick test of the backtesting engine"""
    print("=" * 60)
    print("🔬 BACKTESTING MODULE - Quick Test")
    print("=" * 60)
    
    # Import required modules
    from data.fetcher import DataFetcher
    from strategies.definitions import get_all_strategies
    
    # Initialize
    fetcher = DataFetcher()
    
    # Get data
    print("\n📥 Fetching gold data...")
    df = fetcher.get_gold_data('5m', days=7)
    df = fetcher.add_indicators(df)
    df = fetcher.get_session_info(df)
    
    # Run backtest on EMA strategy
    strategies = get_all_strategies()
    ema_strategy = next((s for s in strategies if s.id == 'ema_crossover_gold'), None)
    
    if ema_strategy:
        bt = Backtester(spread_pips=2.0)
        results = bt.run(ema_strategy, df, initial_capital=10000)
    
    print("\n✅ Backtest module ready!")


if __name__ == "__main__":
    quick_test()