#!/usr/bin/env python3
"""
STRATEGIES MODULE
=================
Contains all trading strategies with:
- Entry/Exit rules
- Indicators configuration
- Risk management parameters
- Historical performance data

Add new strategies here to test them against real data!
"""

from dataclasses import dataclass
from typing import List, Dict, Optional
from datetime import datetime

@dataclass
class Indicator:
    """Technical indicator configuration"""
    name: str
    params: Dict[str, float]
    type: str  # 'moving_average', 'oscillator', 'volatility', 'pattern'

@dataclass
class EntryRule:
    """Entry condition for a trade"""
    condition: str  # e.g., "fast_ema_crosses_above_slow_ema"
    confirmation: List[str]  # Additional confirmations needed
    timeframe: str  # e.g., "5m", "15m"
    min_confirmations: int = 1

@dataclass
class ExitRule:
    """Exit condition for a trade"""
    condition: str
    type: str  # 'stop_loss', 'take_profit', 'signal', 'time_based'

@dataclass
class RiskManagement:
    """Risk management parameters"""
    stop_loss_pips: float
    take_profit_pips: float
    max_daily_trades: int
    max_daily_loss: float  # Percentage
    position_size_type: str  # 'fixed', 'percentage', 'kelly'
    position_size_value: float

@dataclass
class Strategy:
    """Complete trading strategy definition"""
    id: str
    name: str
    description: str
    asset: str  # 'XAUUSD', 'BTC', etc.
    timeframe: str
    indicators: List[Indicator]
    entry_rules: List[EntryRule]
    exit_rules: List[ExitRule]
    risk_management: RiskManagement
    session_filter: Optional[str] = None  # 'london', 'ny', 'london_ny_overlap'
    min_confluence: int = 2  # Minimum confirmations required
    
    def to_dict(self) -> Dict:
        """Convert strategy to dictionary for database storage"""
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'asset': self.asset,
            'timeframe': self.timeframe,
            'indicators': [
                {'name': i.name, 'params': i.params, 'type': i.type}
                for i in self.indicators
            ],
            'entry_rules': [
                {'condition': e.condition, 'confirmation': e.confirmation, 
                 'timeframe': e.timeframe, 'min_confirmations': e.min_confirmations}
                for e in self.entry_rules
            ],
            'exit_rules': [
                {'condition': e.condition, 'type': e.type}
                for e in self.exit_rules
            ],
            'risk_management': {
                'stop_loss_pips': self.risk_management.stop_loss_pips,
                'take_profit_pips': self.risk_management.take_profit_pips,
                'max_daily_trades': self.risk_management.max_daily_trades,
                'max_daily_loss': self.risk_management.max_daily_loss,
                'position_size_type': self.risk_management.position_size_type,
                'position_size_value': self.risk_management.position_size_value,
            },
            'session_filter': self.session_filter,
            'min_confluence': self.min_confluence,
        }


# ============================================================================
# PRE-DEFINED STRATEGIES DATABASE
# ============================================================================

STRATEGIES: Dict[str, Strategy] = {}

# ----------------------------------------------------------------------------
# STRATEGY 1: EMA Crossover (Classic Gold Scalping)
# ----------------------------------------------------------------------------
STRATEGIES['ema_crossover_gold'] = Strategy(
    id='ema_crossover_gold',
    name='EMA Crossover Gold Scalping',
    description='Classic 9/21 EMA crossover with price action confirmation. '
                'Best during London-NY session overlap.',
    asset='XAUUSD',
    timeframe='5m',
    indicators=[
        Indicator(name='EMA', params={'period': 200}, type='moving_average'),
        Indicator(name='EMA', params={'period': 9}, type='moving_average'),
        Indicator(name='EMA', params={'period': 21}, type='moving_average'),
        Indicator(name='RSI', params={'period': 14}, type='oscillator'),
    ],
    entry_rules=[
        EntryRule(
            condition='fast_ema_crosses_above_slow_ema',
            confirmation=['rsi_above_50', 'price_above_ema200', 'bullish_candle'],
            timeframe='5m',
            min_confirmations=2
        ),
        EntryRule(
            condition='fast_ema_crosses_below_slow_ema',
            confirmation=['rsi_below_50', 'price_below_ema200', 'bearish_candle'],
            timeframe='5m',
            min_confirmations=2
        ),
    ],
    exit_rules=[
        ExitRule(condition='opposite_ema_crossover', type='signal'),
        ExitRule(condition='stop_loss_hit', type='stop_loss'),
        ExitRule(condition='take_profit_hit', type='take_profit'),
    ],
    risk_management=RiskManagement(
        stop_loss_pips=10.0,
        take_profit_pips=15.0,  # 1:1.5 RR
        max_daily_trades=10,
        max_daily_loss=2.0,  # 2% max daily loss
        position_size_type='percentage',
        position_size_value=1.0,  # 1% per trade
    ),
    session_filter='london_ny_overlap',
    min_confluence=2,
)

# ----------------------------------------------------------------------------
# STRATEGY 2: RSI Reversal (Mean Reversion)
# ----------------------------------------------------------------------------
STRATEGIES['rsi_reversal_gold'] = Strategy(
    id='rsi_reversal_gold',
    name='RSI Mean Reversion Gold',
    description='RSI oversold/overbought reversal strategy. '
                'Buy when RSI < 30 with bullish candle, sell when RSI > 70.',
    asset='XAUUSD',
    timeframe='15m',
    indicators=[
        Indicator(name='EMA', params={'period': 50}, type='moving_average'),
        Indicator(name='RSI', params={'period': 14}, type='oscillator'),
        Indicator(name='ATR', params={'period': 14}, type='volatility'),
    ],
    entry_rules=[
        EntryRule(
            condition='rsi_below_30',
            confirmation=['bullish_engulfing', 'price_above_ema50'],
            timeframe='15m',
            min_confirmations=2
        ),
        EntryRule(
            condition='rsi_above_70',
            confirmation=['bearish_engulfing', 'price_below_ema50'],
            timeframe='15m',
            min_confirmations=2
        ),
    ],
    exit_rules=[
        ExitRule(condition='rsi_crosses_50', type='signal'),
        ExitRule(condition='stop_loss_hit', type='stop_loss'),
        ExitRule(condition='take_profit_hit', type='take_profit'),
    ],
    risk_management=RiskManagement(
        stop_loss_pips=15.0,
        take_profit_pips=30.0,  # 1:2 RR
        max_daily_trades=5,
        max_daily_loss=3.0,
        position_size_type='percentage',
        position_size_value=2.0,
    ),
    session_filter=None,
    min_confluence=2,
)

# ----------------------------------------------------------------------------
# STRATEGY 3: MACD Trend Following
# ----------------------------------------------------------------------------
STRATEGIES['macd_trend_gold'] = Strategy(
    id='macd_trend_gold',
    name='MACD Trend Following Gold',
    description='MACD histogram crossover with trend filter. '
                'Trade with the 200 EMA trend.',
    asset='XAUUSD',
    timeframe='1h',
    indicators=[
        Indicator(name='EMA', params={'period': 200}, type='moving_average'),
        Indicator(name='MACD', params={'fast': 12, 'slow': 26, 'signal': 9}, type='oscillator'),
        Indicator(name='Volume', params={}, type='volume'),
    ],
    entry_rules=[
        EntryRule(
            condition='macd_histogram_positive',
            confirmation=['price_above_ema200', 'volume_increase'],
            timeframe='1h',
            min_confirmations=2
        ),
        EntryRule(
            condition='macd_histogram_negative',
            confirmation=['price_below_ema200', 'volume_increase'],
            timeframe='1h',
            min_confirmations=2
        ),
    ],
    exit_rules=[
        ExitRule(condition='macd_histogram_reverses', type='signal'),
        ExitRule(condition='stop_loss_hit', type='stop_loss'),
        ExitRule(condition='take_profit_hit', type='take_profit'),
    ],
    risk_management=RiskManagement(
        stop_loss_pips=50.0,
        take_profit_pips=100.0,  # 1:2 RR
        max_daily_trades=3,
        max_daily_loss=2.0,
        position_size_type='percentage',
        position_size_value=2.0,
    ),
    session_filter='london_ny_overlap',
    min_confluence=2,
)

# ----------------------------------------------------------------------------
# STRATEGY 4: Support/Resistance Breakout
# ----------------------------------------------------------------------------
STRATEGIES['sr_breakout_gold'] = Strategy(
    id='sr_breakout_gold',
    name='Support/Resistance Breakout Gold',
    description='Breakout trading at key support/resistance levels. '
                'Wait for liquidity sweep and confirmed breakout.',
    asset='XAUUSD',
    timeframe='5m',
    indicators=[
        Indicator(name='EMA', params={'period': 20}, type='moving_average'),
        Indicator(name='BollingerBands', params={'period': 20, 'std': 2}, type='volatility'),
    ],
    entry_rules=[
        EntryRule(
            condition='breakout_above_resistance',
            confirmation=['candle_close_above', 'volume_surge', 'ema_alignment'],
            timeframe='5m',
            min_confirmations=2
        ),
        EntryRule(
            condition='breakout_below_support',
            confirmation=['candle_close_below', 'volume_surge', 'ema_alignment'],
            timeframe='5m',
            min_confirmations=2
        ),
    ],
    exit_rules=[
        ExitRule(condition='retest_failed', type='signal'),
        ExitRule(condition='stop_loss_hit', type='stop_loss'),
        ExitRule(condition='take_profit_hit', type='take_profit'),
    ],
    risk_management=RiskManagement(
        stop_loss_pips=12.0,
        take_profit_pips=24.0,  # 1:2 RR
        max_daily_trades=8,
        max_daily_loss=2.0,
        position_size_type='percentage',
        position_size_value=1.0,
    ),
    session_filter='ny',
    min_confluence=2,
)

# ----------------------------------------------------------------------------
# STRATEGY 5: VWAP Scalping (Intraday)
# ----------------------------------------------------------------------------
STRATEGIES['vwap_scalp_gold'] = Strategy(
    id='vwap_scalp_gold',
    name='VWAP Scalping Gold',
    description='Intraday VWAP bounces with momentum confirmation. '
                'Best for fast scalping during high volatility.',
    asset='XAUUSD',
    timeframe='1m',
    indicators=[
        Indicator(name='VWAP', params={}, type='moving_average'),
        Indicator(name='EMA', params={'period': 9}, type='moving_average'),
        Indicator(name='RSI', params={'period': 14}, type='oscillator'),
    ],
    entry_rules=[
        EntryRule(
            condition='price_bounces_from_vwap',
            confirmation=['rsi_50_to_70', 'ema_cross_above'],
            timeframe='1m',
            min_confirmations=2
        ),
        EntryRule(
            condition='price_rejected_from_vwap',
            confirmation=['rsi_30_to_50', 'ema_cross_below'],
            timeframe='1m',
            min_confirmations=2
        ),
    ],
    exit_rules=[
        ExitRule(condition='opposite_vwap_touch', type='signal'),
        ExitRule(condition='stop_loss_hit', type='stop_loss'),
        ExitRule(condition='take_profit_hit', type='take_profit'),
    ],
    risk_management=RiskManagement(
        stop_loss_pips=5.0,
        take_profit_pips=8.0,  # 1:1.6 RR
        max_daily_trades=20,
        max_daily_loss=3.0,
        position_size_type='fixed',
        position_size_value=0.01,  # 0.01 lots
    ),
    session_filter='london_ny_overlap',
    min_confluence=2,
)


def get_all_strategies() -> List[Strategy]:
    """Return all available strategies"""
    return list(STRATEGIES.values())


def get_strategy_by_id(strategy_id: str) -> Optional[Strategy]:
    """Get a specific strategy by ID"""
    return STRATEGIES.get(strategy_id)


def add_strategy(strategy: Strategy):
    """Add a new strategy to the database"""
    STRATEGIES[strategy.id] = strategy


def remove_strategy(strategy_id: str) -> bool:
    """Remove a strategy from the database"""
    if strategy_id in STRATEGIES:
        del STRATEGIES[strategy_id]
        return True
    return False


if __name__ == "__main__":
    print("📋 TRADING STRATEGIES DATABASE")
    print("=" * 50)
    print(f"Total strategies: {len(STRATEGIES)}")
    print()
    
    for strategy in get_all_strategies():
        rm = strategy.risk_management
        print(f"🎯 {strategy.name}")
        print(f"   Asset: {strategy.asset} | Timeframe: {strategy.timeframe}")
        print(f"   SL: {rm.stop_loss_pips} pips | TP: {rm.take_profit_pips} pips")
        print(f"   Sessions: {strategy.session_filter or 'All'}")
        print()