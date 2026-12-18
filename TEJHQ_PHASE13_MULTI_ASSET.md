# Phase 13 — Multi-Asset SMA Rotation Backtest

## New API
`POST /api/v1/market-history/backtest/multi-asset-sma-rotation`

Module: `src/titan_x/api/v1/tejhq_multi_asset.py`

## Model
- User-supplied NSE/BSE universe (2–10 symbols)
- Daily fast/slow SMA momentum filter
- At scheduled common trading-row intervals, select up to N eligible symbols ranked by fast/slow SMA spread
- Equal target weights subject to per-position cap; unallocated capital stays cash
- Signal computed from prior completed daily bars, allocation traded at current close
- Fractional holdings, fee assumptions, daily marked-to-market equity curve, rebalance log, trade log and ending holdings
- CAGR, net return, maximum drawdown, annualized Sharpe and volatility

## Dashboard
Route: `/dashboard/tej-multi-asset`
Controls universe, period, SMA periods, capital, costs, rebalance cadence, position count and maximum weight. Displays portfolio metrics, sampled equity curve, selection history and ending holdings.

## QA
Regression tests added in `tests/test_tejhq_multi_asset.py` for basic result shape, invalid SMA, duplicate symbols, position count validation and common-date alignment.

## Limitations
Daily EOD research simulation only. No real-time execution, taxes, slippage, dividend modeling beyond adjusted prices, liquidity/impact or fill/gap simulation. A historical universe can introduce survivorship bias. Strategy selection and rebalance choices may overfit; results are not forecasts or investment advice. Tests, frontend build, live data and deployment still require execution/verification.


## Router registration
The API v1 registry auto-discovers module files, so this new router is picked up without a manual registry entry.

## Verification
Python regression tests, frontend build/typecheck, live TejHQ API and deployment are pending. This phase is code committed, not yet test/deployment certified.
