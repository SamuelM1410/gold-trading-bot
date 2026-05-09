#!/usr/bin/env python3
"""
CONNECTION CHECK
================
Run this before building/upgrading anything:

    python3 check_connections.py

It verifies:
- Python package imports
- Free gold data from Yahoo Finance
- Full free-data -> indicators -> backtest pipeline
- Binance public market data
- Binance private testnet account only if .env keys are set
"""

import importlib


def check_imports():
    print("\n1) PACKAGE CHECK")
    print("-" * 40)
    packages = {
        'pandas': 'pandas',
        'numpy': 'numpy',
        'ta': 'ta',
        'yfinance': 'yfinance',
        'plotly': 'plotly',
        'requests': 'requests',
        'python-binance': 'binance',
        'python-dotenv optional': 'dotenv',
    }

    ok = True
    for label, module in packages.items():
        try:
            importlib.import_module(module)
            print(f"✅ {label}")
        except Exception as e:
            if 'optional' in label:
                print(f"⚠️ {label}: {e}")
            else:
                print(f"❌ {label}: {e}")
                ok = False
    return ok


def check_free_data():
    print("\n2) FREE GOLD DATA CHECK - Yahoo Finance")
    print("-" * 40)
    from data.fetcher import DataFetcher

    fetcher = DataFetcher(source='yfinance')
    df = fetcher.get_gold_data('1h', days=5)
    if len(df):
        print(f"✅ Free gold data works: {len(df)} candles")
        print(df.tail(3)[['Open', 'High', 'Low', 'Close', 'Volume']])
        return True

    print("❌ No free gold data returned")
    return False


def check_pipeline():
    print("\n3) BOT PIPELINE CHECK - Data -> Indicators -> Backtest")
    print("-" * 40)
    from data.fetcher import DataFetcher
    from strategies.definitions import get_strategy_by_id
    from backtesting.engine import Backtester
    import config.settings as config

    fetcher = DataFetcher(source='yfinance')
    df = fetcher.get_gold_data('5m', days=7)
    df = fetcher.add_indicators(df)
    df = fetcher.get_session_info(df)
    strategy = get_strategy_by_id(config.DEFAULT_STRATEGY)
    results = Backtester(
        spread_pips=config.SPREAD_PIPS,
        commission_per_lot=config.COMMISSION,
        slippage_pips=config.SLIPPAGE_PIPS,
    ).run(strategy, df, initial_capital=config.INITIAL_CAPITAL)

    print(f"✅ Pipeline works. Trades: {results.total_trades}, PnL: {results.total_pnl_percent:.2f}%")
    if results.total_pnl_percent < 0:
        print("⚠️ Connection works, but strategy performance is bad on this sample. Do not trade live.")
    return True


def check_binance():
    print("\n4) BINANCE CHECK")
    print("-" * 40)
    from bot.binance_connection import BinanceConnector

    bot = BinanceConnector(testnet=True)
    price = bot.get_price('BTCUSDT')
    if price:
        print(f"✅ Binance public market data works: BTCUSDT ${price:,.2f}")
    else:
        print("❌ Binance public market data failed")
        return False

    if not bot.has_credentials():
        print("⚠️ Binance private account skipped: no .env API keys set")
        print("   To test fake-money account:")
        print("   cp .env.example .env")
        print("   add Binance Spot Testnet keys from https://testnet.binance.vision/")
        return True

    account_ok = bot.test_connection()
    if account_ok:
        print("✅ Binance private testnet account works")
    else:
        print("❌ Binance private testnet account failed")
    return account_ok


def main():
    print("=" * 60)
    print("TRADING BOT CONNECTION CHECK")
    print("=" * 60)

    results = [
        check_imports(),
        check_free_data(),
        check_pipeline(),
        check_binance(),
    ]

    print("\n" + "=" * 60)
    if all(results):
        print("✅ OVERALL: connections are working")
    else:
        print("❌ OVERALL: one or more checks failed")
    print("=" * 60)


if __name__ == '__main__':
    main()
