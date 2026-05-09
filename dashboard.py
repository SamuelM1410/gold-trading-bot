#!/usr/bin/env python3
"""
VISUAL GOLD SIGNAL DASHBOARD
============================
Creates a simple graphical dashboard from Yahoo Finance gold data.

Run:
    python3 dashboard.py

Optional:
    python3 dashboard.py --timeframe 5m --days 7 --open
    python3 dashboard.py --watch 60 --open

Notes:
- Yahoo Finance is a data source, not a broker.
- Data may be delayed and candles update only after Yahoo publishes them.
- Signals are educational strategy signals, not financial advice.
"""

import argparse
import time
import webbrowser
from pathlib import Path
from typing import Dict, Tuple

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from data.fetcher import DataFetcher
import config.settings as config


SIGNAL_COLORS = {
    'BUY': '#00D4AA',
    'SELL': '#FF5C5C',
    'WAIT': '#FFD166',
}


def detect_ema_cross_signals(df: pd.DataFrame) -> pd.DataFrame:
    """Mark historical EMA 9/21 crossover points for chart display."""
    df = df.copy()
    df['Signal'] = None

    buy_cross = (df['EMA_9'].shift(1) <= df['EMA_21'].shift(1)) & (df['EMA_9'] > df['EMA_21'])
    sell_cross = (df['EMA_9'].shift(1) >= df['EMA_21'].shift(1)) & (df['EMA_9'] < df['EMA_21'])

    df.loc[buy_cross, 'Signal'] = 'BUY'
    df.loc[sell_cross, 'Signal'] = 'SELL'
    return df


def analyze_latest_signal(df: pd.DataFrame) -> Dict:
    """
    Generate a simple visual signal from the latest candle.

    The signal combines:
    - EMA 9 vs EMA 21 trend
    - price vs VWAP
    - RSI momentum
    - fresh EMA crossover
    """
    latest = df.iloc[-1]
    prev = df.iloc[-2]

    close = float(latest['Close'])
    ema9 = float(latest['EMA_9'])
    ema21 = float(latest['EMA_21'])
    vwap = float(latest['VWAP']) if pd.notna(latest.get('VWAP')) else close
    rsi = float(latest['RSI']) if pd.notna(latest.get('RSI')) else 50.0
    atr = float(latest['ATR']) if pd.notna(latest.get('ATR')) and latest['ATR'] > 0 else close * 0.001

    fresh_buy_cross = prev['EMA_9'] <= prev['EMA_21'] and latest['EMA_9'] > latest['EMA_21']
    fresh_sell_cross = prev['EMA_9'] >= prev['EMA_21'] and latest['EMA_9'] < latest['EMA_21']

    long_score = 0
    short_score = 0
    reasons = []

    if ema9 > ema21:
        long_score += 1
        reasons.append('EMA 9 is above EMA 21')
    else:
        short_score += 1
        reasons.append('EMA 9 is below EMA 21')

    if close > vwap:
        long_score += 1
        reasons.append('Price is above VWAP')
    else:
        short_score += 1
        reasons.append('Price is below VWAP')

    if rsi > 55:
        long_score += 1
        reasons.append('RSI momentum is bullish')
    elif rsi < 45:
        short_score += 1
        reasons.append('RSI momentum is bearish')
    else:
        reasons.append('RSI is neutral')

    if fresh_buy_cross:
        long_score += 2
        reasons.append('Fresh bullish EMA crossover')
    if fresh_sell_cross:
        short_score += 2
        reasons.append('Fresh bearish EMA crossover')

    if long_score >= 3 and long_score > short_score:
        action = 'BUY'
        stop_loss = close - (atr * 1.5)
        take_profit = close + (atr * 2.0)
        confidence = min(100, 45 + long_score * 12)
    elif short_score >= 3 and short_score > long_score:
        action = 'SELL'
        stop_loss = close + (atr * 1.5)
        take_profit = close - (atr * 2.0)
        confidence = min(100, 45 + short_score * 12)
    else:
        action = 'WAIT'
        stop_loss = None
        take_profit = None
        confidence = 50

    return {
        'action': action,
        'confidence': confidence,
        'close': close,
        'ema9': ema9,
        'ema21': ema21,
        'vwap': vwap,
        'rsi': rsi,
        'atr': atr,
        'stop_loss': stop_loss,
        'take_profit': take_profit,
        'long_score': long_score,
        'short_score': short_score,
        'reasons': reasons,
        'timestamp': df.index[-1],
    }


def build_dashboard(df: pd.DataFrame, signal: Dict, output_path: Path, refresh_seconds: int = 0) -> Path:
    """Build and save the Plotly dashboard HTML."""
    chart_df = detect_ema_cross_signals(df).tail(220).copy()

    fig = make_subplots(
        rows=3,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.05,
        row_heights=[0.62, 0.20, 0.18],
        subplot_titles=(
            'Gold Candles + EMA/VWAP',
            'RSI',
            'Volume',
        ),
    )

    # Candles
    fig.add_trace(
        go.Candlestick(
            x=chart_df.index,
            open=chart_df['Open'],
            high=chart_df['High'],
            low=chart_df['Low'],
            close=chart_df['Close'],
            name='Gold',
            increasing_line_color='#00D4AA',
            decreasing_line_color='#FF5C5C',
        ),
        row=1,
        col=1,
    )

    # Indicators
    fig.add_trace(go.Scatter(x=chart_df.index, y=chart_df['EMA_9'], name='EMA 9', line=dict(color='#00D4AA', width=1)), row=1, col=1)
    fig.add_trace(go.Scatter(x=chart_df.index, y=chart_df['EMA_21'], name='EMA 21', line=dict(color='#FFD166', width=1)), row=1, col=1)
    fig.add_trace(go.Scatter(x=chart_df.index, y=chart_df['VWAP'], name='VWAP', line=dict(color='#7AA2FF', width=1)), row=1, col=1)

    # Signal markers
    buys = chart_df[chart_df['Signal'] == 'BUY']
    sells = chart_df[chart_df['Signal'] == 'SELL']
    if not buys.empty:
        fig.add_trace(
            go.Scatter(
                x=buys.index,
                y=buys['Low'] * 0.999,
                mode='markers',
                marker=dict(symbol='triangle-up', size=12, color='#00D4AA'),
                name='Buy cross',
            ),
            row=1,
            col=1,
        )
    if not sells.empty:
        fig.add_trace(
            go.Scatter(
                x=sells.index,
                y=sells['High'] * 1.001,
                mode='markers',
                marker=dict(symbol='triangle-down', size=12, color='#FF5C5C'),
                name='Sell cross',
            ),
            row=1,
            col=1,
        )

    # Stop loss / take profit idea lines
    if signal['stop_loss'] is not None:
        fig.add_hline(y=signal['stop_loss'], line_dash='dot', line_color='#FF5C5C', annotation_text='SL idea', row=1, col=1)
    if signal['take_profit'] is not None:
        fig.add_hline(y=signal['take_profit'], line_dash='dot', line_color='#00D4AA', annotation_text='TP idea', row=1, col=1)

    # RSI
    fig.add_trace(go.Scatter(x=chart_df.index, y=chart_df['RSI'], name='RSI', line=dict(color='#B388FF', width=1)), row=2, col=1)
    fig.add_hline(y=70, line_dash='dot', line_color='#FF5C5C', row=2, col=1)
    fig.add_hline(y=50, line_dash='dot', line_color='#888888', row=2, col=1)
    fig.add_hline(y=30, line_dash='dot', line_color='#00D4AA', row=2, col=1)

    # Volume
    volume_colors = ['#00D4AA' if c >= o else '#FF5C5C' for c, o in zip(chart_df['Close'], chart_df['Open'])]
    fig.add_trace(go.Bar(x=chart_df.index, y=chart_df['Volume'], name='Volume', marker_color=volume_colors), row=3, col=1)

    action = signal['action']
    color = SIGNAL_COLORS[action]
    sl_text = f"SL idea: {signal['stop_loss']:.2f}" if signal['stop_loss'] else 'SL idea: none'
    tp_text = f"TP idea: {signal['take_profit']:.2f}" if signal['take_profit'] else 'TP idea: none'
    reason_text = '<br>'.join([f"• {r}" for r in signal['reasons'][-5:]])

    title = (
        f"Gold Bot Visual Dashboard | Signal: <span style='color:{color}'>{action}</span> "
        f"| Confidence: {signal['confidence']}% | Last: {signal['close']:.2f}"
    )

    fig.update_layout(
        title=title,
        template='plotly_dark',
        height=920,
        xaxis_rangeslider_visible=False,
        hovermode='x unified',
        legend=dict(orientation='h', yanchor='bottom', y=1.02, xanchor='left', x=0),
        annotations=[
            dict(
                text=(
                    f"<b>{action}</b><br>"
                    f"Last candle: {signal['timestamp']}<br>"
                    f"Price: {signal['close']:.2f}<br>"
                    f"EMA9/EMA21: {signal['ema9']:.2f} / {signal['ema21']:.2f}<br>"
                    f"VWAP: {signal['vwap']:.2f}<br>"
                    f"RSI: {signal['rsi']:.1f}<br>"
                    f"{sl_text}<br>{tp_text}<br><br>"
                    f"<b>Why:</b><br>{reason_text}<br><br>"
                    "Educational signal only — not financial advice."
                ),
                align='left',
                showarrow=False,
                xref='paper',
                yref='paper',
                x=0.01,
                y=0.98,
                bordercolor=color,
                borderwidth=2,
                bgcolor='rgba(0,0,0,0.75)',
                font=dict(size=12),
            )
        ],
    )

    output_path.parent.mkdir(exist_ok=True)
    html = fig.to_html(full_html=True, include_plotlyjs='cdn')
    if refresh_seconds > 0:
        html = html.replace('<head>', f'<head><meta http-equiv="refresh" content="{refresh_seconds}">')
    output_path.write_text(html, encoding='utf-8')
    return output_path


def create_dashboard(timeframe: str, days: int, output: str, refresh_seconds: int = 0) -> Tuple[Path, Dict]:
    """Fetch data, calculate signal, and create dashboard."""
    fetcher = DataFetcher(source='yfinance')
    df = fetcher.get_gold_data(timeframe, days=days)
    df = fetcher.add_indicators(df)
    df = fetcher.get_session_info(df)
    df = df.dropna()

    if len(df) < 50:
        raise RuntimeError('Not enough candles to build dashboard.')

    signal = analyze_latest_signal(df)
    output_path = Path(output)
    if not output_path.is_absolute():
        output_path = config.BASE_DIR / output_path
    path = build_dashboard(df, signal, output_path, refresh_seconds=refresh_seconds)
    return path, signal


def print_signal(signal: Dict, path: Path):
    """Print latest signal summary to terminal."""
    action = signal['action']
    print('\n' + '=' * 60)
    print('📊 GOLD VISUAL SIGNAL DASHBOARD')
    print('=' * 60)
    print(f"Signal: {action}")
    print(f"Confidence: {signal['confidence']}%")
    print(f"Last candle: {signal['timestamp']}")
    print(f"Price: {signal['close']:.2f}")
    print(f"RSI: {signal['rsi']:.1f}")
    if signal['stop_loss'] is not None:
        print(f"Stop-loss idea: {signal['stop_loss']:.2f}")
        print(f"Take-profit idea: {signal['take_profit']:.2f}")
    print('Reasons:')
    for reason in signal['reasons'][-5:]:
        print(f"  - {reason}")
    print(f"\nDashboard saved to: {path}")
    print('Open this file in your browser to see the chart.')
    print('=' * 60)


def main():
    parser = argparse.ArgumentParser(description='Create a graphical Yahoo Finance gold signal dashboard.')
    parser.add_argument('--timeframe', default='5m', choices=['1m', '5m', '15m', '1h', '1d'])
    parser.add_argument('--days', type=int, default=7)
    parser.add_argument('--output', default='analysis/live_signal_dashboard.html')
    parser.add_argument('--open', action='store_true', help='Open the dashboard in your browser')
    parser.add_argument('--watch', type=int, default=0, help='Refresh every N seconds until stopped')
    args = parser.parse_args()

    while True:
        path, signal = create_dashboard(
            timeframe=args.timeframe,
            days=args.days,
            output=args.output,
            refresh_seconds=args.watch,
        )
        print_signal(signal, path)

        if args.open:
            webbrowser.open(path.as_uri())
            args.open = False  # Avoid opening a new tab every refresh.

        if args.watch <= 0:
            break

        print(f"\nRefreshing in {args.watch} seconds. Press Ctrl+C to stop.")
        time.sleep(args.watch)


if __name__ == '__main__':
    main()
