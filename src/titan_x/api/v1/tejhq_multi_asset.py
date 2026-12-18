"""Multi-asset daily-close SMA rotation backtest with periodic rebalancing."""
from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from titan_x.services.tejhq_market_data import TejHQError, get_ohlcv

router = APIRouter(prefix="/market-history", tags=["TejHQ Multi-Asset Strategy"])


class RotationRequest(BaseModel):
    exchange: Literal["nse", "bse"] = "nse"
    symbols: list[str] = Field(min_length=2, max_length=10)
    start: date
    end: date
    fast_sma: int = Field(default=20, ge=2, le=200)
    slow_sma: int = Field(default=50, ge=3, le=300)
    initial_capital: float = Field(default=100000, gt=0, le=1000000000)
    fee_bps: float = Field(default=10, ge=0, le=500)
    rebalance_every: int = Field(default=20, ge=1, le=252)
    max_positions: int = Field(default=3, ge=1, le=10)
    max_weight_pct: float = Field(default=40, gt=0, le=100)


@router.post("/backtest/multi-asset-sma-rotation")
async def multi_asset_sma_rotation(request: RotationRequest):
    """At rebalance dates, rank symbols with fast SMA > slow SMA and equal-weight top picks.

    Signals use the prior completed daily close; portfolio weights are established
    at the current close. Unselected assets/cash remain in cash until next rebalance.
    Fractional shares are allowed; all holdings are marked to daily closes.
    """
    if request.fast_sma >= request.slow_sma:
        raise HTTPException(status_code=422, detail="fast_sma must be lower than slow_sma")
    symbols = list(dict.fromkeys(s.strip().upper() for s in request.symbols if s.strip()))
    if len(symbols) < 2:
        raise HTTPException(status_code=422, detail="Provide at least two distinct non-empty symbols")
    if request.max_positions > len(symbols):
        raise HTTPException(status_code=422, detail="max_positions cannot exceed the number of symbols")
    if request.max_weight_pct * request.max_positions < 100:
        raise HTTPException(status_code=422, detail="max_weight_pct * max_positions must allow full investment")

    prices: dict[str, dict[str, float]] = {}
    for symbol in symbols:
        try:
            rows = await get_ohlcv(request.exchange, symbol, request.start, request.end)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=f"{symbol}: {exc}") from exc
        except TejHQError as exc:
            raise HTTPException(status_code=502, detail=f"{symbol}: {exc}") from exc
        values: dict[str, float] = {}
        for row in rows:
            try:
                close = float(row["close"])
                day = str(row["date"])
                if close > 0:
                    values[day] = close
            except (KeyError, TypeError, ValueError):
                continue
        if not values:
            raise HTTPException(status_code=422, detail=f"No valid closing prices for {symbol}")
        prices[symbol] = values

    dates = sorted(set.intersection(*(set(values) for values in prices.values())))
    required = request.slow_sma + 2
    if len(dates) < required:
        raise HTTPException(status_code=422, detail=f"Need at least {required} common daily rows")

    cash = request.initial_capital
    holdings: dict[str, float] = {}
    fee_rate = request.fee_bps / 10000
    curve: list[dict[str, float | str]] = []
    trades: list[dict[str, float | str]] = []
    selections: list[dict[str, object]] = []
    rebalance_days = list(range(required - 1, len(dates), request.rebalance_every))
    if not rebalance_days or rebalance_days[-1] != len(dates) - 1:
        rebalance_days.append(len(dates) - 1)
    rebalance_set = set(rebalance_days)

    for index, day in enumerate(dates):
        daily_prices = {symbol: prices[symbol][day] for symbol in symbols}
        equity = cash + sum(qty * daily_prices[symbol] for symbol, qty in holdings.items())

        if index in rebalance_set and index >= request.slow_sma:
            # Use only prices through the prior row to form today's rebalance signal.
            prior = index - 1
            ranked: list[tuple[float, str]] = []
            for symbol in symbols:
                history = [prices[symbol][dates[j]] for j in range(prior - request.slow_sma + 1, prior + 1)]
                fast = sum(history[-request.fast_sma:]) / request.fast_sma
                slow = sum(history) / request.slow_sma
                if fast > slow:
                    ranked.append((fast / slow - 1, symbol))
            ranked.sort(reverse=True)
            selected = [symbol for _, symbol in ranked[:request.max_positions]]
            weight = min(1 / len(selected), request.max_weight_pct / 100) if selected else 0.0
            target_weights = {symbol: weight for symbol in selected}
            # If cap prevents full investment, leftover remains cash; no forced leverage.
            for symbol in list(holdings):
                target = equity * target_weights.get(symbol, 0.0)
                current = holdings[symbol] * daily_prices[symbol]
                delta_value = target - current
                if delta_value < -0.005:
                    sell_value = -delta_value
                    fee = sell_value * fee_rate
                    qty = min(holdings[symbol], sell_value / daily_prices[symbol])
                    proceeds = qty * daily_prices[symbol]
                    cash += proceeds - fee
                    holdings[symbol] -= qty
                    trades.append({"date": day, "symbol": symbol, "side": "SELL",
                                   "price": daily_prices[symbol], "shares": qty, "fee": fee})
                    if holdings[symbol] <= 1e-10:
                        del holdings[symbol]
            # Recompute equity after sells/fees, then buy selected assets to target weights.
            equity = cash + sum(qty * daily_prices[symbol] for symbol, qty in holdings.items())
            for symbol in selected:
                target_value = equity * target_weights[symbol]
                current_value = holdings.get(symbol, 0.0) * daily_prices[symbol]
                buy_value = max(0.0, target_value - current_value)
                affordable = cash / (1 + fee_rate)
                buy_value = min(buy_value, affordable)
                if buy_value > 0.005:
                    qty = buy_value / daily_prices[symbol]
                    fee = buy_value * fee_rate
                    cash -= buy_value + fee
                    holdings[symbol] = holdings.get(symbol, 0.0) + qty
                    trades.append({"date": day, "symbol": symbol, "side": "BUY",
                                   "price": daily_prices[symbol], "shares": qty, "fee": fee})
            selections.append({"date": day, "selected_symbols": selected,
                               "signal_candidates": len(ranked), "target_weight_pct": round(weight * 100, 2)})

        equity = cash + sum(qty * daily_prices[symbol] for symbol, qty in holdings.items())
        curve.append({"date": day, "equity": round(equity, 2)})

    values = [float(point["equity"]) for point in curve]
    returns = [values[i] / values[i - 1] - 1 for i in range(1, len(values)) if values[i - 1] > 0]
    mean = sum(returns) / len(returns) if returns else 0.0
    variance = sum((x - mean) ** 2 for x in returns) / (len(returns) - 1) if len(returns) > 1 else 0.0
    vol = variance ** 0.5
    peak, drawdown = request.initial_capital, 0.0
    for value in values:
        peak = max(peak, value)
        if peak:
            drawdown = max(drawdown, (peak - value) / peak)
    elapsed = max((date.fromisoformat(dates[-1]) - date.fromisoformat(dates[0])).days, 1)
    years = elapsed / 365.25
    final = values[-1]
    cagr = ((final / request.initial_capital) ** (1 / years) - 1) * 100 if final > 0 else -100.0

    return {
        "provider": "TejHQ / Tej Bazaar",
        "strategy": "Daily SMA momentum rotation with periodic rebalance",
        "exchange": request.exchange.upper(), "symbols": symbols,
        "period": {"from": dates[0], "to": dates[-1]},
        "parameters": {"fast_sma": request.fast_sma, "slow_sma": request.slow_sma,
                       "rebalance_every_common_rows": request.rebalance_every,
                       "max_positions": request.max_positions, "max_weight_pct": request.max_weight_pct,
                       "fee_bps_one_way": request.fee_bps},
        "metrics": {"initial_capital": round(request.initial_capital, 2),
                    "final_equity": round(final, 2),
                    "net_return_pct": round((final / request.initial_capital - 1) * 100, 2),
                    "cagr_pct": round(cagr, 2), "max_drawdown_pct": round(drawdown * 100, 2),
                    "annualized_sharpe_ratio": round(mean / vol * (252 ** 0.5), 3) if vol else 0.0,
                    "annualized_volatility_pct": round(vol * (252 ** 0.5) * 100, 2),
                    "rebalance_count": len(selections), "trade_count": len(trades),
                    "ending_cash": round(cash, 2)},
        "equity_curve": curve, "rebalance_log": selections, "trades": trades,
        "ending_holdings": [{"symbol": symbol, "shares": round(qty, 6),
                             "last_close": prices[symbol][dates[-1]],
                             "market_value": round(qty * prices[symbol][dates[-1]], 2)}
                            for symbol, qty in holdings.items()],
        "disclaimer": "Historical daily-close research only, not live portfolio management or investment advice. Signals use prior completed daily bars; rebalances occur at current close. Uses common dates and fractional shares. Excludes taxes, slippage, dividends unless reflected in adjusted prices, liquidity constraints and real-world fill/gap effects. Backtest results can overfit and are not forecasts.",
    }
