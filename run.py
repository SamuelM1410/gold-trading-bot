#!/usr/bin/env python3
"""
================================================================================
🥇 GOLD TRADING BOT - MAIN RUNNER
================================================================================

Welcome to your AI-powered gold trading system!

This bot will:
1. Fetch real XAUUSD (Gold) data from Yahoo Finance
2. Store and manage trading strategies in a database
3. Backtest multiple strategies against historical data
4. Find the most profitable strategy
5. Run the bot in live or simulation mode

Usage:
    python run.py

Author: Samuel + AI Assistant
Version: 1.0.0
================================================================================
"""

import os
import sys
import pandas as pd

# Add project to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data.fetcher import DataFetcher
from strategies.definitions import get_all_strategies, get_strategy_by_id
from backtesting.engine import Backtester
from database.manager import Database
from analysis.reporter import Analyzer
import config.settings as config


def print_header():
    """Print the banner"""
    print("\n" + "=" * 60)
    print("🥇  GOLD TRADING BOT  🥇")
    print("=" * 60)
    print("📊 XAUUSD Strategy Analyzer & Automated Trader")
    print("-" * 60)
    print(f"   Version: {config.VERSION}")
    print(f"   Mode: {config.TRADING_MODE.upper()}")
    print(f"   Capital: ${config.INITIAL_CAPITAL:,.2f}")
    print("=" * 60)


def print_menu():
    """Print the main menu"""
    print("\n📋  MENU OPTIONS:")
    print("-" * 40)
    print("  [1] 📥  Fetch Gold Data")
    print("  [2] 📊  List Available Strategies")
    print("  [3] 🔬  Backtest Single Strategy")
    print("  [4] 🏆  Compare All Strategies")
    print("  [5] 📈  View Analysis Reports")
    print("  [6] 🗄️  View Database")
    print("  [7] 🤖  Run Live Bot (Simulation)")
    print("  [0] 🚪  Exit")
    print("-" * 40)


def option_fetch_data():
    """Fetch and prepare gold data"""
    print("\n📥 FETCHING GOLD DATA...")
    print("-" * 40)
    
    fetcher = DataFetcher()
    
    # Fetch 5-minute data
    print("\nFetching 5-minute chart data (7 days)...")
    df_5m = fetcher.get_gold_data('5m', days=7)
    
    # Add indicators
    df_5m = fetcher.add_indicators(df_5m)
    df_5m = fetcher.get_session_info(df_5m)
    
    # Save to file
    config.DATA_DIR.mkdir(exist_ok=True)
    df_5m_path = config.DATA_DIR / 'gold_5m.csv'
    df_5m.to_csv(df_5m_path)
    print(f"✅ 5-minute data saved to {df_5m_path}!")
    
    # Fetch hourly data
    print("\nFetching hourly data (30 days)...")
    df_1h = fetcher.get_gold_data('1h', days=30)
    df_1h = fetcher.add_indicators(df_1h)
    df_1h_path = config.DATA_DIR / 'gold_1h.csv'
    df_1h.to_csv(df_1h_path)
    print(f"✅ Hourly data saved to {df_1h_path}!")
    
    print("\n📊 Sample data (last 5 rows):")
    print(df_5m.tail())
    
    return df_5m


def option_list_strategies():
    """List all available strategies"""
    print("\n📊 AVAILABLE STRATEGIES")
    print("-" * 40)
    
    strategies = get_all_strategies()
    
    for i, strategy in enumerate(strategies, 1):
        rm = strategy.risk_management
        print(f"\n{i}. {strategy.name}")
        print(f"   ID: {strategy.id}")
        print(f"   Asset: {strategy.asset} | Timeframe: {strategy.timeframe}")
        print(f"   Stop Loss: {rm.stop_loss_pips} pips | Take Profit: {rm.take_profit_pips} pips")
        print(f"   Session: {strategy.session_filter or 'All Sessions'}")
        print(f"   Min Confluence: {strategy.min_confluence}")
        print(f"   Description: {strategy.description[:80]}...")
    
    print(f"\n✅ Total: {len(strategies)} strategies")
    return strategies


def option_backtest_single():
    """Run backtest on a single strategy"""
    print("\n🔬 BACKTEST SINGLE STRATEGY")
    print("-" * 40)
    
    strategies = get_all_strategies()
    
    # List strategies
    print("\nSelect strategy:")
    for i, strategy in enumerate(strategies, 1):
        print(f"   {i}. {strategy.name}")
    
    # Get user choice
    try:
        choice = int(input("\nEnter number (default 1): ") or "1")
        if choice < 1 or choice > len(strategies):
            choice = 1
    except:
        choice = 1
    
    selected_strategy = strategies[choice - 1]
    
    # Fetch data
    print(f"\n📥 Fetching data for {selected_strategy.timeframe} chart...")
    fetcher = DataFetcher()
    df = fetcher.get_gold_data(selected_strategy.timeframe, days=14)
    df = fetcher.add_indicators(df)
    df = fetcher.get_session_info(df)
    
    # Run backtest
    print(f"\n🔬 Running backtest: {selected_strategy.name}")
    bt = Backtester(
        spread_pips=config.SPREAD_PIPS,
        commission_per_lot=config.COMMISSION,
        slippage_pips=config.SLIPPAGE_PIPS,
    )
    results = bt.run(selected_strategy, df, initial_capital=config.INITIAL_CAPITAL)
    
    # Save to database
    print("\n💾 Saving results to database...")
    db = Database()
    db.save_strategy(selected_strategy.to_dict())
    db.save_backtest(results, selected_strategy.id, "14 days", config.INITIAL_CAPITAL)
    
    # Generate report
    analyzer = Analyzer()
    analyzer.print_report(results)
    
    # Plot equity curve
    chart_path = config.ANALYSIS_DIR / f"equity_{selected_strategy.id}.html"
    analyzer.plot_equity_curve(results, title=f"Equity Curve: {selected_strategy.name}", save_path=str(chart_path))
    
    return results


def option_compare_strategies():
    """Compare all strategies using each strategy's own timeframe."""
    print("\n🏆 COMPARING ALL STRATEGIES")
    print("-" * 40)
    print("📌 Each strategy will be tested on its own timeframe.")
    
    strategies = get_all_strategies()
    fetcher = DataFetcher()
    bt = Backtester(
        spread_pips=config.SPREAD_PIPS,
        commission_per_lot=config.COMMISSION,
        slippage_pips=config.SLIPPAGE_PIPS,
    )
    
    days_by_timeframe = {
        '1m': 7,
        '5m': 7,
        '15m': 14,
        '1h': 30,
        '4h': 60,
        '1d': 365,
    }
    data_cache = {}
    results_list = []
    
    for strategy in strategies:
        try:
            days = days_by_timeframe.get(strategy.timeframe, 14)
            cache_key = (strategy.timeframe, days)
            
            if cache_key not in data_cache:
                print(f"\n📥 Fetching {strategy.timeframe} gold data ({days} days)...")
                df = fetcher.get_gold_data(strategy.timeframe, days=days)
                df = fetcher.add_indicators(df)
                df = fetcher.get_session_info(df)
                data_cache[cache_key] = df
            else:
                df = data_cache[cache_key]
            
            result = bt.run(strategy, df, initial_capital=config.INITIAL_CAPITAL)
            results_list.append({
                'Strategy': strategy.name,
                'Strategy ID': strategy.id,
                'Timeframe': strategy.timeframe,
                'Days Tested': days,
                'Total Trades': result.total_trades,
                'Tradable': result.total_trades > 0,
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
    
    comparison_df = pd.DataFrame(results_list)
    if not comparison_df.empty:
        comparison_df = comparison_df.sort_values(['Tradable', 'Profit %'], ascending=[False, False])
        print("\n📊 Strategy Rankings (tradable strategies first):")
        print(comparison_df.to_string(index=False))
    
    # Save results
    config.ANALYSIS_DIR.mkdir(exist_ok=True)
    comparison_path = config.ANALYSIS_DIR / 'strategy_comparison.csv'
    comparison_df.to_csv(comparison_path, index=False)
    print(f"\n💾 Comparison saved to {comparison_path}")
    
    # Highlight winner only among strategies that actually opened trades.
    tradable_df = comparison_df[comparison_df['Total Trades'] > 0] if not comparison_df.empty else pd.DataFrame()
    if not tradable_df.empty:
        best = tradable_df.iloc[0]
        print(f"\n🏆 BEST TRADABLE STRATEGY: {best['Strategy']}")
        print(f"   Return: {best['Profit %']:.2f}%")
        print(f"   Win Rate: {best['Win Rate %']:.1f}%")
        print(f"   Profit Factor: {best['Profit Factor']:.2f}")
        if best['Profit %'] <= 0:
            print("   ⚠️ Best tradable strategy is still losing. Do not trade live.")
    else:
        print("\n⚠️ No strategy opened trades. We need to loosen/fix strategy rules.")
    
    return comparison_df


def option_view_analysis():
    """View analysis reports"""
    print("\n📈 ANALYSIS REPORTS")
    print("-" * 40)
    
    # Check for saved data
    files = [
        ('strategy_comparison.csv', 'Strategy Comparison'),
        ('equity_ema_crossover_gold.html', 'EMA Crossover Equity Curve'),
    ]
    
    print("\nAvailable reports:")
    for i, (file, desc) in enumerate(files, 1):
        path = config.ANALYSIS_DIR / file
        if path.exists():
            print(f"   {i}. {desc} - ✅ Saved")
        else:
            print(f"   {i}. {desc} - ⚠️ Not available")
    
    # Show database stats
    print("\n📊 Database Statistics:")
    db = Database()
    stats = db.get_statistics()
    print(f"   Strategies: {stats.get('total_strategies', 0)}")
    print(f"   Backtests: {stats.get('total_backtests', 0)}")
    print(f"   Total Trades: {stats.get('total_trades', 0)}")
    
    if 'best_win_rate' in stats:
        bw = stats['best_win_rate']
        print(f"   Best Win Rate: {bw['strategy_id']} ({bw['win_rate']:.1f}%)")
    
    return stats


def option_view_database():
    """View database contents"""
    print("\n🗄️ DATABASE BROWSER")
    print("-" * 40)
    
    db = Database()
    
    # Get all strategies
    print("\n📋 Strategies in Database:")
    strategies = db.get_all_strategies()
    if strategies:
        for s in strategies:
            print(f"   - {s['name']} ({s['id']})")
    else:
        print("   (empty)")
    
    # Get backtest history
    print("\n📊 Recent Backtests:")
    history = db.get_backtest_history(limit=5)
    if history:
        for h in history:
            print(f"   [{h['test_date'][:10]}] {h['strategy_id']} - "
                  f"Trades: {h['total_trades']}, Win Rate: {h['win_rate']:.1f}%")
    else:
        print("   (empty)")
    
    # Get statistics
    print("\n📈 Statistics:")
    stats = db.get_statistics()
    print(f"   Total Strategies: {stats.get('total_strategies', 0)}")
    print(f"   Total Backtests: {stats.get('total_backtests', 0)}")
    print(f"   Total Trades: {stats.get('total_trades', 0)}")


def option_run_bot():
    """Run the trading bot in simulation mode"""
    print("\n🤖 RUNNING TRADING BOT (SIMULATION)")
    print("-" * 40)
    
    from bot.trader import TradingBot
    
    # Initialize bot
    bot = TradingBot(
        mode='simulation',
        initial_capital=config.INITIAL_CAPITAL
    )
    
    # Fetch data
    print("\n📥 Fetching live data...")
    fetcher = DataFetcher()
    df = fetcher.get_gold_data('5m', days=3)
    df = fetcher.add_indicators(df)
    df = fetcher.get_session_info(df)
    
    # Get strategy
    strategy = get_strategy_by_id(config.DEFAULT_STRATEGY)
    if not strategy:
        strategy = get_all_strategies()[0]
    
    print(f"📊 Using strategy: {strategy.name}")
    
    # Run backtest
    print("\n🔬 Running simulation...")
    bt = Backtester(
        spread_pips=config.SPREAD_PIPS,
        commission_per_lot=config.COMMISSION,
        slippage_pips=config.SLIPPAGE_PIPS,
    )
    results = bt.run(strategy, df, initial_capital=config.INITIAL_CAPITAL)
    
    # Show results
    analyzer = Analyzer()
    analyzer.print_report(results)
    
    # Simulate live mode
    print("\n🤖 Simulating live trading...")
    print("(This shows how the bot would execute in real-time)")
    
    for i in range(min(10, len(results.trades))):
        trade = results.trades[i]
        print(f"   Trade {i+1}: {trade.direction.upper()} @ {trade.entry_price:.2f} "
              f"| PnL: {trade.pnl_pips:+.1f} pips")
    
    return results


def main():
    """Main program loop"""
    os.system('clear' if os.name == 'posix' else 'cls')
    
    print_header()
    
    while True:
        print_menu()
        
        try:
            choice = input("\n🎯 Enter your choice: ").strip()
        except KeyboardInterrupt:
            print("\n\n👋 Goodbye!")
            break
        
        if choice == '0':
            print("\n👋 Goodbye! Good luck trading! 🥇")
            break
        
        try:
            if choice == '1':
                option_fetch_data()
            elif choice == '2':
                option_list_strategies()
            elif choice == '3':
                option_backtest_single()
            elif choice == '4':
                option_compare_strategies()
            elif choice == '5':
                option_view_analysis()
            elif choice == '6':
                option_view_database()
            elif choice == '7':
                option_run_bot()
            else:
                print("❌ Invalid option. Please try again.")
        except Exception as e:
            print(f"\n❌ Error: {e}")
            import traceback
            traceback.print_exc()
        
        input("\n⏎ Press Enter to continue...")


if __name__ == "__main__":
    main()