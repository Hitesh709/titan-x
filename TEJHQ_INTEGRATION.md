# TitanX TejHQ / Tej Bazaar Historical Data Integration

## Phase 1 scope
- Fetch daily NSE/BSE OHLCV from TejHQ's documented keyless endpoint.
- Serve validated historical series from TitanX API for frontend charting.
- Provide a baseline long-only SMA crossover backtest with fee assumptions, equity curve, trades and max drawdown.
- Upstream API key, if configured, stays server-side in `TEJHQ_API_KEY`.

## API endpoints
- `GET /api/v1/market-history/ohlcv/{exchange}/{symbol}?from=YYYY-MM-DD&to=YYYY-MM-DD`
- `POST /api/v1/market-history/backtest/sma-crossover`

Example request:
```json
{
  "exchange": "nse",
  "symbol": "RELIANCE",
  "start": "2020-01-01",
  "end": "2025-12-31",
  "fast_sma": 20,
  "slow_sma": 50,
  "initial_capital": 100000,
  "fee_bps": 10
}
```

## Environment
- `TEJHQ_API_BASE_URL=https://api.tejhq.dev` (optional)
- `TEJHQ_API_KEY=` (optional for raw OHLCV; add a free key to access adjusted-price and delivery endpoints later)

## Important limitations / next work
This is daily end-of-day data, not intraday or real-time quotes. Raw close series are not automatically corporate-action-adjusted. For rigorous long-horizon total-return backtests, integrate TejHQ's authenticated `/v1/adjusted` endpoint and explicitly model dividends/corporate actions. Add slippage, taxes, benchmark comparison, position sizing, survivorship-bias controls, walk-forward testing, and strategy validation before marketing results. Data terms say personal-use API tiers are not for commercial product embedding; TitanX needs an appropriate commercial-use tier/permission before offering this integration to customers. Review https://tejhq.dev/data-terms and https://tejhq.dev/docs.
