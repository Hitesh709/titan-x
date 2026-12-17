# TitanX TejHQ Phase 4 — QA and Backtest Audit

## Scope
Phase 4 adds regression coverage around the TejHQ historical-data SMA crossover endpoint. It does not claim that the live upstream provider, local build, or Vercel deployment has been verified.

## Code review findings
- SMA values are calculated using the current day's close, but the strategy uses the completed prior day's signal for execution on the next available day's close. This avoids using a same-day signal to trade at that same close.
- The simulation is long-only, fully invested, and models a configurable one-way fee in basis points on both buys and sells.
- An open holding is marked to market in final equity and disclosed as an open position rather than forced into an artificial final-day sale.
- Invalid/non-positive close values are skipped and valid rows are sorted chronologically before simulation.
- The returned period reflects the first and last valid rows received, which can differ from requested dates if the provider omits sessions.

## Regression tests added
`tests/test_tejhq_backtest.py` checks:
1. Basic backtest flow, fee values, equity curve, and closed-trade metrics.
2. Rejection when fast SMA is equal to or above slow SMA.
3. Rejection when valid history is too short.
4. Invalid close-row filtering and chronological sorting.

## Verification still required
Run from the repository root with Python 3.12 and project dependencies installed:

```bash
python -m pytest tests/test_tejhq_backtest.py -q
ruff check src/titan_x/api/v1/tejhq_history.py src/titan_x/services/tejhq_market_data.py tests/test_tejhq_backtest.py
ruff format --check src/titan_x/api/v1/tejhq_history.py src/titan_x/services/tejhq_market_data.py tests/test_tejhq_backtest.py
```

Then verify the endpoint against a valid TejHQ symbol and date range in a configured deployment. API key and data-use rights depend on the TejHQ plan; keep provider secrets server-side. Daily EOD data is not intraday or real-time data. Backtests are research simulations, not investment advice.
