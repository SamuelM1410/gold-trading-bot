# ============================================================================
# TRADING BOT CONFIGURATION
# ============================================================================
# Edit this file to customize your trading bot settings.
# Secrets are loaded from environment variables or a local .env file.

from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parents[1]


def load_local_env():
    """Load .env without requiring python-dotenv."""
    env_path = BASE_DIR / '.env'
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


try:
    from dotenv import load_dotenv
    load_dotenv(BASE_DIR / '.env')
except ImportError:
    load_local_env()


def env_float(name: str, default: float) -> float:
    """Read a float from environment with a safe default."""
    try:
        return float(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def env_int(name: str, default: int) -> int:
    """Read an int from environment with a safe default."""
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default

# --------------------------------------------------------------------------
# GENERAL SETTINGS
# --------------------------------------------------------------------------
BOT_NAME = "Gold Trading Bot v1.0"
VERSION = "1.0.0"

# Trading mode: 'simulation' or 'live'
TRADING_MODE = os.getenv('TRADING_MODE', 'simulation').lower()

# Initial capital (USD)
INITIAL_CAPITAL = env_float('INITIAL_CAPITAL', 10000.0)

# --------------------------------------------------------------------------
# ASSET SETTINGS
# --------------------------------------------------------------------------
# Asset to trade
ASSET = os.getenv('ASSET', 'XAUUSD')  # Gold vs US Dollar
SYMBOL = os.getenv('SYMBOL', 'GC=F')  # Yahoo Finance ticker

# Default timeframe for data fetching
DEFAULT_TIMEFRAME = os.getenv('DEFAULT_TIMEFRAME', '5m')  # Options: '1m', '5m', '15m', '1h', '4h', '1d'

# --------------------------------------------------------------------------
# DATA SETTINGS
# --------------------------------------------------------------------------
# Number of days of historical data to fetch
HISTORY_DAYS = env_int('HISTORY_DAYS', 30)

# Data source: 'yfinance' (free) or 'mock' (for testing)
DATA_SOURCE = os.getenv('DATA_SOURCE', 'yfinance')

# --------------------------------------------------------------------------
# BACKTESTING SETTINGS
# --------------------------------------------------------------------------
# Spread in pips (2 pips for gold is realistic)
SPREAD_PIPS = env_float('SPREAD_PIPS', 2.0)

# Commission per lot (0 for simulation)
COMMISSION = env_float('COMMISSION', 0.0)

# Slippage in pips
SLIPPAGE_PIPS = env_float('SLIPPAGE_PIPS', 0.5)

# --------------------------------------------------------------------------
# TRADING SETTINGS
# --------------------------------------------------------------------------
# Default position size (lots)
DEFAULT_POSITION_SIZE = env_float('DEFAULT_POSITION_SIZE', 0.01)  # 0.01 lot = $1 per pip

# Maximum simultaneous positions
MAX_POSITIONS = env_int('MAX_POSITIONS', 1)

# Maximum trades per day
MAX_DAILY_TRADES = env_int('MAX_DAILY_TRADES', 10)

# Maximum daily loss (% of capital)
MAX_DAILY_LOSS = env_float('MAX_DAILY_LOSS', 2.0)  # 2%

# --------------------------------------------------------------------------
# STRATEGY SETTINGS
# --------------------------------------------------------------------------
# Default strategy to use
DEFAULT_STRATEGY = os.getenv('DEFAULT_STRATEGY', 'ema_crossover_gold')

# Session filter: None, 'london', 'ny', 'london_ny_overlap'
SESSION_FILTER = os.getenv('SESSION_FILTER', 'london_ny_overlap')
if SESSION_FILTER and SESSION_FILTER.lower() in {'none', 'null', 'off'}:
    SESSION_FILTER = None

# Minimum confluence (confirmations) required
MIN_CONFLUENCE = env_int('MIN_CONFLUENCE', 2)

# --------------------------------------------------------------------------
# EXCHANGE API SETTINGS (for live trading)
# --------------------------------------------------------------------------
# Set these in .env for testnet/paper trading. Never commit real keys.
BINANCE_API_KEY = os.getenv('BINANCE_API_KEY', '')
BINANCE_API_SECRET = os.getenv('BINANCE_API_SECRET', '')
BINANCE_TESTNET = os.getenv('BINANCE_TESTNET', 'true').lower() in {'1', 'true', 'yes', 'on'}

# OANDA demo/practice API (recommended on Mac for XAUUSD demo trading)
OANDA_API_TOKEN = os.getenv('OANDA_API_TOKEN', '')
OANDA_ACCOUNT_ID = os.getenv('OANDA_ACCOUNT_ID', '')
OANDA_ENV = os.getenv('OANDA_ENV', 'practice').lower()  # practice or live
OANDA_INSTRUMENT = os.getenv('OANDA_INSTRUMENT', 'XAU_USD')
OANDA_DEFAULT_UNITS = env_int('OANDA_DEFAULT_UNITS', 1)

# --------------------------------------------------------------------------
# RISK MANAGEMENT
# --------------------------------------------------------------------------
# Default stop loss (pips)
DEFAULT_STOP_LOSS = env_float('DEFAULT_STOP_LOSS', 10.0)

# Default take profit (pips)
DEFAULT_TAKE_PROFIT = env_float('DEFAULT_TAKE_PROFIT', 15.0)

# Risk per trade (% of capital)
RISK_PER_TRADE = env_float('RISK_PER_TRADE', 1.0)  # 1%

# Maximum risk per day (% of capital)
MAX_RISK_DAILY = env_float('MAX_RISK_DAILY', 3.0)  # 3%

# --------------------------------------------------------------------------
# NOTIFICATIONS (optional)
# --------------------------------------------------------------------------
# Enable Telegram notifications
# TELEGRAM_BOT_TOKEN = 'your_bot_token'
# TELEGRAM_CHAT_ID = 'your_chat_id'

# Enable email notifications
# EMAIL_ENABLED = False
# SMTP_SERVER = 'smtp.gmail.com'
# SMTP_PORT = 587
# EMAIL_USERNAME = 'your_email@gmail.com'
# EMAIL_PASSWORD = 'your_app_password'
# EMAIL_TO = 'recipient@example.com'

# --------------------------------------------------------------------------
# DATABASE SETTINGS
# --------------------------------------------------------------------------
DATABASE_PATH = str(BASE_DIR / 'database' / 'trading_bot.db')
DATA_DIR = BASE_DIR / 'data'
ANALYSIS_DIR = BASE_DIR / 'analysis'
LOG_DIR = BASE_DIR / 'logs'

# --------------------------------------------------------------------------
# LOGGING SETTINGS
# --------------------------------------------------------------------------
LOG_LEVEL = 'INFO'  # DEBUG, INFO, WARNING, ERROR
LOG_FILE = str(LOG_DIR / 'bot.log')

# ============================================================================
# ADVANCED SETTINGS (for power users)
# ============================================================================

# EMA settings
EMA_FAST = 9
EMA_SLOW = 21
EMA_TREND = 200

# RSI settings
RSI_PERIOD = 14
RSI_OVERBOUGHT = 70
RSI_OVERSOLD = 30

# MACD settings
MACD_FAST = 12
MACD_SLOW = 26
MACD_SIGNAL = 9

# ATR settings
ATR_PERIOD = 14

# Bollinger Bands settings
BB_PERIOD = 20
BB_STD = 2

# --------------------------------------------------------------------------
# Sessions (UTC time)
# --------------------------------------------------------------------------
LONDON_SESSION = {'start': 8, 'end': 12}
NY_SESSION = {'start': 13, 'end': 17}
ASIA_SESSION = {'start': 0, 'end': 9}