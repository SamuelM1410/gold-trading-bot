#!/usr/bin/env python3
"""Run a fast historical paper test of the dashboard bot."""

import argparse
from bot.fast_tester import FastTestConfig, run_fast_test, save_fast_test_report


parser = argparse.ArgumentParser()
parser.add_argument('--timeframe', default='1m', choices=['1m', '5m', '15m', '1h'])
parser.add_argument('--days', type=int, default=7)
parser.add_argument('--risk', type=float, default=100.0)
parser.add_argument('--confidence', type=float, default=70.0)
args = parser.parse_args()

cfg = FastTestConfig(
    timeframe=args.timeframe,
    days=args.days,
    risk_amount=args.risk,
    min_confidence=args.confidence,
)
summary, trades, _ = run_fast_test(cfg)
md, csv = save_fast_test_report(summary, trades)

print('\n' + '=' * 60)
print('FAST BOT TEST RESULT')
print('=' * 60)
for key, value in summary.items():
    if isinstance(value, float):
        print(f'{key}: {value:.2f}')
    else:
        print(f'{key}: {value}')
print('=' * 60)
print(f'Report saved: {md}')
print(f'Trades saved: {csv}')
