# Phase 15 — Portfolio Stress Testing, Drawdown Protection & Risk Alerts

## API
- Module: `src/titan_x/api/v1/tejhq_portfolio_stress.py`
- Endpoint: `POST /api/v1/market-history/portfolio/stress-alerts`
- User-supplied basket (up to 10 stocks), NSE/BSE, date range, capital and optional portfolio weights
- Historical common-date buy-and-hold equity curve
- Daily close-to-close loss flags
- Drawdown warning and critical threshold flags
- Configurable instantaneous negative shock scenarios (e.g. -5%, -10%, -20%, -30%)
- Return, final equity, historical max drawdown, worst daily return and alert count

## Dashboard
Route: `/dashboard/tej-portfolio-stress`
- Portfolio, weights, period, capital, shock and alert threshold controls
- Scenario estimated equity and loss
- Historical daily return/drawdown timeline with risk status
- Risk alerts table

## Tests
`tests/test_tejhq_portfolio_stress.py` covers curve/alert/scenario output, threshold validation, normalized weights, invalid positive shock values and common-date alignment.

## Important boundaries
- This is historical close-based analysis, not live monitoring or automatic drawdown protection/liquidation.
- Instantaneous shocks are simple static scenarios applied to current equity; they are not forecasts and do not model correlations changing under stress.
- Buy-and-hold weights, fractional shares and common-date closes are assumed.
- Intraday/gap risk, taxes, slippage, liquidity and market impact are not modeled.
- No live notifications, broker orders or investment advice.

## Verification
Files are committed and GitHub-confirmed. Python tests, frontend build/typecheck, live TejHQ API and Vercel deployment remain unverified.
