#!/usr/bin/env python3
"""
PRO YAHOO GOLD PAPER TRADING DASHBOARD
======================================
Local browser trading interface using Yahoo Finance data + fake-money execution.

Run:
    python3 web_dashboard.py

Open:
    http://localhost:8765

This is designed to feel closer to a trading platform:
- pro chart
- session/market clock
- bot signal card
- order ticket with units, SL, TP
- paper position, PnL, margin estimate
- trade history and bot journal

No broker. No real money. Yahoo data can be delayed.
"""

from __future__ import annotations

import json
import random
import threading
import time
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Tuple
from urllib.parse import urlparse

import pandas as pd

import config.settings as config
from dashboard import analyze_latest_signal
from data.fetcher import DataFetcher
from bot.paper_account import PaperAccount

HOST = 'localhost'
PORT = 8765
# 1m makes the paper PnL feel more alive than 5m. Yahoo is still delayed and
# updates only when it publishes a new candle.
TIMEFRAME = '1m'
YAHOO_DAYS = 7
DEFAULT_UNITS = 1.0
CACHE_TTL_SECONDS = 10

MARKET_CACHE: Dict[str, Any] = {'time': 0, 'state': None, 'df': None, 'signal': None, 'error': None}
SIM_PRICE: Dict[str, Any] = {'price': None, 'anchor': None, 'time': 0}


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def active_sessions(now: datetime | None = None) -> Dict[str, Any]:
    """Return simple forex/gold session info using UTC hours."""
    now = now or utc_now()
    h = now.hour
    sessions = []
    if 0 <= h < 9:
        sessions.append('Asia')
    if 7 <= h < 16:
        sessions.append('London')
    if 12 <= h < 21:
        sessions.append('New York')
    if not sessions:
        sessions.append('Off-hours / thin liquidity')
    if 'London' in sessions and 'New York' in sessions:
        quality = 'High liquidity overlap'
    elif 'London' in sessions or 'New York' in sessions:
        quality = 'Normal/high liquidity'
    elif 'Asia' in sessions:
        quality = 'Usually slower for gold'
    else:
        quality = 'Low liquidity'
    return {'utc_time': now.isoformat(), 'sessions': sessions, 'quality': quality}


def timeframe_minutes() -> int:
    """Parse TIMEFRAME like 1m/5m/15m into minutes."""
    if TIMEFRAME.endswith('m'):
        return int(TIMEFRAME[:-1])
    if TIMEFRAME.endswith('h'):
        return int(TIMEFRAME[:-1]) * 60
    return 5


def seconds_to_next_candle(now: datetime | None = None, timeframe_minutes_value: int | None = None) -> int:
    now = now or utc_now()
    tf = timeframe_minutes_value or timeframe_minutes()
    elapsed = (now.minute % tf) * 60 + now.second
    return max(0, tf * 60 - elapsed)


def default_order_levels(side: str, price: float, atr: float) -> Tuple[float, float]:
    """Create fast paper-test SL/TP around entry using ATR volatility.

    In a real broker we would usually use wider levels. For Yahoo paper mode we
    keep levels tighter so trades close faster and we can evaluate the bot.
    """
    atr = max(float(atr or 0), price * 0.0005)
    stop_distance = atr * 0.35
    target_distance = atr * 0.50
    if side == 'buy':
        return price - stop_distance, price + target_distance
    return price + stop_distance, price - target_distance


def next_simulated_paper_price(yahoo_price: float, atr: float, force_anchor: bool = False) -> float:
    """
    Create a tiny paper tick between Yahoo candles so paper PnL visibly moves.

    Important: this is NOT real broker tick data. It is a paper-trading
    simulation anchored to the latest Yahoo price so the UI feels alive while
    waiting for Yahoo's next candle.
    """
    now_ts = time.time()
    atr = max(float(atr or 0), yahoo_price * 0.0005)

    if (
        force_anchor
        or SIM_PRICE['price'] is None
        or SIM_PRICE['anchor'] is None
        or abs(float(SIM_PRICE['anchor']) - yahoo_price) > atr * 2
    ):
        SIM_PRICE.update({'price': yahoo_price, 'anchor': yahoo_price, 'time': now_ts})
        return yahoo_price

    last_ts = float(SIM_PRICE.get('time') or now_ts)
    dt = max(0.5, min(now_ts - last_ts, 5.0))
    current = float(SIM_PRICE['price'])

    # Random micro movement + pull back toward true Yahoo anchor.
    volatility_step = max(atr * 0.025, yahoo_price * 0.000015) * (dt ** 0.5)
    random_move = random.gauss(0, volatility_step)
    anchor_pull = (yahoo_price - current) * 0.08
    updated = current + random_move + anchor_pull

    # Keep simulation close to Yahoo data so it does not become fantasy.
    band = max(atr * 0.75, yahoo_price * 0.0008)
    updated = max(yahoo_price - band, min(yahoo_price + band, updated))
    SIM_PRICE.update({'price': updated, 'anchor': yahoo_price, 'time': now_ts})
    return float(updated)


def run_auto_bot_if_enabled(paper: PaperAccount, paper_state: Dict[str, Any], signal: Dict[str, Any], price: float) -> Dict[str, Any]:
    """Let the bot take autonomous paper decisions when enabled."""
    auto = paper_state.get('auto_bot', {})
    if not auto.get('enabled'):
        paper_state.setdefault('auto_bot', {})['last_decision'] = 'Auto bot is OFF.'
        return paper_state

    action = signal.get('action', 'WAIT')
    confidence = float(signal.get('confidence') or 0)
    min_confidence = float(auto.get('min_confidence') or 70)
    signal_key = f"{signal.get('timestamp')}:{action}"
    open_pos = paper_state.get('open_position')

    # Manage open trade: close on opposite signal if strong enough.
    if open_pos:
        paper_state.setdefault('auto_bot', {})['last_decision'] = f"Holding open {open_pos.get('side', '').upper()} position. Recent trades updates after it closes."
        if auto.get('close_on_opposite', True) and action in {'BUY', 'SELL'} and confidence >= min_confidence:
            current_side = open_pos.get('side')
            opposite = (current_side == 'buy' and action == 'SELL') or (current_side == 'sell' and action == 'BUY')
            if opposite:
                paper.close_position(price=price, reason=f'auto_opposite_{action.lower()}')
                paper.mark_auto_signal(signal_key)
                updated = paper.with_stats(current_price=price)
                updated.setdefault('auto_bot', {})['last_decision'] = f"Closed on opposite {action} signal."
                return updated
        return paper_state

    # Enter only once per candle/signal and only on strong BUY/SELL.
    if action not in {'BUY', 'SELL'}:
        paper_state.setdefault('auto_bot', {})['last_decision'] = f"Waiting: signal is {action}."
        return paper_state
    if confidence < min_confidence:
        paper_state.setdefault('auto_bot', {})['last_decision'] = f"Waiting: {action} confidence {confidence:.0f}% is below minimum {min_confidence:.0f}%."
        return paper_state
    if auto.get('last_signal_key') == signal_key:
        paper_state.setdefault('auto_bot', {})['last_decision'] = f"Already acted on this {action} candle. Waiting for a new candle/signal."
        return paper_state

    side = 'buy' if action == 'BUY' else 'sell'
    sl, tp = default_order_levels(side, price, float(signal.get('atr') or 0))
    risk_amount = float(auto.get('risk_amount') or 0)
    raw_units = float(auto.get('units') or DEFAULT_UNITS)
    stop_distance = abs(price - sl)
    units = (risk_amount / stop_distance) if risk_amount > 0 and stop_distance > 0 else raw_units
    units = max(0.01, round(units, 3))
    paper.open_position(
        side=side,
        price=price,
        units=units,
        stop_loss=sl,
        take_profit=tp,
        reason=f'auto_bot_{action.lower()}_confidence_{confidence:.0f}',
        confidence=confidence,
    )
    paper.mark_auto_signal(signal_key)
    updated = paper.with_stats(current_price=price)
    updated.setdefault('auto_bot', {})['last_decision'] = f"Opened AUTO {side.upper()} at {price:.3f} with confidence {confidence:.0f}%."
    return updated


def fetch_yahoo_dataframe() -> pd.DataFrame:
    """Fetch Yahoo data, with CSV fallback if Yahoo fails."""
    fetcher = DataFetcher(source='yfinance')
    try:
        raw_df = fetcher.get_gold_data(TIMEFRAME, days=YAHOO_DAYS)
        if raw_df.empty:
            raise RuntimeError('Yahoo returned no candles')
        config.DATA_DIR.mkdir(exist_ok=True)
        raw_df.to_csv(config.DATA_DIR / 'gold_latest_dashboard.csv')
    except Exception as yahoo_error:
        fallback = config.DATA_DIR / 'gold_latest_dashboard.csv'
        if fallback.exists():
            raw_df = pd.read_csv(fallback, index_col=0, parse_dates=True)
        else:
            raise RuntimeError(f'Yahoo data failed and no fallback file exists: {yahoo_error}')

    df = fetcher.add_indicators(raw_df)
    df = fetcher.get_session_info(df).dropna()
    if len(df) < 50:
        raise RuntimeError('Not enough candles to build dashboard.')
    return df


def build_state(force_refresh: bool = False) -> Tuple[Dict[str, Any], pd.DataFrame]:
    """Build market state; Yahoo is cached, paper price moves between candles."""
    now_ts = time.time()
    cache_fresh = (
        not force_refresh
        and MARKET_CACHE.get('df') is not None
        and MARKET_CACHE.get('signal') is not None
        and now_ts - float(MARKET_CACHE.get('time', 0)) < CACHE_TTL_SECONDS
    )

    if cache_fresh:
        df = MARKET_CACHE['df']
        signal = MARKET_CACHE['signal']
    else:
        df = fetch_yahoo_dataframe()
        signal = analyze_latest_signal(df)
        MARKET_CACHE.update({'time': now_ts, 'df': df, 'signal': signal, 'error': None})

    latest = df.iloc[-1]
    yahoo_price = float(signal['close'])
    atr = float(signal.get('atr') or latest.get('ATR') or 0)
    paper_price = next_simulated_paper_price(yahoo_price, atr, force_anchor=force_refresh and not cache_fresh)

    paper = PaperAccount()
    paper_state = paper.update_market(price=paper_price)
    paper_state = run_auto_bot_if_enabled(paper, paper_state, signal, paper_price)

    state = {
        'source': 'Yahoo Finance + Paper Tick Simulation',
        'instrument': 'GC=F Gold Futures',
        'timeframe': TIMEFRAME,
        'last_refresh_utc': utc_now().isoformat(),
        'session': active_sessions(),
        'next_candle_seconds': seconds_to_next_candle(),
        'price': {
            'mid': paper_price,
            'yahoo_mid': yahoo_price,
            'simulated': True,
            'open': float(latest['Open']),
            'high': float(latest['High']),
            'low': float(latest['Low']),
            'time': str(signal['timestamp']),
            'tradeable': False,
        },
        'signal': signal,
        'paper': paper_state,
        'risk': {
            'default_units': DEFAULT_UNITS,
            'estimated_move_value': '$1 gold move ≈ $1 PnL per 1 unit',
            'realism_note': 'Paper price ticks are simulated between Yahoo candles. Yahoo is free/delayed; real broker feeds move tick-by-tick.',
        },
    }
    MARKET_CACHE['state'] = state
    return state, df


def json_safe(value: Any) -> Any:
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if isinstance(value, datetime):
        return value.isoformat()
    if hasattr(value, 'item'):
        return value.item()
    if isinstance(value, dict):
        return {k: json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [json_safe(v) for v in value]
    return value


def candles_payload(df: pd.DataFrame) -> Dict[str, Any]:
    chart_df = df.tail(240).copy()
    return {
        'time': [idx.isoformat() for idx in chart_df.index],
        'open': chart_df['Open'].round(3).tolist(),
        'high': chart_df['High'].round(3).tolist(),
        'low': chart_df['Low'].round(3).tolist(),
        'close': chart_df['Close'].round(3).tolist(),
        'volume': chart_df['Volume'].fillna(0).astype(int).tolist(),
        'ema9': chart_df['EMA_9'].round(3).tolist(),
        'ema21': chart_df['EMA_21'].round(3).tolist(),
        'vwap': chart_df['VWAP'].round(3).tolist(),
        'rsi': chart_df['RSI'].round(2).tolist(),
        'atr': chart_df['ATR'].round(3).tolist(),
    }


HTML = r"""
<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Gold Bot Pro Paper Terminal</title>
  <script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
  <style>
    :root { --bg:#070b12; --panel:#0d1320; --panel2:#111a2b; --line:#263244; --text:#e6edf3; --muted:#8b9bb0; --green:#00d4aa; --red:#ff5c5c; --yellow:#ffd166; --blue:#58a6ff; --purple:#a371f7; }
    * { box-sizing:border-box; }
    body { margin:0; background:radial-gradient(circle at top,#111a2b 0,#070b12 45%); color:var(--text); font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Inter,sans-serif; }
    .terminal { display:grid; grid-template-rows:auto 1fr; min-height:100vh; }
    .topbar { display:flex; align-items:center; justify-content:space-between; padding:12px 16px; border-bottom:1px solid var(--line); background:rgba(13,19,32,.96); position:sticky; top:0; z-index:10; }
    .brand { font-size:20px; font-weight:900; letter-spacing:.2px; }
    .statusline { display:flex; gap:14px; color:var(--muted); font-size:13px; flex-wrap:wrap; justify-content:flex-end; }
    .dot { width:9px; height:9px; border-radius:50%; background:var(--green); display:inline-block; box-shadow:0 0 12px var(--green); margin-right:6px; }
    .main { display:grid; grid-template-columns: 1fr 360px; gap:12px; padding:12px; }
    .panel { background:linear-gradient(180deg,var(--panel),#0a101c); border:1px solid var(--line); border-radius:16px; box-shadow:0 10px 40px rgba(0,0,0,.25); overflow:hidden; }
    .panel-head { display:flex; align-items:center; justify-content:space-between; padding:12px 14px; border-bottom:1px solid var(--line); background:rgba(255,255,255,.02); }
    .panel-title { font-weight:800; }
    .muted { color:var(--muted); font-size:12px; }
    .cards { display:grid; grid-template-columns:repeat(6,1fr); gap:10px; margin-bottom:12px; }
    .card { background:rgba(17,26,43,.92); border:1px solid var(--line); border-radius:14px; padding:12px; min-height:92px; }
    .label { color:var(--muted); font-size:12px; text-transform:uppercase; letter-spacing:.7px; }
    .value { font-size:24px; font-weight:900; margin-top:5px; white-space:nowrap; }
    .small { color:var(--muted); font-size:12px; margin-top:4px; }
    .buy,.profit { color:var(--green); } .sell,.loss { color:var(--red); } .wait { color:var(--yellow); } .blue { color:var(--blue); }
    #chart { height:690px; }
    .side { display:flex; flex-direction:column; gap:12px; }
    .body { padding:14px; }
    .ticket-row { display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-bottom:8px; }
    input, select { width:100%; background:#080d16; color:var(--text); border:1px solid var(--line); border-radius:10px; padding:10px; font-weight:700; }
    button { border:0; border-radius:12px; padding:11px 12px; color:white; font-weight:900; cursor:pointer; background:#1f6feb; }
    button:hover { filter:brightness(1.1); }
    button:disabled { background:#334155; color:#94a3b8; cursor:not-allowed; }
    .btn-buy { background:#238636; } .btn-sell { background:#da3633; } .btn-close { background:#8957e5; } .btn-grey { background:#475569; } .btn-bot { background:linear-gradient(135deg,#1f6feb,#8957e5); }
    .full { width:100%; margin-top:8px; }
    pre { white-space:pre-wrap; margin:0; color:#b7c4d7; font-size:12px; max-height:270px; overflow:auto; }
    table { width:100%; border-collapse:collapse; font-size:12px; }
    th,td { text-align:left; border-bottom:1px solid #1f2a3d; padding:7px; }
    th { color:var(--muted); font-weight:700; }
    .journal { max-height:240px; overflow:auto; }
    .journal-item { padding:8px 0; border-bottom:1px solid #1f2a3d; font-size:12px; color:#b7c4d7; }
    .pill { display:inline-block; padding:3px 8px; border:1px solid var(--line); border-radius:999px; font-size:12px; color:var(--muted); }
    .bottom { display:grid; grid-template-columns:1fr 1fr; gap:12px; margin-top:12px; }
    @media (max-width: 1200px) { .main { grid-template-columns:1fr; } .cards { grid-template-columns:repeat(2,1fr); } }
  </style>
</head>
<body>
<div class="terminal">
  <div class="topbar">
    <div class="brand">🥇 Gold Bot Pro Paper Terminal</div>
    <div class="statusline">
      <span><span class="dot"></span><span id="feedStatus">Yahoo feed</span></span>
      <span id="sessionInfo">Session --</span>
      <span id="clock">--</span>
      <span id="nextCandle">Next candle --</span>
    </div>
  </div>

  <div class="main">
    <div>
      <div class="cards">
        <div class="card"><div class="label">Bot Signal</div><div id="signal" class="value wait">--</div><div id="confidence" class="small">--</div></div>
        <div class="card"><div class="label">Gold Price</div><div id="price" class="value">--</div><div id="ohlc" class="small">--</div></div>
        <div class="card"><div class="label">Balance</div><div id="balance" class="value">--</div><div id="equity" class="small">--</div></div>
        <div class="card"><div class="label">Open PnL</div><div id="openPnl" class="value">--</div><div id="positionMini" class="small">--</div></div>
        <div class="card"><div class="label">Margin Est.</div><div id="margin" class="value">--</div><div id="freeMargin" class="small">--</div></div>
        <div class="card"><div class="label">Stats</div><div id="stats" class="value">--</div><div id="winRate" class="small">--</div></div>
      </div>

      <div class="panel">
        <div class="panel-head"><div class="panel-title">Live Chart / Technical View</div><div><span class="pill">GC=F</span> <span class="pill" id="tfPill">1m</span> <span class="pill">Paper only</span></div></div>
        <div id="chart"></div>
      </div>

      <div class="bottom">
        <div class="panel"><div class="panel-head"><div class="panel-title">Bot Analysis</div></div><div class="body"><pre id="analysis">--</pre></div></div>
        <div class="panel"><div class="panel-head"><div class="panel-title">Bot Performance Report</div></div><div class="body"><div id="report">--</div></div></div>
        <div class="panel"><div class="panel-head"><div class="panel-title">Recent Closed Trades</div></div><div class="body"><div id="history">--</div></div></div>
      </div>
    </div>

    <div class="side">
      <div class="panel">
        <div class="panel-head"><div class="panel-title">Professional Order Ticket</div><span class="muted">Fake money</span></div>
        <div class="body">
          <div class="ticket-row"><div><div class="label">Units</div><input id="units" type="number" min="0.01" step="0.1" value="1"></div><div><div class="label">Risk $</div><input id="riskAmount" type="number" min="0" step="10" value="100"></div></div>
          <div class="ticket-row"><div><div class="label">Stop Loss</div><input id="sl" type="number" step="0.001" placeholder="optional"></div><div><div class="label">Take Profit</div><input id="tp" type="number" step="0.001" placeholder="optional"></div></div>
          <button class="btn-bot full" onclick="fillBotLevels()">Use Best SL/TP Levels</button>
          <button class="btn-grey full" onclick="calculateUnitsFromRisk()">Calculate Units From Risk</button>
          <div class="small">Fast paper mode uses tighter SL/TP so trades close faster. Risk $ only controls fake position size.</div>
          <div class="ticket-row" style="margin-top:8px;"><button id="paperBuyBtn" class="btn-buy" onclick="paperOrder('buy')">PAPER BUY</button><button id="paperSellBtn" class="btn-sell" onclick="paperOrder('sell')">PAPER SELL</button></div>
          <button id="tradeSignalBtn" class="btn-bot full" onclick="tradeBotSignal()">TRADE BOT SIGNAL</button>
          <button class="btn-close full" id="closeBtn" onclick="closePaper()">CLOSE POSITION</button>
          <button class="btn-grey full" onclick="updateStops()">UPDATE SL/TP</button>
          <button class="btn-grey full" onclick="resetPaper()">RESET PAPER ACCOUNT</button>
          <div id="orderStatus" class="small" style="margin-top:10px; min-height:30px;">Ready.</div>
        </div>
      </div>

      <div class="panel">
        <div class="panel-head"><div class="panel-title">Auto Bot</div><span id="autoStatus" class="muted">OFF</span></div>
        <div class="body">
          <div class="ticket-row"><div><div class="label">Min Confidence</div><input id="autoConfidence" type="number" min="1" max="100" step="1" value="70"></div><div><div class="label">Auto Risk $</div><input id="autoRisk" type="number" min="0" step="10" value="100"></div></div>
          <button class="btn-buy full" id="autoOnBtn" onclick="setAutoBot(true)">START AUTO BOT</button>
          <button class="btn-sell full" id="autoOffBtn" onclick="setAutoBot(false)">STOP AUTO BOT</button>
          <div class="small">When ON, the bot opens a paper trade by itself on strong BUY/SELL signals and can close on opposite signal. Open trades appear in the Open Position panel; they move to Recent Closed Trades only after closing.</div>
          <div id="autoDecision" class="small" style="margin-top:8px; color:#ffd166;">Decision: --</div>
        </div>
      </div>

      <div class="panel">
        <div class="panel-head"><div class="panel-title">Open Position</div></div>
        <div class="body"><div id="openPosition" class="small">No open position</div></div>
      </div>

      <div class="panel">
        <div class="panel-head"><div class="panel-title">Bot Journal</div><button class="btn-grey" onclick="refresh(true)">Refresh</button></div>
        <div class="body"><div id="journal" class="journal">--</div></div>
      </div>
    </div>
  </div>
</div>

<script>
let latestData = null;
let countdown = 0;

function money(x){ const n=Number(x||0); return '$'+n.toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2}); }
function num(x,d=3){ if(x===null || x===undefined || x==='') return ''; return Number(x).toFixed(d); }
function pnlClass(x){ return Number(x)>=0 ? 'profit' : 'loss'; }
function setStatus(msg){ document.getElementById('orderStatus').textContent = msg; }

async function refresh(force=false){
  try{
    const res = await fetch('/api/status' + (force ? '?refresh=1' : ''));
    const data = await res.json();
    if(!data.ok) throw new Error(data.error || 'Unknown error');
    latestData = data;
    countdown = data.next_candle_seconds || 0;
    render(data);
  }catch(err){ setStatus('Data error: '+err.message); }
}

function render(data){
  const s=data.signal, p=data.paper;
  document.getElementById('feedStatus').textContent = data.source;
  document.getElementById('tfPill').textContent = data.timeframe;
  document.getElementById('sessionInfo').textContent = data.session.sessions.join(' + ') + ' | ' + data.session.quality;
  document.getElementById('clock').textContent = new Date().toLocaleTimeString();

  const sig=document.getElementById('signal'); sig.textContent=s.action; sig.className='value '+s.action.toLowerCase();
  document.getElementById('confidence').textContent='Confidence '+s.confidence+'%';
  document.getElementById('price').textContent=num(data.price.mid);
  document.getElementById('ohlc').textContent='Paper tick | Yahoo close '+num(data.price.yahoo_mid)+' | O '+num(data.price.open)+' H '+num(data.price.high)+' L '+num(data.price.low);
  document.getElementById('balance').textContent=money(p.balance);
  document.getElementById('equity').textContent='Equity '+money(p.equity)+' | Return '+num(p.return_percent,2)+'%';
  const pnl=Number(p.unrealized_pnl||0); const pnlEl=document.getElementById('openPnl'); pnlEl.textContent=money(pnl); pnlEl.className='value '+pnlClass(pnl);
  document.getElementById('margin').textContent=money(p.margin_used_estimate);
  document.getElementById('freeMargin').textContent='Free margin est. '+money(p.free_margin_estimate);
  document.getElementById('stats').textContent=p.total_trades+' trades';
  document.getElementById('winRate').textContent='W '+p.wins+' / L '+p.losses+' | WR '+num(p.win_rate,1)+'% | PF '+num(p.profit_factor,2);
  const auto = p.auto_bot || {enabled:false,min_confidence:70,units:1};
  document.getElementById('autoStatus').textContent = auto.enabled ? 'ON' : 'OFF';
  document.getElementById('autoStatus').className = auto.enabled ? 'buy' : 'muted';
  document.getElementById('autoConfidence').value = auto.min_confidence || 70;
  document.getElementById('autoRisk').value = auto.risk_amount || 100;
  let decision = auto.last_decision || (auto.enabled ? 'Watching for strong BUY/SELL signal...' : 'Auto bot is OFF.');
  if (p.open_position && p.open_position.entry_reason && p.open_position.entry_reason.startsWith('auto_bot')) {
    decision = 'Auto bot already opened a trade. Watch Open Position; it appears in Recent Closed Trades after closing.';
  }
  document.getElementById('autoDecision').textContent = 'Decision: ' + decision;

  if(p.open_position){
    const pos=p.open_position;
    document.getElementById('positionMini').textContent=pos.direction.toUpperCase()+' '+pos.units+' @ '+num(pos.entry_price);
    document.getElementById('openPosition').innerHTML=positionTable(pos);
    document.getElementById('closeBtn').disabled=false;
    document.getElementById('paperBuyBtn').disabled=true;
    document.getElementById('paperSellBtn').disabled=true;
    document.getElementById('tradeSignalBtn').disabled=true;
  } else {
    document.getElementById('positionMini').textContent='No open position';
    document.getElementById('openPosition').textContent='No open position';
    document.getElementById('closeBtn').disabled=true;
    document.getElementById('paperBuyBtn').disabled=false;
    document.getElementById('paperSellBtn').disabled=false;
    document.getElementById('tradeSignalBtn').disabled=false;
  }

  document.getElementById('analysis').textContent =
    'ACTION: '+s.action+'\n'+
    'CONFIDENCE: '+s.confidence+'%\n'+
    'ENTRY IDEA: '+num(s.close)+'\n'+
    'STOP LOSS IDEA: '+(s.stop_loss ? num(s.stop_loss) : 'none')+'\n'+
    'TAKE PROFIT IDEA: '+(s.take_profit ? num(s.take_profit) : 'none')+'\n\n'+
    'WHY:\n'+s.reasons.map(r=>'• '+r).join('\n')+'\n\n'+
    'NOTE: PnL uses paper tick simulation between Yahoo candles. Yahoo data can be delayed. This is paper trading only.';

  renderReport(p.report || {});
  renderHistory(p.closed_trades || []);
  renderJournal(p.event_log || []);
  renderChart(data);
}

function positionTable(pos){
  return `<table>
    <tr><th>ID</th><td>${pos.id}</td></tr>
    <tr><th>Side</th><td class="${pos.side==='buy'?'buy':'sell'}">${pos.side.toUpperCase()}</td></tr>
    <tr><th>Units</th><td>${pos.units}</td></tr>
    <tr><th>Entry</th><td>${num(pos.entry_price)}</td></tr>
    <tr><th>Current</th><td>${num(pos.current_price)}</td></tr>
    <tr><th>Stop Loss</th><td class="loss">${pos.stop_loss ? num(pos.stop_loss) : 'none'}</td></tr>
    <tr><th>Take Profit</th><td class="profit">${pos.take_profit ? num(pos.take_profit) : 'none'}</td></tr>
    <tr><th>Open PnL</th><td class="${pnlClass(pos.unrealized_pnl)}">${money(pos.unrealized_pnl)}</td></tr>
    <tr><th>Reason</th><td>${pos.entry_reason}</td></tr>
  </table>`;
}

function renderReport(r){
  if(!r || !r.verdict){ document.getElementById('report').innerHTML='<span class="muted">No report yet.</span>'; return; }
  document.getElementById('report').innerHTML = `<table>
    <tr><th>Verdict</th><td>${r.verdict}</td></tr>
    <tr><th>Closed Trades</th><td>${r.closed_trades}</td></tr>
    <tr><th>Auto Trades</th><td>${r.auto_trades} | PnL ${money(r.auto_pnl)}</td></tr>
    <tr><th>Manual Trades</th><td>${r.manual_trades} | PnL ${money(r.manual_pnl)}</td></tr>
    <tr><th>Avg Win</th><td class="profit">${money(r.avg_win)}</td></tr>
    <tr><th>Avg Loss</th><td class="loss">${money(r.avg_loss)}</td></tr>
    <tr><th>Expectancy</th><td class="${pnlClass(r.expectancy)}">${money(r.expectancy)} / trade</td></tr>
    <tr><th>Largest Win/Loss</th><td><span class="profit">${money(r.largest_win)}</span> / <span class="loss">${money(r.largest_loss)}</span></td></tr>
  </table>`;
}

function renderHistory(trades){
  if(!trades.length){ document.getElementById('history').innerHTML='<span class="muted">No closed trades yet. If the bot opened a trade, check the Open Position panel. It will appear here after closing.</span>'; return; }
  const recent=trades.slice(-10).reverse();
  let html='<table><tr><th>Side</th><th>Entry</th><th>Exit</th><th>PnL</th><th>Reason</th></tr>';
  for(const t of recent){ html += `<tr><td>${t.side.toUpperCase()}</td><td>${num(t.entry_price)}</td><td>${num(t.exit_price)}</td><td class="${pnlClass(t.pnl)}">${money(t.pnl)}</td><td>${t.exit_reason}</td></tr>`; }
  html+='</table>'; document.getElementById('history').innerHTML=html;
}

function renderJournal(events){
  if(!events.length){ document.getElementById('journal').innerHTML='<span class="muted">No journal events yet.</span>'; return; }
  document.getElementById('journal').innerHTML = events.slice(-18).reverse().map(e=>`<div class="journal-item"><span class="muted">${new Date(e.time).toLocaleTimeString()}</span><br><b>${e.type}</b> — ${e.message}</div>`).join('');
}

function renderChart(data){
  const c=data.candles, p=data.paper;
  const traces=[
    {x:c.time,open:c.open,high:c.high,low:c.low,close:c.close,type:'candlestick',name:'Gold',increasing:{line:{color:'#00d4aa'}},decreasing:{line:{color:'#ff5c5c'}}},
    {x:c.time,y:c.ema9,type:'scatter',mode:'lines',name:'EMA 9',line:{color:'#00d4aa',width:1}},
    {x:c.time,y:c.ema21,type:'scatter',mode:'lines',name:'EMA 21',line:{color:'#ffd166',width:1}},
    {x:c.time,y:c.vwap,type:'scatter',mode:'lines',name:'VWAP',line:{color:'#58a6ff',width:1}},
    {x:c.time,y:c.rsi,type:'scatter',mode:'lines',name:'RSI',yaxis:'y2',line:{color:'#a371f7',width:1}}
  ];
  const shapes=[], annotations=[];
  if(p.open_position){
    const pos=p.open_position;
    function hline(y,color,label){ shapes.push({type:'line',xref:'paper',x0:0,x1:1,y0:y,y1:y,line:{color,width:1,dash:'dot'}}); annotations.push({xref:'paper',x:1,y,text:label,showarrow:false,font:{color}}); }
    hline(pos.entry_price,'#ffffff','ENTRY');
    if(pos.stop_loss) hline(pos.stop_loss,'#ff5c5c','SL');
    if(pos.take_profit) hline(pos.take_profit,'#00d4aa','TP');
  }
  Plotly.react('chart',traces,{
    paper_bgcolor:'#0d1320',plot_bgcolor:'#0d1320',font:{color:'#e6edf3'},margin:{l:45,r:55,t:25,b:35},hovermode:'x unified',
    xaxis:{rangeslider:{visible:false},gridcolor:'#1d2738'},yaxis:{domain:[0.25,1],title:'Price',gridcolor:'#1d2738'},yaxis2:{domain:[0,0.18],title:'RSI',range:[0,100],gridcolor:'#1d2738'},legend:{orientation:'h'},shapes,annotations
  },{responsive:true});
}

function fillBotLevels(){ if(!latestData) return; const s=latestData.signal; document.getElementById('sl').value=s.stop_loss?num(s.stop_loss):''; document.getElementById('tp').value=s.take_profit?num(s.take_profit):''; calculateUnitsFromRisk(); }
function calculateUnitsFromRisk(){
  if(!latestData) return;
  const risk=Number(document.getElementById('riskAmount').value||0);
  const sl=Number(document.getElementById('sl').value||0);
  const entry=Number(latestData.price.mid||latestData.signal.close);
  if(risk>0 && sl>0){
    const dist=Math.abs(entry-sl);
    if(dist>0){ document.getElementById('units').value=Math.max(0.01, risk/dist).toFixed(3); }
  }
}
function payload(){ return {units:Number(document.getElementById('units').value||1), risk_amount:Number(document.getElementById('riskAmount').value||0), stop_loss:document.getElementById('sl').value, take_profit:document.getElementById('tp').value}; }
async function post(path,data={}){ const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}); const j=await r.json(); if(!j.ok) throw new Error(j.error||'Request failed'); return j; }
async function paperOrder(side){ if(!confirm('Open PAPER '+side.toUpperCase()+'?')) return; try{ setStatus('Opening paper '+side+'...'); await post('/api/paper/order',{side,...payload()}); setStatus('Paper '+side.toUpperCase()+' opened ✅'); refresh(true); }catch(e){ setStatus('Order error: '+e.message); } }
async function tradeBotSignal(){ if(!latestData) return; const a=latestData.signal.action; if(a==='WAIT'){ alert('Bot says WAIT. No trade.'); return; } fillBotLevels(); const side=a==='BUY'?'buy':'sell'; if(!confirm('Bot says '+a+'. Open paper trade?')) return; try{ await post('/api/paper/order',{side,use_signal:true,...payload()}); setStatus('Bot signal trade opened ✅'); refresh(true); }catch(e){ setStatus('Bot trade error: '+e.message); } }
async function closePaper(){ if(!confirm('Close current paper position?')) return; try{ await post('/api/paper/close',{}); setStatus('Position closed ✅'); refresh(true); }catch(e){ setStatus('Close error: '+e.message); } }
async function updateStops(){ try{ await post('/api/paper/update',payload()); setStatus('SL/TP updated ✅'); refresh(true); }catch(e){ setStatus('Update error: '+e.message); } }
async function resetPaper(){ if(!confirm('Reset paper account and erase history?')) return; try{ await post('/api/paper/reset',{}); setStatus('Paper account reset ✅'); refresh(true); }catch(e){ setStatus('Reset error: '+e.message); } }
async function setAutoBot(enabled){
  try{
    const min_confidence=Number(document.getElementById('autoConfidence').value||70);
    const risk_amount=Number(document.getElementById('autoRisk').value||100);
    await post('/api/auto-bot',{enabled,min_confidence,risk_amount,close_on_opposite:true});
    setStatus(enabled ? 'Auto bot started ✅' : 'Auto bot stopped ✅');
    refresh(true);
  }catch(e){ setStatus('Auto bot error: '+e.message); }
}

setInterval(()=>{ countdown=Math.max(0,countdown-1); const tf=latestData?latestData.timeframe:'1m'; document.getElementById('nextCandle').textContent='Next '+tf+' candle ~ '+countdown+'s'; document.getElementById('clock').textContent=new Date().toLocaleTimeString(); },1000);
refresh(true); setInterval(()=>refresh(false),3000);
</script>
</body>
</html>
"""


class DashboardHandler(BaseHTTPRequestHandler):
    def _send_json(self, payload: Dict[str, Any], status: int = 200):
        data = json.dumps(json_safe(payload)).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == '/':
            body = HTML.encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if parsed.path == '/api/status':
            try:
                force_refresh = 'refresh=1' in parsed.query
                state, df = build_state(force_refresh=force_refresh)
                payload = {'ok': True, **state, 'candles': candles_payload(df)}
                self._send_json(payload)
            except Exception as e:
                self._send_json({'ok': False, 'error': str(e)}, status=500)
            return

        self.send_error(404)

    def do_POST(self):
        parsed = urlparse(self.path)
        try:
            length = int(self.headers.get('Content-Length', '0'))
            body = self.rfile.read(length).decode('utf-8') if length else '{}'
            data = json.loads(body)
            paper = PaperAccount()

            if parsed.path == '/api/paper/order':
                state, _ = build_state(force_refresh=True)
                signal = state['signal']
                side = data.get('side', '').lower()
                if side not in {'buy', 'sell'}:
                    raise RuntimeError('side must be buy or sell')

                units = float(data.get('units') or DEFAULT_UNITS)
                risk_amount = float(data.get('risk_amount') or 0)
                use_signal = bool(data.get('use_signal'))
                sl_raw = data.get('stop_loss')
                tp_raw = data.get('take_profit')
                entry_price = float(state['price']['mid'])
                auto_sl, auto_tp = default_order_levels(side, entry_price, float(signal.get('atr') or 0))
                # If empty, always create professional levels around the entry.
                # BUY: SL below / TP above. SELL: SL above / TP below.
                sl = float(sl_raw) if sl_raw not in {None, ''} else auto_sl
                tp = float(tp_raw) if tp_raw not in {None, ''} else auto_tp
                if side == 'buy' and not (sl < entry_price < tp):
                    raise RuntimeError('For BUY, stop loss must be below entry and take profit above entry.')
                if side == 'sell' and not (tp < entry_price < sl):
                    raise RuntimeError('For SELL, stop loss must be above entry and take profit below entry.')
                stop_distance = abs(entry_price - sl)
                if risk_amount > 0 and stop_distance > 0:
                    units = max(0.01, round(risk_amount / stop_distance, 3))
                reason = f"bot_signal_{signal['action']}_confidence_{signal['confidence']}" if use_signal else f"manual_{side}"

                result = paper.open_position(
                    side=side,
                    price=entry_price,
                    units=units,
                    stop_loss=sl,
                    take_profit=tp,
                    reason=reason,
                    confidence=signal.get('confidence'),
                )
                MARKET_CACHE['time'] = 0
                self._send_json({'ok': True, 'paper': result})
                return

            if parsed.path == '/api/paper/close':
                state, _ = build_state(force_refresh=True)
                result = paper.close_position(price=float(state['price']['mid']), reason='manual_close')
                MARKET_CACHE['time'] = 0
                self._send_json({'ok': True, 'paper': result})
                return

            if parsed.path == '/api/paper/update':
                sl_raw = data.get('stop_loss')
                tp_raw = data.get('take_profit')
                sl = float(sl_raw) if sl_raw not in {None, ''} else None
                tp = float(tp_raw) if tp_raw not in {None, ''} else None
                result = paper.update_position(stop_loss=sl, take_profit=tp)
                MARKET_CACHE['time'] = 0
                self._send_json({'ok': True, 'paper': result})
                return

            if parsed.path == '/api/paper/reset':
                result = paper.reset()
                MARKET_CACHE['time'] = 0
                self._send_json({'ok': True, 'paper': result})
                return

            if parsed.path == '/api/auto-bot':
                enabled = bool(data.get('enabled'))
                min_confidence = float(data.get('min_confidence') or 70)
                units = float(data.get('units') or DEFAULT_UNITS)
                risk_amount = float(data.get('risk_amount') or 100)
                close_on_opposite = bool(data.get('close_on_opposite', True))
                result = paper.set_auto_bot(
                    enabled=enabled,
                    min_confidence=min_confidence,
                    units=units,
                    risk_amount=risk_amount,
                    close_on_opposite=close_on_opposite,
                )
                MARKET_CACHE['time'] = 0
                self._send_json({'ok': True, 'paper': result})
                return

            self.send_error(404)
        except Exception as e:
            self._send_json({'ok': False, 'error': str(e)}, status=500)

    def log_message(self, format, *args):
        return


def main():
    server = ReusableThreadingHTTPServer((HOST, PORT), DashboardHandler)
    url = f'http://{HOST}:{PORT}'
    print('=' * 70)
    print('🥇 Gold Bot Pro Paper Trading Terminal')
    print('=' * 70)
    print(f'Open: {url}')
    print('Professional paper mode: Yahoo data + fake-money execution.')
    print('Keep this terminal open. Press Ctrl+C to stop.')
    print('=' * 70)

    threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\nStopping dashboard...')
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
