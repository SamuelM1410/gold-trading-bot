#!/usr/bin/env python3
"""
BINANCE CONNECTION MODULE
=========================
Secure Binance Spot Testnet connector for paper/demo trading.

Important:
- API keys are read from environment variables or .env.
- Do not hardcode real credentials in source code.
- Keep BINANCE_TESTNET=true until the strategy has months of reliable paper results.
"""

from typing import Dict, Optional
import warnings

try:
    import config.settings as config
except Exception:
    config = None

warnings.filterwarnings('ignore')


class BinanceConnector:
    """Small wrapper around python-binance for spot testnet/demo trading."""

    TESTNET_API_URL = 'https://testnet.binance.vision/api'

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_secret: Optional[str] = None,
        testnet: Optional[bool] = None,
    ):
        self.api_key = api_key or (config.BINANCE_API_KEY if config else '')
        self.api_secret = api_secret or (config.BINANCE_API_SECRET if config else '')
        self.testnet = (config.BINANCE_TESTNET if config else True) if testnet is None else testnet

        try:
            from binance.client import Client
        except ImportError as exc:
            raise ImportError(
                "python-binance is not installed. Run: pip install python-binance"
            ) from exc

        self.client = Client(self.api_key, self.api_secret)
        if self.testnet:
            # Public python-binance clients use this attribute for REST calls.
            self.client.API_URL = self.TESTNET_API_URL

        mode = 'Testnet/Paper' if self.testnet else 'REAL LIVE'
        print(f"✅ Binance {mode} client ready")

    def has_credentials(self) -> bool:
        """Return True when API key + secret are configured."""
        return bool(self.api_key and self.api_secret)

    def _require_credentials(self) -> bool:
        """Validate credentials before private/account endpoints."""
        if self.has_credentials():
            return True

        print("❌ Missing Binance API keys.")
        print("   1) Create Spot Testnet keys: https://testnet.binance.vision/")
        print("   2) Copy .env.example to .env")
        print("   3) Set BINANCE_API_KEY and BINANCE_API_SECRET")
        return False

    def test_connection(self) -> bool:
        """Test public market data and, if configured, private account access."""
        print("\n" + "=" * 50)
        print("🔗 BINANCE CONNECTION TEST")
        print("=" * 50)
        print(f"Mode: {'TESTNET / fake money' if self.testnet else 'LIVE / real money'}")

        # Test public market data first; this works without credentials.
        print("\n📊 Market Prices:")
        btc_price = self.get_price('BTCUSDT')
        if btc_price:
            print(f"   BTC/USDT: ${btc_price:,.2f}")
        else:
            print("   BTC/USDT: unavailable")

        eth_price = self.get_price('ETHUSDT')
        if eth_price:
            print(f"   ETH/USDT: ${eth_price:,.2f}")

        # Test private account only when keys exist.
        if not self._require_credentials():
            print("=" * 50)
            return False

        try:
            account = self.client.get_account()
            print("\n✅ Account: Connected!")
            print(f"   Account Type: {account.get('accountType', 'spot')}")

            print("\n💰 Balances:")
            has_balance = False
            for balance in account['balances']:
                free = float(balance['free'])
                locked = float(balance['locked'])
                total = free + locked
                if total > 0:
                    print(f"   {balance['asset']}: {total:.6f}")
                    has_balance = True

            if not has_balance:
                print("   (No testnet funds yet — use the Binance testnet faucet.)")

            print("=" * 50)
            return True
        except Exception as e:
            print(f"❌ Account Error: {e}")
            print("=" * 50)
            return False

    def get_balance(self) -> Dict:
        """Get non-zero balances from account."""
        if not self._require_credentials():
            return {}

        try:
            account = self.client.get_account()
            balances = {}
            for balance in account['balances']:
                free = float(balance['free'])
                locked = float(balance['locked'])
                if free + locked > 0:
                    balances[balance['asset']] = {
                        'free': free,
                        'locked': locked,
                        'total': free + locked,
                    }
            return balances
        except Exception as e:
            print(f"❌ Balance error: {e}")
            return {}

    def get_usdt_balance(self) -> float:
        """Get available USDT balance."""
        balances = self.get_balance()
        return balances.get('USDT', {}).get('free', 0.0)

    def get_price(self, symbol: str = 'BTCUSDT') -> float:
        """Get current public ticker price."""
        try:
            ticker = self.client.get_symbol_ticker(symbol=symbol)
            return float(ticker['price'])
        except Exception as e:
            print(f"❌ Price error for {symbol}: {e}")
            return 0.0

    def buy(self, symbol: str = 'BTCUSDT', quantity: float = 0.001):
        """Buy crypto using a market order on testnet/live account."""
        if not self._require_credentials():
            return None

        try:
            print(f"📤 BUY: {quantity} {symbol}")
            order = self.client.order_market(symbol=symbol, side='BUY', quantity=quantity)
            print("✅ Order executed!")
            print(f"   Order ID: {order['orderId']}")
            print(f"   Status: {order['status']}")
            print(f"   Executed Qty: {order['executedQty']}")
            return order
        except Exception as e:
            print(f"❌ Buy failed: {e}")
            return None

    def sell(self, symbol: str = 'BTCUSDT', quantity: float = 0.001):
        """Sell crypto using a market order on testnet/live account."""
        if not self._require_credentials():
            return None

        try:
            print(f"📤 SELL: {quantity} {symbol}")
            order = self.client.order_market(symbol=symbol, side='SELL', quantity=quantity)
            print("✅ Order executed!")
            print(f"   Order ID: {order['orderId']}")
            print(f"   Status: {order['status']}")
            print(f"   Executed Qty: {order['executedQty']}")
            return order
        except Exception as e:
            print(f"❌ Sell failed: {e}")
            return None

    def get_positions(self, symbol: str = 'BTCUSDT') -> Dict:
        """Get trade history for a symbol."""
        if not self._require_credentials():
            return {'trades': [], 'count': 0}

        try:
            trades = self.client.get_my_trades(symbol=symbol)
            return {'trades': trades, 'count': len(trades)}
        except Exception as e:
            print(f"❌ Trade history error: {e}")
            return {'trades': [], 'count': 0}


def demo_trading():
    """Demo connection test."""
    print("\n" + "=" * 60)
    print("🤖 BINANCE BOT - DEMO TRADING")
    print("=" * 60)

    connector = BinanceConnector(testnet=True)
    connector.test_connection()

    print("\n💡 Safe next commands after adding testnet funds:")
    print("   connector.buy('BTCUSDT', 0.001)")
    print("   connector.sell('BTCUSDT', 0.001)")
    print("\n⚠️ Keep BINANCE_TESTNET=true. This should be fake money only.")


if __name__ == "__main__":
    demo_trading()
