# Phase 14 — Multi-Strategy Portfolio Engine & Benchmark Analysis

## Backend
- Module: `src/titan_x/api/v1/tejhq_multi_strategy.py`
- Endpoint: `POST /api/v1/market-history/backtest/multi-strategy-allocation`
- Blends an SMA momentum rotation sleeve and passive equal-weight buy-and-hold sleeve with configurable capital percentages.
- Rotation sleeve supports periodic rebalancing, position limits and max weight caps.
- Equal-weight or inverse-realized-volatility risk allocation uses trailing daily data.
- Reports separate sleeve and combined metrics, equity curves, rebalance/risk weights, trade log and ending holdings.
- Common date alignment, transaction fees, fractional shares and cash-aware buys.

## Frontend
Route: `/dashboard/tej-multi-strategy`
- Universe, date, capital, SMA, rebalance, position, fee, sleeve allocation and risk-weighting controls.
- Combined / strategy / benchmark performance metrics.
- Combined, strategy and passive benchmark equity curves.
- Rebalance weights and trade history.

## Tests
`tests/test_tejhq_multi_strategy.py` includes tests for response/curve shapes, sleeve capital allocation, invalid sleeve weights, SMA validation and common date alignment.

## Caveats
- Historical daily EOD simulation, not real portfolio management or live trading.
- Passive benchmark sleeve is buy-and-hold; no benchmark rebalancing after initial allocation.
- Inverse volatility is a heuristic, not optimized portfolio theory; it does not model correlation directly.
- Signal execution assumed at current daily close using previous completed daily bars.
- Taxes, slippage, market impact, liquidity and fill/gap behavior excluded; fractional shares assumed.
- Survivorship bias and overfitting remain risks. Not investment advice or future return prediction.

## Verification
Files are committed and GitHub-confirmed. Python tests, frontend build/typecheck, live TejHQ API and Vercel deployment remain unverified.
