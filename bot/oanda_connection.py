#!/usr/bin/env python3
"""
OANDA CONNECTION MODULE
=======================
Mac-friendly broker/demo connector using OANDA's v20 REST API.

Use practice/demo first:
  OANDA_ENV=practice
  OANDA_INSTRUMENT=XAU_USD

This module does not require MetaTrader or Windows.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List, Optional

import pandas as pd
import requests

try:
    import config.settings as config
except Exception:
    config = None


class OandaConnector:
    """Small OANDA v20 REST wrapper for demo prices, candles, and orders."""

    PRACTICE_URL = 'https://api-fxpractice.oanda.com/v3'
    LIVE_URL = 'https://api-fxtrade.oanda.com/v3'

    GRANULARITY_MAP = {
        '1m': 'M1',
        '5m': 'M5',
        '15m': 'M15',
        '30m': 'M30',
        '1h': 'H1',
        '4h': 'H4',
        '1d': 'D',
    }

    def __init__(
        self,
        api_token: Optional[str] = None,
        account_id: Optional[str] = None,
        environment: Optional[str] = None,
        instrument: Optional[str] = None,
    ):
        self.api_token = api_token or (config.OANDA_API_TOKEN if config else '')
        self.account_id = account_id or (config.OANDA_ACCOUNT_ID if config else '')
        self.environment = (environment or (config.OANDA_ENV if config else 'practice')).lower()
        self.instrument = instrument or (config.OANDA_INSTRUMENT if config else 'XAU_USD')
        self.base_url = self.PRACTICE_URL if self.environment != 'live' else self.LIVE_URL

    def has_credentials(self) -> bool:
        return bool(self.api_token and self.account_id)

    def headers(self) -> Dict[str, str]:
        return {
            'Authorization': f'Bearer {self.api_token}',
            'Content-Type': 'application/json',
        }

    def _request(self, method: str, path: str, **kwargs) -> Dict:
        if not self.api_token:
            raise RuntimeError('Missing OANDA_API_TOKEN in .env')
        url = f'{self.base_url}{path}'
        response = requests.request(method, url, headers=self.headers(), timeout=20, **kwargs)
        if response.status_code >= 400:
            raise RuntimeError(f'OANDA {response.status_code}: {response.text}')
        if not response.text:
            return {}
        return response.json()

    def get_accounts(self) -> List[Dict]:
        """List accounts available for this token."""
        data = self._request('GET', '/accounts')
        return data.get('accounts', [])

    def get_account_summary(self) -> Dict:
        """Get balance, NAV, margin, and PnL summary."""
        if not self.account_id:
            raise RuntimeError('Missing OANDA_ACCOUNT_ID in .env')
        data = self._request('GET', f'/accounts/{self.account_id}/summary')
        return data.get('account', {})

    def get_instruments(self) -> List[Dict]:
        """Get tradable instruments for this account."""
        if not self.account_id:
            raise RuntimeError('Missing OANDA_ACCOUNT_ID in .env')
        data = self._request('GET', f'/accounts/{self.account_id}/instruments')
        return data.get('instruments', [])

    def get_price(self, instrument: Optional[str] = None) -> Dict:
        """Get current bid/ask/mid price."""
        if not self.account_id:
            raise RuntimeError('Missing OANDA_ACCOUNT_ID in .env')
        instrument = instrument or self.instrument
        data = self._request(
            'GET',
            f'/accounts/{self.account_id}/pricing',
            params={'instruments': instrument},
        )
        prices = data.get('prices', [])
        if not prices:
            raise RuntimeError(f'No OANDA price returned for {instrument}')
        price = prices[0]
        bid = float(price['bids'][0]['price'])
        ask = float(price['asks'][0]['price'])
        return {
            'instrument': instrument,
            'bid': bid,
            'ask': ask,
            'mid': (bid + ask) / 2,
            'time': price.get('time'),
            'tradeable': price.get('tradeable', False),
        }

    def get_candles(
        self,
        instrument: Optional[str] = None,
        timeframe: str = '5m',
        count: int = 300,
    ) -> pd.DataFrame:
        """Fetch candles and return a DataFrame compatible with the bot."""
        instrument = instrument or self.instrument
        granularity = self.GRANULARITY_MAP.get(timeframe, 'M5')
        data = self._request(
            'GET',
            f'/instruments/{instrument}/candles',
            params={
                'count': count,
                'granularity': granularity,
                'price': 'M',
            },
        )

        rows = []
        for candle in data.get('candles', []):
            if not candle.get('complete'):
                # Ignore incomplete candle for cleaner signals.
                continue
            mid = candle['mid']
            rows.append({
                'Date': pd.to_datetime(candle['time']),
                'Open': float(mid['o']),
                'High': float(mid['h']),
                'Low': float(mid['l']),
                'Close': float(mid['c']),
                'Volume': int(candle.get('volume', 0)),
            })

        df = pd.DataFrame(rows)
        if df.empty:
            return df
        df = df.set_index('Date').sort_index()
        return df

    def get_open_trades(self) -> List[Dict]:
        """Return open trades."""
        if not self.account_id:
            raise RuntimeError('Missing OANDA_ACCOUNT_ID in .env')
        data = self._request('GET', f'/accounts/{self.account_id}/openTrades')
        return data.get('trades', [])

    def place_market_order(
        self,
        side: str,
        units: int = 1,
        instrument: Optional[str] = None,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
    ) -> Dict:
        """Place a demo/practice market order."""
        if not self.account_id:
            raise RuntimeError('Missing OANDA_ACCOUNT_ID in .env')
        if self.environment == 'live':
            raise RuntimeError('Refusing live OANDA order. Use OANDA_ENV=practice for demo testing.')

        instrument = instrument or self.instrument
        signed_units = abs(int(units)) if side.lower() == 'buy' else -abs(int(units))
        order = {
            'order': {
                'type': 'MARKET',
                'instrument': instrument,
                'units': str(signed_units),
                'timeInForce': 'FOK',
                'positionFill': 'DEFAULT',
            }
        }
        if stop_loss is not None:
            order['order']['stopLossOnFill'] = {'price': f'{stop_loss:.3f}'}
        if take_profit is not None:
            order['order']['takeProfitOnFill'] = {'price': f'{take_profit:.3f}'}

        return self._request('POST', f'/accounts/{self.account_id}/orders', json=order)

    def close_trade(self, trade_id: str) -> Dict:
        """Close an open trade by ID."""
        if not self.account_id:
            raise RuntimeError('Missing OANDA_ACCOUNT_ID in .env')
        if self.environment == 'live':
            raise RuntimeError('Refusing live OANDA trade close. Use OANDA_ENV=practice.')
        return self._request('PUT', f'/accounts/{self.account_id}/trades/{trade_id}/close')


def setup_instructions() -> str:
    return (
        'OANDA is not configured yet. Create a free practice account, then add to .env:\n'
        'OANDA_ENV=practice\n'
        'OANDA_API_TOKEN=your_token_here\n'
        'OANDA_ACCOUNT_ID=your_account_id_here\n'
        'OANDA_INSTRUMENT=XAU_USD\n'
    )


if __name__ == '__main__':
    oanda = OandaConnector()
    if not oanda.has_credentials():
        print(setup_instructions())
    else:
        print('Accounts:', oanda.get_accounts())
        print('Summary:', oanda.get_account_summary())
        print('Price:', oanda.get_price())
        print(oanda.get_candles(count=5).tail())
