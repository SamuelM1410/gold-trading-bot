#!/usr/bin/env python3
"""
BINANCE DEMO TRADE
==================
Interactive Spot Testnet script for fake-money trading.

Setup:
  1. cp .env.example .env
  2. Add BINANCE_API_KEY and BINANCE_API_SECRET from https://testnet.binance.vision/
  3. Keep BINANCE_TESTNET=true
  4. python demo_trade.py
"""

from bot.binance_connection import BinanceConnector


print("=" * 50)
print("🤖 BINANCE TESTNET DEMO TRADE")
print("=" * 50)
print("⚠️ This script is designed for TESTNET / fake money only.")

bot = BinanceConnector(testnet=True)
bot.test_connection()

btc_price = bot.get_price('BTCUSDT')
if btc_price:
    print(f"\n📊 Current BTC Price: ${btc_price:,.2f}")

while True:
    print("\n" + "=" * 50)
    print("💰 DEMO TRADING OPTIONS:")
    print("=" * 50)
    print("1. Buy 0.001 BTC (fake money)")
    print("2. Sell 0.001 BTC (fake money)")
    print("3. Check balance")
    print("4. Show BTC price")
    print("5. Exit")
    print("=" * 50)

    choice = input("\nChoose option (1-5): ").strip()

    if choice == "1":
        print("\n📤 Buying 0.001 BTC...")
        bot.buy('BTCUSDT', 0.001)

    elif choice == "2":
        print("\n📤 Selling 0.001 BTC...")
        bot.sell('BTCUSDT', 0.001)

    elif choice == "3":
        print("\n💰 Your Balances:")
        balances = bot.get_balance()
        if balances:
            for asset, data in balances.items():
                print(f"   {asset}: {data['total']:.6f}")
        else:
            print("   No balances available or credentials missing.")

    elif choice == "4":
        price = bot.get_price('BTCUSDT')
        print(f"\n📊 BTC Price: ${price:,.2f}" if price else "\n❌ Price unavailable")

    elif choice == "5":
        print("\n👋 Goodbye!")
        break

    else:
        print("\n❌ Invalid option")

print("\n✅ Script complete!")
