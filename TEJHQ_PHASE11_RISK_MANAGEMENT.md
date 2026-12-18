# Phase 11 — Advanced Risk Management & Drawdown Protection

## Endpoint
`POST /api/v1/market-history/backtest/risk-managed-sma`

## Features
- SMA long-only entry/exit signals.
- Fractional risk-based position sizing: default risk budget 1% of marked equity per trade, adjustable up to 5%.
- Position value cap, default 95% of available cash.
- Configurable daily-close stop loss (default 8%) and take profit (default 20%).
- Drawdown circuit breaker (default 20%) halts new entries after the threshold is reached.
- Cooldown after exits (default 3 daily rows).
- Daily equity/drawdown curve, trade reasons and fees, CAGR, Sharpe, max drawdown, buy-and-hold comparison.

## Risk caveats
This is a research simulation, not a broker/order integration. Stops and targets execute only at daily close when the close crosses a threshold; gaps and intraday execution are not modeled. The sizing formula estimates risk based on stop distance; losses can exceed the configured budget due to gaps, fees, liquidity and price moves. No parameter guarantees profit or limits actual market loss. No taxes, slippage or investment advice.

## Test status
Regression tests were added in `tests/test_tejhq_risk_controls.py`; tests have not yet been executed. Live TejHQ data, frontend build and Vercel deployment are not verified.
