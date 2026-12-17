# TitanX TejHQ Phase 5 — Advanced Backtest Analytics

Phase 5 extends the SMA crossover backtest response and dashboard with performance and risk analytics.

## Added API metrics
- CAGR (annualized compound growth over actual calendar duration)
- Annualized Sharpe ratio (daily marked-to-market returns, zero risk-free-rate assumption, 252 trading days/year)
- Annualized volatility
- Win rate and completed round-trip count
- Profit factor from fee-adjusted completed trades (gross positive trade returns divided by absolute gross negative trade returns)
- Buy-and-hold benchmark final equity and return
- Strategy return difference versus buy-and-hold, in percentage points

## Dashboard
The Tej History page now displays these metrics in the backtest results panel alongside final equity, net return, drawdown, and closed trades.

## Interpretation notes
- Metrics are estimates from a simplified daily close simulation; they are not a guarantee of future results.
- Sharpe uses a zero risk-free rate and daily marked-to-market strategy equity changes.
- Buy-and-hold benchmark assumes investment at the first valid close and mark-to-market at the last valid close; fees are not applied to this benchmark.
- CAGR uses calendar days between first and last valid data dates. Short periods can produce unstable annualized values.
- Win rate and profit factor use completed BUY/SELL pairs only; any open position is excluded from realized trade statistics.
- Data availability, exchange holidays, corporate actions, adjusted-price policy, slippage, taxes and provider license should be reviewed before serious research or commercial use.

## Verification
Regression assertions for new metric fields and benchmark values are included in `tests/test_tejhq_backtest.py`. Test execution, frontend build, live TejHQ request, and deployment remain pending until run in the project environment.
