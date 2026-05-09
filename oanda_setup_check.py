#!/usr/bin/env python3
"""
OANDA SETUP CHECK
=================
Helps you verify your OANDA practice API token and find your account ID.

Run after adding OANDA_API_TOKEN to .env:
    python3 oanda_setup_check.py
"""

from bot.oanda_connection import OandaConnector, setup_instructions
import config.settings as config


if not config.OANDA_API_TOKEN:
    print(setup_instructions())
    raise SystemExit(1)

# Account ID is not required to list accounts, only token.
oanda = OandaConnector(account_id='placeholder')

try:
    accounts = oanda.get_accounts()
    print('✅ OANDA token works.')
    print('\nAccounts connected to this token:')
    for account in accounts:
        print(f"  - {account.get('id')} | tags: {account.get('tags', [])}")

    if not config.OANDA_ACCOUNT_ID or config.OANDA_ACCOUNT_ID == 'your_oanda_practice_account_id_here':
        print('\nCopy one account ID into .env as:')
        print('OANDA_ACCOUNT_ID=the_account_id_here')
    else:
        real = OandaConnector()
        summary = real.get_account_summary()
        print('\n✅ Account ID works.')
        print(f"Balance: {summary.get('balance')} | NAV: {summary.get('NAV')} | Currency: {summary.get('currency')}")
        price = real.get_price()
        print(f"{real.instrument} price: bid {price['bid']} | ask {price['ask']} | mid {price['mid']}")
except Exception as e:
    print('❌ OANDA setup failed:')
    print(e)
