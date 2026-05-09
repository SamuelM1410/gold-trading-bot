#!/usr/bin/env python3
"""
PAPER ACCOUNT
=============
Local fake-money trading account for the browser dashboard.

This is not a broker. It simulates BUY/SELL/CLOSE using Yahoo Finance prices so
we can practice a realistic trading workflow before connecting broker APIs.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional
from uuid import uuid4

try:
    import config.settings as config
except Exception:
    config = None


class PaperAccount:
    """Simple professional-style paper trading account."""

    def __init__(self, path: Optional[Path] = None, initial_balance: float = 10_000.0):
        base_dir = config.BASE_DIR if config else Path(__file__).resolve().parents[1]
        self.path = Path(path) if path else base_dir / 'database' / 'paper_account.json'
        self.initial_balance = float(initial_balance)
        self.path.parent.mkdir(exist_ok=True)
        if not self.path.exists():
            self.reset()

    def now(self) -> str:
        return datetime.now(timezone.utc).isoformat()

    def _default_state(self) -> Dict[str, Any]:
        return {
            'balance': self.initial_balance,
            'initial_balance': self.initial_balance,
            'open_position': None,
            'closed_trades': [],
            'event_log': [
                {'time': self.now(), 'type': 'system', 'message': 'Paper account created'}
            ],
            'auto_bot': {
                'enabled': False,
                'min_confidence': 70,
                'units': 1.0,
                'risk_amount': 100.0,
                'last_signal_key': None,
                'close_on_opposite': True,
            },
            'created_at': self.now(),
            'updated_at': self.now(),
        }

    def load(self) -> Dict[str, Any]:
        try:
            state = json.loads(self.path.read_text(encoding='utf-8'))
            state.setdefault('event_log', [])
            state.setdefault('closed_trades', [])
            auto = state.setdefault('auto_bot', {
                'enabled': False,
                'min_confidence': 70,
                'units': 1.0,
                'risk_amount': 100.0,
                'last_signal_key': None,
                'close_on_opposite': True,
            })
            auto.setdefault('risk_amount', 100.0)
            return state
        except Exception:
            state = self._default_state()
            self.save(state)
            return state

    def save(self, state: Dict[str, Any]) -> Dict[str, Any]:
        state['updated_at'] = self.now()
        state['event_log'] = state.get('event_log', [])[-80:]
        self.path.write_text(json.dumps(state, indent=2), encoding='utf-8')
        return state

    def log_event(self, state: Dict[str, Any], event_type: str, message: str, extra: Optional[Dict[str, Any]] = None):
        event = {'time': self.now(), 'type': event_type, 'message': message}
        if extra:
            event.update(extra)
        state.setdefault('event_log', []).append(event)

    def reset(self) -> Dict[str, Any]:
        """Reset paper account to initial balance."""
        state = self._default_state()
        return self.save(state)

    def set_auto_bot(
        self,
        enabled: bool,
        min_confidence: Optional[float] = None,
        units: Optional[float] = None,
        risk_amount: Optional[float] = None,
        close_on_opposite: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """Enable/disable autonomous paper bot settings."""
        state = self.load()
        auto = state.setdefault('auto_bot', {})
        auto['enabled'] = bool(enabled)
        if min_confidence is not None:
            auto['min_confidence'] = float(min_confidence)
        if units is not None:
            auto['units'] = float(units)
        if risk_amount is not None:
            auto['risk_amount'] = float(risk_amount)
        if close_on_opposite is not None:
            auto['close_on_opposite'] = bool(close_on_opposite)
        state['auto_bot'] = auto
        self.log_event(
            state,
            'auto_bot',
            f"Auto bot {'enabled' if enabled else 'disabled'} | min confidence {auto.get('min_confidence')} | units {auto.get('units')} | risk ${auto.get('risk_amount')}",
        )
        return self.save(state)

    def mark_auto_signal(self, signal_key: str) -> Dict[str, Any]:
        """Remember a signal/candle so the auto bot does not duplicate entries."""
        state = self.load()
        state.setdefault('auto_bot', {})['last_signal_key'] = signal_key
        return self.save(state)

    def open_position(
        self,
        side: str,
        price: float,
        units: float = 1.0,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
        reason: str = '',
        confidence: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Open a fake long/short position at current price."""
        state = self.load()
        if state.get('open_position'):
            raise RuntimeError('There is already an open paper position. Close it first.')

        side = side.lower()
        if side not in {'buy', 'sell'}:
            raise RuntimeError('side must be buy or sell')
        if units <= 0:
            raise RuntimeError('units must be greater than 0')

        position = {
            'id': str(uuid4())[:8],
            'symbol': 'GC=F',
            'side': side,
            'direction': 'long' if side == 'buy' else 'short',
            'entry_price': float(price),
            'units': float(units),
            'notional_value': float(price) * float(units),
            'stop_loss': float(stop_loss) if stop_loss is not None else None,
            'take_profit': float(take_profit) if take_profit is not None else None,
            'entry_time': self.now(),
            'entry_reason': reason,
            'confidence': confidence,
            'status': 'open',
        }
        state['open_position'] = position
        self.log_event(
            state,
            'trade_open',
            f"Opened PAPER {side.upper()} {units:g} unit(s) @ {price:.3f}",
            {'position_id': position['id']},
        )
        return self.save(state)

    def update_position(
        self,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Modify SL/TP of the current paper position."""
        state = self.load()
        position = state.get('open_position')
        if not position:
            raise RuntimeError('No open paper position to update.')
        position['stop_loss'] = float(stop_loss) if stop_loss is not None else None
        position['take_profit'] = float(take_profit) if take_profit is not None else None
        state['open_position'] = position
        self.log_event(state, 'trade_update', 'Updated paper position SL/TP', {'position_id': position['id']})
        return self.save(state)

    def close_position(self, price: float, reason: str = 'manual') -> Dict[str, Any]:
        """Close the open fake position and realize PnL."""
        state = self.load()
        position = state.get('open_position')
        if not position:
            raise RuntimeError('No open paper position to close.')

        price = float(price)
        units = float(position.get('units', 1.0))
        entry = float(position['entry_price'])
        if position['side'] == 'buy':
            pnl = (price - entry) * units
        else:
            pnl = (entry - price) * units

        balance_before = float(state['balance'])
        trade = {
            **position,
            'exit_price': price,
            'exit_time': self.now(),
            'exit_reason': reason,
            'pnl': pnl,
            'pnl_percent_on_account': pnl / balance_before * 100 if balance_before else 0,
            'status': 'closed',
        }
        state['balance'] = balance_before + pnl
        state['open_position'] = None
        state.setdefault('closed_trades', []).append(trade)
        self.log_event(
            state,
            'trade_close',
            f"Closed PAPER {position['side'].upper()} @ {price:.3f} | PnL ${pnl:.2f} | {reason}",
            {'position_id': position['id'], 'pnl': pnl},
        )
        return self.save(state)

    def update_market(
        self,
        price: float,
        high: Optional[float] = None,
        low: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Mark to market and auto-close if SL/TP is hit."""
        state = self.load()
        position = state.get('open_position')
        if not position:
            return self.with_stats(state, price)

        high = float(high if high is not None else price)
        low = float(low if low is not None else price)
        sl = position.get('stop_loss')
        tp = position.get('take_profit')
        side = position['side']

        if side == 'buy':
            if sl is not None and low <= float(sl):
                state = self.close_position(float(sl), reason='stop_loss')
            elif tp is not None and high >= float(tp):
                state = self.close_position(float(tp), reason='take_profit')
        else:
            if sl is not None and high >= float(sl):
                state = self.close_position(float(sl), reason='stop_loss')
            elif tp is not None and low <= float(tp):
                state = self.close_position(float(tp), reason='take_profit')

        return self.with_stats(state, price)

    def with_stats(self, state: Optional[Dict[str, Any]] = None, current_price: Optional[float] = None) -> Dict[str, Any]:
        """Return account state plus unrealized PnL and summary stats."""
        state = state or self.load()
        closed = state.get('closed_trades', [])
        open_position = state.get('open_position')
        unrealized = 0.0
        margin_used = 0.0

        if open_position and current_price is not None:
            units = float(open_position.get('units', 1.0))
            entry = float(open_position['entry_price'])
            if open_position['side'] == 'buy':
                unrealized = (float(current_price) - entry) * units
            else:
                unrealized = (entry - float(current_price)) * units
            # Not real broker margin, just a realistic display estimate at 20:1.
            margin_used = abs(float(current_price) * units) / 20
            open_position = {
                **open_position,
                'unrealized_pnl': unrealized,
                'current_price': float(current_price),
                'margin_used_estimate': margin_used,
            }

        wins = [t for t in closed if float(t.get('pnl', 0)) > 0]
        losses = [t for t in closed if float(t.get('pnl', 0)) < 0]
        auto_trades = [t for t in closed if str(t.get('entry_reason', '')).startswith('auto_bot')]
        manual_trades = [t for t in closed if not str(t.get('entry_reason', '')).startswith('auto_bot')]
        total_pnl = sum(float(t.get('pnl', 0)) for t in closed)
        auto_pnl = sum(float(t.get('pnl', 0)) for t in auto_trades)
        manual_pnl = sum(float(t.get('pnl', 0)) for t in manual_trades)
        gross_profit = sum(float(t.get('pnl', 0)) for t in wins)
        gross_loss = abs(sum(float(t.get('pnl', 0)) for t in losses))
        avg_win = gross_profit / len(wins) if wins else 0.0
        avg_loss = gross_loss / len(losses) if losses else 0.0
        expectancy = total_pnl / len(closed) if closed else 0.0
        largest_win = max([float(t.get('pnl', 0)) for t in closed], default=0.0)
        largest_loss = min([float(t.get('pnl', 0)) for t in closed], default=0.0)
        balance = float(state['balance'])
        equity = balance + unrealized
        profit_factor = (gross_profit / gross_loss) if gross_loss else (999.0 if gross_profit > 0 else 0.0)
        if len(closed) < 10:
            verdict = 'Not enough data yet. Let the bot close at least 10 paper trades.'
        elif total_pnl > 0 and profit_factor >= 1.2:
            verdict = 'Promising in paper mode. Continue testing with more trades.'
        elif total_pnl > 0:
            verdict = 'Positive but weak. Needs more proof and better risk/reward.'
        else:
            verdict = 'Currently not profitable in paper mode. Strategy needs improvement.'

        report = {
            'verdict': verdict,
            'closed_trades': len(closed),
            'auto_trades': len(auto_trades),
            'manual_trades': len(manual_trades),
            'auto_pnl': auto_pnl,
            'manual_pnl': manual_pnl,
            'avg_win': avg_win,
            'avg_loss': avg_loss,
            'expectancy': expectancy,
            'largest_win': largest_win,
            'largest_loss': largest_loss,
        }

        return {
            **state,
            'open_position': open_position,
            'unrealized_pnl': unrealized,
            'equity': equity,
            'free_margin_estimate': equity - margin_used,
            'margin_used_estimate': margin_used,
            'total_pnl': total_pnl + unrealized,
            'realized_pnl': total_pnl,
            'return_percent': ((equity - float(state.get('initial_balance', self.initial_balance))) / float(state.get('initial_balance', self.initial_balance)) * 100),
            'total_trades': len(closed),
            'wins': len(wins),
            'losses': len(losses),
            'win_rate': (len(wins) / len(closed) * 100) if closed else 0.0,
            'profit_factor': profit_factor,
            'report': report,
        }
