# TitanX Phase 6 — SMA Strategy Comparison

## Endpoint
POST `/api/v1/market-history/backtest/compare-sma`

Example request:
```json
{
  "exchange": "nse",
  "symbol": "RELIANCE",
  "start": "2020-01-01",
  "end": "2025-12-31",
  "initial_capital": 100000,
  "fee_bps": 10,
  "fast_periods": [5, 10, 20],
  "slow_periods": [30, 50]
}
```

The endpoint evaluates valid fast/slow SMA pairs, ranks them by net return, and returns each candidate's metrics and the highest-return candidate. Grid inputs are limited to 4 fast periods and 4 slow periods, with a maximum of 12 valid combinations. Invalid pairs (fast >= slow) are excluded; an empty valid grid returns HTTP 422.

## Important limitation
Each candidate currently calls the existing historical backtest independently, so a large grid can create multiple provider requests and may be slower or encounter rate limits. Use small grids. The ranking is descriptive, not predictive; parameter selection on the same history can overfit. Test chosen parameters on an untouched out-of-sample interval and include fees, slippage, corporate actions, and benchmark context before drawing conclusions.

## QA status
Regression tests were added for ranking, valid-grid handling, and the combination limit. Test execution, API provider validation, frontend integration, and production deployment have not been verified in this commit.
