# TitanX Phase 7 — Portfolio Backtesting

## API
POST `/api/v1/market-history/backtest/portfolio`

Example body:
```json
{
  "exchange": "nse",
  "symbols": ["RELIANCE", "TCS", "INFY"],
  "start": "2020-01-01",
  "end": "2025-12-31",
  "fast_sma": 20,
  "slow_sma": 50,
  "initial_capital": 100000,
  "fee_bps": 10
}
```

The endpoint retrieves each symbol's daily history, aligns the series to dates shared by every asset, invests equal amounts at the first common close, and returns portfolio equity, allocations, total return, CAGR, max drawdown, annualized Sharpe and volatility.

## Current scope / limitations
This is an equal-weight buy-and-hold baseline, not a signal-driven multi-stock strategy or dynamic rebalance engine. SMA fields are validated for consistent request conventions but are not used to trigger portfolio trades in this baseline. It assumes fractional shares and one initial entry fee, excludes taxes/slippage and ongoing rebalance costs, and relies on common-date coverage. Provider requests are sequential; larger symbol lists may take longer. Historical results can overfit and are not forecasts or investment advice.

## QA
Tests added for equal-weight allocation, common date series, expected portfolio valuation, and duplicate-symbol validation. Test execution, live provider validation, frontend UI, and deployment remain unverified.
