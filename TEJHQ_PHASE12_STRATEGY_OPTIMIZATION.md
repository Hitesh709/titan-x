# Phase 12 — Strategy Optimization Dashboard

Frontend route: `/dashboard/tej-strategy-optimization`

## Features
- NSE/BSE ticker and date range selectors
- Adjustable capital and one-way fee assumptions
- Fast and slow SMA parameter grid inputs
- Compare-SMA mode ranks bounded parameter combinations using historical net return, displaying CAGR, max drawdown, Sharpe, trade count and performance vs buy-and-hold
- Walk-forward mode uses the existing chronological train/test endpoint; parameters are selected using earlier training rows, then tested on the later period
- Training ranking, chosen parameters, train/test dates and test metrics are shown distinctly

## Guardrails and limitations
- Grid comparison endpoint is limited to 12 combinations; walk-forward endpoint limits valid parameter pairs to 20.
- In-sample grid rankings can overfit. Walk-forward provides a stronger test but is still a single historical split, not proof of future performance.
- Daily EOD closes only; no intraday execution, live orders, or investment advice.
- API calls, Python tests, frontend build/typecheck, live TejHQ and Vercel deployment have not been verified as part of this phase.
