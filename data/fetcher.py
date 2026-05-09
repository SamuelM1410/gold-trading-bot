#!/usr/bin/env python3
"""
DATA MODULE
===========
Fetches real XAUUSD (Gold) market data from free APIs.

Sources:
- Yahoo Finance (yfinance) - free, no API key needed
- Alpha Vantage - free tier available
- Mock data generator for testing

Usage:
    from data import DataFetcher
    
    fetcher = DataFetcher()
    df = fetcher.get_gold_data('1h', days=30)
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Optional, Tuple
import warnings

try:
    import config.settings as config
except Exception:
    config = None

warnings.filterwarnings('ignore')


class DataFetcher:
    """Fetches and processes XAUUSD market data"""
    
    def __init__(self, source=None):
        self.source = source or (config.DATA_SOURCE if config else 'yfinance')
        self.yf = None
        if self.source != 'mock':
            self._setup_connections()
    
    def _setup_connections(self):
        """Initialize connection to data source"""
        try:
            import yfinance as yf
            self.yf = yf
            print("✅ Yahoo Finance connection ready")
        except ImportError:
            print("📦 Installing yfinance...")
            import subprocess
            subprocess.run(['pip', 'install', 'yfinance', '-q'])
            import yfinance as yf
            self.yf = yf
    
    def get_gold_data(
        self, 
        timeframe: str = '1h', 
        days: int = 30,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> pd.DataFrame:
        """
        Fetch XAUUSD (Gold) data
        
        Args:
            timeframe: '1m', '5m', '15m', '1h', '1d'
            days: Number of days of historical data
            start_date: Optional start date (YYYY-MM-DD)
            end_date: Optional end date (YYYY-MM-DD)
        
        Returns:
            DataFrame with columns: Date, Open, High, Low, Close, Volume
        """
        # Map timeframe to yfinance interval
        interval_map = {
            '1m': '1m',
            '5m': '5m',
            '15m': '15m',
            '1h': '1h',
            '4h': '4h',
            '1d': '1d'
        }
        
        interval = interval_map.get(timeframe, '1h')
        
        if self.source == 'mock':
            return self._generate_mock_data(days, timeframe)

        # Gold ticker on Yahoo Finance: GC=F (Gold Futures)
        ticker = config.SYMBOL if config else "GC=F"
        
        # Calculate date range
        if start_date is None:
            start = datetime.now() - timedelta(days=days)
            start_date = start.strftime('%Y-%m-%d')
        if end_date is None:
            end_date = datetime.now().strftime('%Y-%m-%d')
        
        print(f"📥 Fetching {ticker} data from {start_date} to {end_date}...")
        
        try:
            # Fetch data
            data = self.yf.download(
                ticker,
                start=start_date,
                end=end_date,
                interval=interval,
                progress=False
            )
            
            if data.empty:
                print("⚠️ No data returned, trying alternative ticker...")
                # Try spot gold
                data = self.yf.download(
                    "XAUUSD=X",
                    start=start_date,
                    end=end_date,
                    interval=interval,
                    progress=False
                )
            
            # Clean and return
            df = self._clean_data(data)
            print(f"✅ Retrieved {len(df)} candles of data")
            return df
            
        except Exception as e:
            print(f"❌ Error fetching data: {e}")
            print("📝 Using mock data for testing...")
            return self._generate_mock_data(days, timeframe)
    
    def _clean_data(self, df: pd.DataFrame) -> pd.DataFrame:
        """Clean and standardize the dataframe"""
        if df.empty:
            return df
        
        # Flatten multi-index columns if present
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = [col[0] for col in df.columns]
        
        # Reset index to have Date as column
        df = df.reset_index()
        
        # Rename columns to standard format
        column_map = {
            'Datetime': 'Date',
            'Timestamp': 'Date',
            'Open': 'Open',
            'High': 'High',
            'Low': 'Low',
            'Close': 'Close',
            'Volume': 'Volume'
        }
        df = df.rename(columns=column_map)
        
        # Ensure numeric types
        for col in ['Open', 'High', 'Low', 'Close', 'Volume']:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors='coerce')
        
        # Remove NaN rows
        df = df.dropna()
        
        # Set Date as index
        df = df.set_index('Date')
        
        # Sort by date
        df = df.sort_index()
        
        return df
    
    def _generate_mock_data(self, days: int, timeframe: str) -> pd.DataFrame:
        """
        Generate realistic mock data for testing
        Used when API is unavailable
        """
        print("🔧 Generating mock gold data...")
        
        # Time intervals
        interval_minutes = {
            '1m': 1,
            '5m': 5,
            '15m': 15,
            '1h': 60,
            '4h': 240,
            '1d': 1440
        }
        
        minutes = interval_minutes.get(timeframe, 60)
        num_candles = (days * 24 * 60) // minutes
        
        # Generate dates
        end_date = datetime.now()
        dates = pd.date_range(end=end_date, periods=num_candles, freq=f'{minutes}T')
        
        # Start price around $3100 (gold price in 2026)
        base_price = 3100.0
        
        # Generate realistic price movements
        np.random.seed(42)  # For reproducibility
        
        returns = np.random.normal(0.0001, 0.002, num_candles)  # Slight upward bias
        prices = base_price * np.exp(np.cumsum(returns))
        
        # Generate OHLC with realistic relationships
        data = []
        for i, (date, close) in enumerate(zip(dates, prices)):
            # Add some volatility
            daily_vol = np.random.uniform(0.001, 0.003)
            
            high = close * (1 + np.random.uniform(0, daily_vol))
            low = close * (1 - np.random.uniform(0, daily_vol))
            open_price = np.random.uniform(low, high)
            
            # Ensure OHLC relationships are valid
            high = max(high, open_price, close)
            low = min(low, open_price, close)
            
            # Volume (higher during NY/London sessions)
            hour = date.hour
            base_volume = 1000
            if 13 <= hour <= 17:  # NY-London overlap
                volume = base_volume * 2
            elif 8 <= hour <= 12:  # London
                volume = base_volume * 1.5
            else:
                volume = base_volume * 0.8
            
            volume = int(volume * np.random.uniform(0.5, 1.5))
            
            data.append({
                'Date': date,
                'Open': round(open_price, 2),
                'High': round(high, 2),
                'Low': round(low, 2),
                'Close': round(close, 2),
                'Volume': volume
            })
        
        df = pd.DataFrame(data)
        df = df.set_index('Date')
        
        print(f"✅ Generated {len(df)} mock candles")
        return df
    
    def add_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add technical indicators to the dataframe"""
        try:
            import ta
        except ImportError:
            print("📦 Installing ta library...")
            import subprocess
            subprocess.run(['pip', 'install', 'ta', '-q'])
            import ta
        
        # Moving Averages
        df['EMA_9'] = ta.trend.EMAIndicator(df['Close'], window=9).ema_indicator()
        df['EMA_21'] = ta.trend.EMAIndicator(df['Close'], window=21).ema_indicator()
        df['EMA_50'] = ta.trend.EMAIndicator(df['Close'], window=50).ema_indicator()
        df['EMA_200'] = ta.trend.EMAIndicator(df['Close'], window=200).ema_indicator()
        
        # RSI
        df['RSI'] = ta.momentum.RSIIndicator(df['Close'], window=14).rsi()
        
        # MACD
        macd = ta.trend.MACD(df['Close'])
        df['MACD'] = macd.macd()
        df['MACD_Signal'] = macd.macd_signal()
        df['MACD_Histogram'] = macd.macd_diff()
        
        # ATR (Average True Range)
        df['ATR'] = ta.volatility.AverageTrueRange(df['High'], df['Low'], df['Close'], window=14).average_true_range()
        
        # Bollinger Bands
        bb = ta.volatility.BollingerBands(df['Close'], window=20, window_dev=2)
        df['BB_Upper'] = bb.bollinger_hband()
        df['BB_Lower'] = bb.bollinger_lband()
        df['BB_Middle'] = bb.bollinger_mavg()
        
        # Volume indicators
        df['Volume_MA'] = df['Volume'].rolling(window=20).mean()
        
        # VWAP (session/day based). Useful for intraday scalping.
        typical_price = (df['High'] + df['Low'] + df['Close']) / 3
        volume = df['Volume'].replace(0, np.nan)
        day_groups = pd.Series(df.index.date, index=df.index)
        cumulative_pv = (typical_price * volume).groupby(day_groups).cumsum()
        cumulative_volume = volume.groupby(day_groups).cumsum()
        df['VWAP'] = cumulative_pv / cumulative_volume
        df['VWAP'] = df['VWAP'].ffill()
        
        # Simple rolling support/resistance levels for breakout testing.
        df['Resistance_20'] = df['High'].rolling(window=20).max().shift(1)
        df['Support_20'] = df['Low'].rolling(window=20).min().shift(1)
        
        print("📊 Added technical indicators")
        return df
    
    def get_session_info(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add session information to the dataframe"""
        df = df.copy()
        
        # Extract hour
        df['Hour'] = df.index.hour
        
        # Define sessions
        df['Session'] = 'Other'
        df.loc[(df['Hour'] >= 8) & (df['Hour'] < 12), 'Session'] = 'London'
        df.loc[(df['Hour'] >= 13) & (df['Hour'] < 17), 'Session'] = 'NY_Overlap'
        df.loc[(df['Hour'] >= 17) & (df['Hour'] < 21), 'Session'] = 'NY'
        
        # Is high volatility period?
        df['High_Volatility'] = df['Session'].isin(['London', 'NY_Overlap'])
        
        # Day of week
        df['DayOfWeek'] = df.index.dayofweek
        
        print("🕐 Added session info")
        return df


def save_data(df: pd.DataFrame, filename: str = 'gold_data.csv'):
    """Save data to CSV file"""
    df.to_csv(filename)
    print(f"💾 Saved {len(df)} rows to {filename}")


def load_data(filename: str = 'gold_data.csv') -> pd.DataFrame:
    """Load data from CSV file"""
    df = pd.read_csv(filename, index_col=0, parse_dates=True)
    print(f"📂 Loaded {len(df)} rows from {filename}")
    return df


# ============================================================================
# DEMO / TESTING
# ============================================================================

if __name__ == "__main__":
    print("=" * 60)
    print("🥇 GOLD DATA FETCHER - Testing")
    print("=" * 60)
    print()
    
    # Initialize fetcher
    fetcher = DataFetcher()
    
    # Fetch 7 days of 5-minute data
    print("\n📥 Fetching 5-minute gold data (7 days)...")
    df_5m = fetcher.get_gold_data('5m', days=7)
    
    # Add indicators
    df_5m = fetcher.add_indicators(df_5m)
    
    # Add session info
    df_5m = fetcher.get_session_info(df_5m)
    
    # Save to file
    output_path = (config.DATA_DIR / 'gold_5m.csv') if config else 'data/gold_5m.csv'
    save_data(df_5m, str(output_path))
    
    print("\n📊 Sample data:")
    print(df_5m.tail(10))
    
    print("\n✅ Data fetching module ready!")