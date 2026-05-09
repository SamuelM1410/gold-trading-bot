#!/usr/bin/env python3
"""
FAST BOT TESTER
===============
Accelerated historical paper test for the dashboard bot signal logic.

This answers: "does the bot actually work?" faster than waiting days in the
live paper dashboard.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd

from dashboard import analyze_latest_signal
from data.fetcher import DataFetcher
import config.settings as config


@dataclass
class FastTestConfig:
    timeframe: str = '1m'
    days: int = 7
    initial_balance: float = 10_000.0
    risk_amount: float = 100.0
    min_confidence: float = 70.0
    close_on_opposite: bool = True
    one_trade_at_a_time: bool = True


def _position_size_from_risk(entry: float, stop_loss: float, risk_amount: float) -> float:
    distance = abs(entry - stop_loss)
    if distance <= 0:
        return 0.01
    return max(0.01, round(risk_amount / distance, 3))


def _close_trade(position: Dict, exit_price: float, exit_time, reason: str) -> Dict:
    units = float(position['units'])
    entry = float(position['entry_price'])
    if position['side'] == 'buy':
        pnl = (exit_price - entry) * units
    else:
        pnl = (entry - exit_price) * units
    return {
        **position,
        'exit_price': float(exit_price),
        'exit_time': str(exit_time),
        'exit_reason': reason,
        'pnl': pnl,
        'status': 'closed',
    }


def _summary(trades: List[Dict], initial_balance: float, final_balance: float) -> Dict:
    wins = [t for t in trades if t['pnl'] > 0]
    losses = [t for t in trades if t['pnl'] < 0]
    gross_profit = sum(t['pnl'] for t in wins)
    gross_loss = abs(sum(t['pnl'] for t in losses))
    total_pnl = sum(t['pnl'] for t in trades)
    equity = initial_balance
    peak = initial_balance
    max_dd = 0.0
    for t in trades:
        equity += t['pnl']
        peak = max(peak, equity)
        max_dd = max(max_dd, peak - equity)
    return {
        'initial_balance': initial_balance,
        'final_balance': final_balance,
        'total_pnl': total_pnl,
        'return_percent': (final_balance - initial_balance) / initial_balance * 100,
        'total_trades': len(trades),
        'wins': len(wins),
        'losses': len(losses),
        'win_rate': len(wins) / len(trades) * 100 if trades else 0.0,
        'profit_factor': gross_profit / gross_loss if gross_loss else (999.0 if gross_profit > 0 else 0.0),
        'avg_win': gross_profit / len(wins) if wins else 0.0,
        'avg_loss': gross_loss / len(losses) if losses else 0.0,
        'expectancy': total_pnl / len(trades) if trades else 0.0,
        'largest_win': max([t['pnl'] for t in trades], default=0.0),
        'largest_loss': min([t['pnl'] for t in trades], default=0.0),
        'max_drawdown': max_dd,
        'max_drawdown_percent': max_dd / initial_balance * 100,
    }


def run_fast_test(cfg: Optional[FastTestConfig] = None) -> Tuple[Dict, List[Dict], pd.DataFrame]:
    """Run accelerated historical bot test on Yahoo candles."""
    cfg = cfg or FastTestConfig()
    fetcher = DataFetcher(source='yfinance')
    df = fetcher.get_gold_data(cfg.timeframe, days=cfg.days)
    df = fetcher.add_indicators(df)
    df = fetcher.get_session_info(df).dropna()

    balance = cfg.initial_balance
    position = None
    trades: List[Dict] = []
    last_signal_key = None

    # Need enough rows for indicators and previous candle logic.
    for i in range(60, len(df)):
        row = df.iloc[i]
        prev_slice = df.iloc[:i + 1]
        signal = analyze_latest_signal(prev_slice)
        time = df.index[i]
        high = float(row['High'])
        low = float(row['Low'])
        close = float(row['Close'])

        # 1) Manage open position first.
        if position:
            exit_trade = None
            if position['side'] == 'buy':
                if low <= position['stop_loss']:
                    exit_trade = _close_trade(position, position['stop_loss'], time, 'stop_loss')
                elif high >= position['take_profit']:
                    exit_trade = _close_trade(position, position['take_profit'], time, 'take_profit')
            else:
                if high >= position['stop_loss']:
                    exit_trade = _close_trade(position, position['stop_loss'], time, 'stop_loss')
                elif low <= position['take_profit']:
                    exit_trade = _close_trade(position, position['take_profit'], time, 'take_profit')

            if exit_trade is None and cfg.close_on_opposite:
                action = signal['action']
                confidence = float(signal['confidence'])
                opposite = (
                    position['side'] == 'buy' and action == 'SELL' and confidence >= cfg.min_confidence
                ) or (
                    position['side'] == 'sell' and action == 'BUY' and confidence >= cfg.min_confidence
                )
                if opposite:
                    exit_trade = _close_trade(position, close, time, 'opposite_signal')

            if exit_trade:
                trades.append(exit_trade)
                balance += exit_trade['pnl']
                position = None

        # 2) Open new position if flat.
        if position is None:
            action = signal['action']
            confidence = float(signal['confidence'])
            signal_key = f"{signal['timestamp']}:{action}"
            if action in {'BUY', 'SELL'} and confidence >= cfg.min_confidence and signal_key != last_signal_key:
                side = 'buy' if action == 'BUY' else 'sell'
                entry = close
                sl = float(signal['stop_loss'])
                tp = float(signal['take_profit'])
                units = _position_size_from_risk(entry, sl, cfg.risk_amount)
                position = {
                    'id': f'fast-{len(trades)+1}',
                    'side': side,
                    'entry_price': entry,
                    'units': units,
                    'stop_loss': sl,
                    'take_profit': tp,
                    'entry_time': str(time),
                    'entry_reason': f'fast_auto_{action.lower()}_confidence_{confidence:.0f}',
                    'confidence': confidence,
                    'risk_amount': cfg.risk_amount,
                }
                last_signal_key = signal_key

    # Close open trade at final close for reporting.
    if position:
        final_time = df.index[-1]
        final_close = float(df.iloc[-1]['Close'])
        exit_trade = _close_trade(position, final_close, final_time, 'end_of_test')
        trades.append(exit_trade)
        balance += exit_trade['pnl']

    summary = _summary(trades, cfg.initial_balance, balance)
    summary.update({
        'timeframe': cfg.timeframe,
        'days': cfg.days,
        'risk_amount': cfg.risk_amount,
        'min_confidence': cfg.min_confidence,
        'candles': len(df),
    })
    return summary, trades, df


def save_fast_test_report(summary: Dict, trades: List[Dict]) -> Tuple[Path, Path]:
    """Save markdown and CSV report."""
    config.ANALYSIS_DIR.mkdir(exist_ok=True)
    csv_path = config.ANALYSIS_DIR / 'fast_bot_trades.csv'
    md_path = config.ANALYSIS_DIR / 'fast_bot_report.md'
    pd.DataFrame(trades).to_csv(csv_path, index=False)

    verdict = 'NOT ENOUGH TRADES'
    if summary['total_trades'] >= 10:
        if summary['total_pnl'] > 0 and summary['profit_factor'] >= 1.2:
            verdict = 'PROMISING PAPER RESULT'
        elif summary['total_pnl'] > 0:
            verdict = 'POSITIVE BUT WEAK'
        else:
            verdict = 'LOSING IN THIS TEST'

    md = f"""# Fast Bot Test Report

Verdict: **{verdict}**

## Settings

- Timeframe: `{summary['timeframe']}`
- Days: `{summary['days']}`
- Candles: `{summary['candles']}`
- Risk per trade: `${summary['risk_amount']:.2f}`
- Minimum confidence: `{summary['min_confidence']:.0f}%`

## Results

| Metric | Value |
|---|---:|
| Initial balance | ${summary['initial_balance']:.2f} |
| Final balance | ${summary['final_balance']:.2f} |
| Total PnL | ${summary['total_pnl']:.2f} |
| Return | {summary['return_percent']:.2f}% |
| Total trades | {summary['total_trades']} |
| Wins | {summary['wins']} |
| Losses | {summary['losses']} |
| Win rate | {summary['win_rate']:.1f}% |
| Profit factor | {summary['profit_factor']:.2f} |
| Expectancy | ${summary['expectancy']:.2f}/trade |
| Avg win | ${summary['avg_win']:.2f} |
| Avg loss | ${summary['avg_loss']:.2f} |
| Largest win | ${summary['largest_win']:.2f} |
| Largest loss | ${summary['largest_loss']:.2f} |
| Max drawdown | ${summary['max_drawdown']:.2f} ({summary['max_drawdown_percent']:.2f}%) |

## Interpretation

This is an accelerated historical paper test. It is much faster than waiting for the live dashboard because it replays historical Yahoo candles.

A strategy is not ready unless it stays positive over many tests and market conditions. Prefer 30-50+ trades before trusting any result.
"""
    md_path.write_text(md, encoding='utf-8')
    return md_path, csv_path


if __name__ == '__main__':
    summary, trades, _ = run_fast_test(FastTestConfig())
    md, csv = save_fast_test_report(summary, trades)
    print(summary)
    print(f'Report: {md}')
    print(f'Trades: {csv}')
