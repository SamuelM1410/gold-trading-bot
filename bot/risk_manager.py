#!/usr/bin/env python3
"""
RISK MANAGER
============
Centralized account protection for simulation/paper/live trading.

This is the most important layer of the bot: even a good signal strategy becomes
useless if position size, max daily loss, and max trade count are not enforced.
"""

from dataclasses import dataclass
from datetime import date
from typing import Optional, Tuple


@dataclass
class RiskLimits:
    """Risk parameters for a trading session."""

    risk_per_trade_percent: float = 1.0
    max_daily_loss_percent: float = 2.0
    max_daily_trades: int = 10
    max_positions: int = 1
    min_position_size: float = 0.01
    max_position_size: float = 1.0
    pip_value_per_001_lot: float = 1.0  # project convention: 0.01 lot ≈ $1 per pip


class RiskManager:
    """Pre-trade checks and position sizing."""

    def __init__(self, initial_capital: float, limits: Optional[RiskLimits] = None):
        self.initial_capital = float(initial_capital)
        self.limits = limits or RiskLimits()
        self.current_day = date.today()
        self.daily_trades = 0
        self.daily_pnl = 0.0

    def reset_day_if_needed(self):
        """Reset counters when a new calendar day begins."""
        today = date.today()
        if today != self.current_day:
            self.current_day = today
            self.daily_trades = 0
            self.daily_pnl = 0.0

    def record_trade_close(self, pnl_dollars: float):
        """Record realized PnL after a trade closes."""
        self.reset_day_if_needed()
        self.daily_pnl += pnl_dollars

    def record_trade_open(self):
        """Record that a new trade was opened."""
        self.reset_day_if_needed()
        self.daily_trades += 1

    def daily_loss_percent(self) -> float:
        """Return today's realized loss as a positive percent of initial capital."""
        if self.daily_pnl >= 0:
            return 0.0
        return abs(self.daily_pnl) / self.initial_capital * 100

    def can_open_trade(self, open_positions: int) -> Tuple[bool, str]:
        """Check if a new trade is allowed right now."""
        self.reset_day_if_needed()

        if open_positions >= self.limits.max_positions:
            return False, f"max open positions reached ({self.limits.max_positions})"

        if self.daily_trades >= self.limits.max_daily_trades:
            return False, f"max daily trades reached ({self.limits.max_daily_trades})"

        if self.daily_loss_percent() >= self.limits.max_daily_loss_percent:
            return False, f"max daily loss reached ({self.daily_loss_percent():.2f}%)"

        return True, "ok"

    def calculate_position_size(self, capital: float, stop_loss_pips: float) -> float:
        """
        Calculate lot size so the loss at stop-loss equals risk_per_trade_percent.

        Project convention:
          0.01 lot ≈ $1 per pip
        Therefore:
          risk_dollars = capital * risk_percent
          size_lots = (risk_dollars / stop_loss_pips) * 0.01
        """
        if stop_loss_pips <= 0:
            return self.limits.min_position_size

        risk_dollars = capital * (self.limits.risk_per_trade_percent / 100)
        lots = (risk_dollars / (stop_loss_pips * self.limits.pip_value_per_001_lot)) * 0.01

        lots = max(self.limits.min_position_size, min(lots, self.limits.max_position_size))
        return round(lots, 3)

    def estimate_pnl_dollars(self, pnl_pips: float, quantity: float) -> float:
        """Convert pips to dollars using the project lot-size convention."""
        return pnl_pips * (quantity / 0.01) * self.limits.pip_value_per_001_lot
