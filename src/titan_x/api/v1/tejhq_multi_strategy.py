"""Multi-strategy allocation backtest: SMA rotation plus buy-and-hold benchmark."""
from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from titan_x.services.tejhq_market_data import TejHQError, get_ohlcv

router = APIRouter(prefix="/market-history", tags=["TejHQ Multi-Strategy"])


class MultiStrategyRequest(BaseModel):
    exchange: Literal["nse", "bse"] = "nse"
    symbols: list[str] = Field(min_length=2, max_length=10)
    start: date
    end: date
    initial_capital: float = Field(default=100000, gt=0, le=1000000000)
    fee_bps: float = Field(default=10, ge=0, le=500)
    fast_sma: int = Field(default=20, ge=2, le=200)
    slow_sma: int = Field(default=50, ge=3, le=300)
    rebalance_every: int = Field(default=20, ge=1, le=252)
    max_positions: int = Field(default=3, ge=1, le=10)
    max_weight_pct: float = Field(default=40, gt=0, le=100)
    risk_allocation: Literal["equal", "inverse_volatility"] = "inverse_volatility"
    risk_lookback: int = Field(default=60, ge=20, le=252)
    strategy_weight_pct: float = Field(default=70, ge=0, le=100)
    benchmark_weight_pct: float = Field(default=30, ge=0, le=100)


def _risk_weights(symbols: list[str], closes: dict[str, dict[str, float]],
                  dates: list[str], index: int, lookback: int, method: str) -> dict[str, float]:
    if method == "equal" or index < lookback:
        return {s: 1 / len(symbols) for s in symbols}
    vols: dict[str, float] = {}
    for symbol in symbols:
        values = [closes[symbol][dates[j]] / closes[symbol][dates[j - 1]] - 1
                  for j in range(index - lookback + 1, index + 1)]
        avg = sum(values) / len(values)
        variance = sum((v - avg) ** 2 for v in values) / max(len(values) - 1, 1)
        vols[symbol] = variance ** 0.5
    inv = {s: 1 / vols[s] if vols[s] > 1e-12 else 0 for s in symbols}
    total = sum(inv.values())
    return {s: inv[s] / total if total else 1 / len(symbols) for s in symbols}


@router.post("/backtest/multi-strategy-allocation")
async def multi_strategy_allocation(request: MultiStrategyRequest):
    """Mix a daily SMA rotation sleeve with a passive equal-weight buy-and-hold sleeve.

    The passive benchmark sleeve is implemented as a comparator, not an order.
    Risk weights use only trailing completed daily returns. Rotation signal uses
    prior-close SMA; current-day close is the assumed rebalance price.
    """
    if request.fast_sma >= request.slow_sma:
        raise HTTPException(status_code=422, detail="fast_sma must be lower than slow_sma")
    if request.strategy_weight_pct + request.benchmark_weight_pct != 100:
        raise HTTPException(status_code=422, detail="strategy_weight_pct and benchmark_weight_pct must sum to 100")
    symbols = list(dict.fromkeys(s.strip().upper() for s in request.symbols if s.strip()))
    if len(symbols) < 2:
        raise HTTPException(status_code=422, detail="Provide at least two distinct symbols")
    if request.max_positions > len(symbols):
        raise HTTPException(status_code=422, detail="max_positions cannot exceed symbol count")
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
        series = {}
        for row in rows:
            try:
                day, close = str(row["date"]), float(row["close"])
                if close > 0:
                    series[day] = close
            except (KeyError, TypeError, ValueError):
                continue
        if not series:
            raise HTTPException(status_code=422, detail=f"No valid closing prices for {symbol}")
        prices[symbol] = series
    dates = sorted(set.intersection(*(set(p) for p in prices.values())))
    required = max(request.slow_sma + 2, request.risk_lookback + 2)
    if len(dates) < required:
        raise HTTPException(status_code=422, detail=f"Need at least {required} common daily rows")

    sleeve_capital = request.initial_capital * request.strategy_weight_pct / 100
    benchmark_capital = request.initial_capital * request.benchmark_weight_pct / 100
    fee_rate = request.fee_bps / 10000
    # Initial benchmark buys equal weights once, charging a single entry fee.
    benchmark_invested = benchmark_capital * (1 - fee_rate)
    benchmark_shares = {s: benchmark_invested / len(symbols) / prices[s][dates[0]] for s in symbols}
    cash, holdings = sleeve_capital, {}
    strategy_curve, benchmark_curve, mixed_curve = [], [], []
    rebalance_log, trade_log = [], []
    rebalances = set(range(required - 1, len(dates), request.rebalance_every))
    if not rebalances or max(rebalances) != len(dates) - 1:
        rebalances.add(len(dates) - 1)

    for i, day in enumerate(dates):
        today = {s: prices[s][day] for s in symbols}
        strategy_equity = cash + sum(q * today[s] for s, q in holdings.items())
        if i in rebalances and i >= request.slow_sma:
            prior = i - 1
            ranked = []
            for s in symbols:
                hist = [prices[s][dates[j]] for j in range(prior - request.slow_sma + 1, prior + 1)]
                fast = sum(hist[-request.fast_sma:]) / request.fast_sma
                slow = sum(hist) / request.slow_sma
                if fast > slow:
                    ranked.append((fast / slow - 1, s))
            ranked.sort(reverse=True)
            selected = [s for _, s in ranked[:request.max_positions]]
            risk_weights = _risk_weights(selected, prices, dates, prior, request.risk_lookback,
                                         request.risk_allocation) if selected else {}
            # Cap normalized risk weights per name; leftover allocation remains cash.
            target_weights = {s: min(risk_weights[s], request.max_weight_pct / 100)
                              for s in selected}
            for s in list(holdings):
                target = strategy_equity * target_weights.get(s, 0)
                current = holdings[s] * today[s]
                if current > target + 0.005:
                    sell_value = current - target
                    qty = min(holdings[s], sell_value / today[s])
                    fee = qty * today[s] * fee_rate
                    cash += qty * today[s] - fee
                    holdings[s] -= qty
                    trade_log.append({"date": day, "symbol": s, "side": "SELL",
                                      "shares": qty, "price": today[s], "fee": fee})
                    if holdings[s] <= 1e-10:
                        del holdings[s]
            strategy_equity = cash + sum(q * today[s] for s, q in holdings.items())
            for s in selected:
                target = strategy_equity * target_weights[s]
                current = holdings.get(s, 0) * today[s]
                buy = min(max(0, target - current), cash / (1 + fee_rate))
                if buy > 0.005:
                    qty, fee = buy / today[s], buy * fee_rate
                    cash -= buy + fee
                    holdings[s] = holdings.get(s, 0) + qty
                    trade_log.append({"date": day, "symbol": s, "side": "BUY",
                                      "shares": qty, "price": today[s], "fee": fee})
            rebalance_log.append({"date": day, "selected_symbols": selected,
                                  "risk_weights_pct": {s: round(target_weights[s] * 100, 2)
                                                       for s in selected}})
        strategy_equity = cash + sum(q * today[s] for s, q in holdings.items())
        benchmark_equity = sum(benchmark_shares[s] * today[s] for s in symbols)
        mixed_equity = strategy_equity + benchmark_equity
        strategy_curve.append({"date": day, "equity": round(strategy_equity, 2)})
        benchmark_curve.append({"date": day, "equity": round(benchmark_equity, 2)})
        mixed_curve.append({"date": day, "equity": round(mixed_equity, 2)})

    def metrics(curve: list[dict[str, float | str]], initial: float) -> dict[str, float]:
        vals = [float(p["equity"]) for p in curve]
        peak, dd = initial, 0.0
        for value in vals:
            peak = max(peak, value)
            dd = max(dd, (peak - value) / peak if peak else 0)
        returns = [vals[j] / vals[j - 1] - 1 for j in range(1, len(vals)) if vals[j - 1] > 0]
        avg = sum(returns) / len(returns) if returns else 0
        var = sum((r - avg) ** 2 for r in returns) / max(len(returns) - 1, 1) if returns else 0
        vol = var ** 0.5
        days = max((date.fromisoformat(dates[-1]) - date.fromisoformat(dates[0])).days, 1)
        years = days / 365.25
        final = vals[-1]
        cagr = ((final / initial) ** (1 / years) - 1) * 100 if final > 0 else -100
        return {"initial_capital": round(initial, 2), "final_equity": round(final, 2),
                "net_return_pct": round((final / initial - 1) * 100, 2),
                "cagr_pct": round(cagr, 2), "max_drawdown_pct": round(dd * 100, 2),
                "annualized_volatility_pct": round(vol * (252 ** 0.5) * 100, 2),
                "annualized_sharpe_ratio": round(avg / vol * (252 ** 0.5), 3) if vol else 0}

    return {"provider": "TejHQ / Tej Bazaar", "exchange": request.exchange.upper(),
            "symbols": symbols, "period": {"from": dates[0], "to": dates[-1]},
            "parameters": request.model_dump(exclude={"start", "end", "symbols"}),
            "strategy_sleeve_metrics": metrics(strategy_curve, sleeve_capital),
            "benchmark_sleeve_metrics": metrics(benchmark_curve, benchmark_capital),
            "combined_metrics": metrics(mixed_curve, request.initial_capital),
            "strategy_equity_curve": strategy_curve, "benchmark_equity_curve": benchmark_curve,
            "combined_equity_curve": mixed_curve, "rebalance_log": rebalance_log,
            "trade_log": trade_log,
            "ending_strategy_holdings": [{"symbol": s, "shares": round(q, 6),
                                           "market_value": round(q * prices[s][dates[-1]], 2)}
                                          for s, q in holdings.items()],
            "disclaimer": "Historical EOD research only, not live portfolio management or investment advice. The strategy sleeve uses prior completed daily signals and assumed current-close execution; risk weights use trailing realized volatility, not forward data. The passive sleeve is a buy-and-hold comparator. Excludes taxes, slippage, market impact, liquidity and fill/gap effects; fractional shares assumed. Results can overfit and are not forecasts.",
    }
