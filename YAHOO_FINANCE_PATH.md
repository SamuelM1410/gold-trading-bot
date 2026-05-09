# Yahoo Finance Trading Bot Path

This is the simple path for building the bot without broker/API problems.

## Current Decision

We will use **Yahoo Finance** first.

Yahoo Finance gives us:

- Gold data from `GC=F`
- Candles like 1m, 5m, 15m, 1h
- Data for indicators
- Data for backtesting
- Data for a visual dashboard

Yahoo Finance does **not** place real trades. For now, this is good because we need to make the strategy useful before connecting any broker.

---

## Phase 1 — Visual Signal Dashboard

Goal: See what the bot sees.

Status: Started.

Commands:

```bash
cd trading-bot
python3 web_dashboard.py
```

Or double-click:

```txt
Open Gold Dashboard.command
```

Dashboard shows:

- Gold chart
- Current price
- EMA 9
- EMA 21
- VWAP
- RSI
- BUY / SELL / WAIT signal
- Reasons for the signal

Success criteria:

- Dashboard opens in browser
- Chart refreshes
- Signal is easy to understand
- You can visually compare the bot signal with the chart

---

## Phase 2 — Built-in Paper Trading

Goal: Practice fake trades without broker account.

Status: Implemented first version.

The dashboard now has:

- Fake starting balance: `$10,000`
- Manual paper BUY button
- Manual paper SELL button
- Trade Bot Signal button
- Close Position button
- Reset Paper Account button
- Open position display
- PnL display
- Trade history
- Win/loss stats

This feels like a demo trading platform but uses Yahoo Finance data.

Success criteria:

- You can click BUY/SELL in the dashboard ✅
- The dashboard tracks fake PnL ✅
- Trades are saved locally ✅
- No broker login needed ✅

Paper data is saved locally at:

```txt
database/paper_account.json
```

---

## Phase 3 — Strategy Improvement

Goal: Stop using bad signals.

We will test and improve:

- VWAP strategy
- EMA crossover strategy
- Support/resistance strategy
- Time/session filters
- Better stop loss and take profit
- Better confidence scoring

Success criteria before broker demo:

- Positive backtest on multiple weeks/months
- More than 50 sample trades
- Profit factor above 1.2
- Max drawdown acceptable
- Strategy makes visual sense on chart

---

## Phase 4 — Auto Paper Signals

Goal: Let the bot record signals automatically.

We will add:

- Auto-detect new candle
- Save every BUY/SELL/WAIT signal
- Paper trade mode that can auto-enter fake trades
- Alerts when a new setup appears

Success criteria:

- Bot can run while dashboard is open
- New signals appear automatically
- Paper results are tracked over time

---

## Phase 5 — Broker Connection Later

Only after the Yahoo paper bot is useful.

Possible broker/API options:

- OANDA REST API if account/API works
- Capital.com demo API if API key works
- Interactive Brokers paper trading
- Other broker with Mac-friendly API

We will not connect real money until the paper system proves itself.

---

## Simple Rule

Do not rush into broker/demo execution until the visual Yahoo bot gives signals that make sense.

Build order:

```txt
Yahoo chart → visual signals → paper dashboard → better strategy → broker demo later
```
