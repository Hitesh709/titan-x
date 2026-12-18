# TejHQ TitanX — Phase 8 to 10 Implementation

## Phase 8 — Portfolio risk and allocation
Endpoint: `POST /api/v1/market-history/portfolio/risk-allocation`

Supports 2–10 distinct symbols, NSE/BSE, date window, initial capital, one-way fee assumption and equal-weight or inverse-volatility weighting. Daily close returns are calculated on dates common to all symbols. Response includes historical annualized volatility per symbol, selected/equal/inverse-volatility weights, equity curve, net return, CAGR, annualized portfolio volatility, Sharpe ratio and max drawdown.

Inverse-volatility weighting is a simple historical risk heuristic. It is not mean-variance optimization or a prediction of future returns. Simulation uses fractional shares, buy-and-hold and one entry fee; excludes taxes, slippage, ongoing rebalance and dividends unless incorporated in adjusted provider prices.

## Phase 9 — Portfolio risk dashboard
Frontend route: `/dashboard/tej-portfolio-risk`

Form supports exchange, symbols, date window, capital and weighting mode; displays risk/performance metrics and allocation weights. Uses existing API client.

## Phase 10 — Walk-forward SMA research
Endpoint: `POST /api/v1/market-history/backtest/walk-forward-sma`

The strategy parameter grid is bounded to 20 combinations. It ranks fast/slow SMA combinations using the earlier training segment, then evaluates the selected parameters over a later chronological test segment. Test trades execute at daily closes using the previous day's completed SMA signal; train prices are used for indicator warm-up. Reports the test equity curve, trade log, return, CAGR, drawdown and buy-and-hold benchmark.

The test simulation begins flat with fresh initial capital; it does not carry a training account's cash/position forward. Treat as research diagnostic. Include realistic slippage, corporate actions, survivorship bias and further out-of-sample validation before using results.

## Verification status
Regression tests added in `tests/test_tejhq_portfolio_risk.py`. They have not been executed in this chat. Live TejHQ API verification, frontend build/typecheck and Vercel deployment remain pending. Check TejHQ usage terms for commercial customer-facing deployment; daily EOD data is not live/intraday.
