"""Historical market-data and deterministic SMA backtest API."""
from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from titan_x.services.tejhq_market_data import TejHQError, get_ohlcv

router = APIRouter(prefix="/market-history", tags=["TejHQ Historical Data"])


@router.get("/ohlcv/{exchange}/{symbol}")
async def historical_ohlcv(
    exchange: Literal["nse", "bse"],
    symbol: str,
    start: date = Query(alias="from"),
    end: date = Query(alias="to"),
):
    """Fetch daily TejHQ historical OHLCV for charting and research."""
    try:
        rows = await get_ohlcv(exchange, symbol, start, end)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except TejHQError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"provider": "TejHQ / Tej Bazaar", "exchange": exchange.upper(),
            "symbol": symbol.upper(), "data": rows, "count": len(rows)}


class BacktestRequest(BaseModel):
    exchange: Literal["nse", "bse"] = "nse"
    symbol: str = Field(min_length=1, max_length=30)
    start: date
    end: date
    fast_sma: int = Field(default=20, ge=2, le=200)
    slow_sma: int = Field(default=50, ge=3, le=300)
    initial_capital: float = Field(default=100000, gt=0, le=1000000000)
    fee_bps: float = Field(default=10, ge=0, le=500, description="One-way all-in fee in basis points")


@router.post("/backtest/sma-crossover")
async def sma_crossover_backtest(request: BacktestRequest):
    """Long-only daily close SMA crossover; signal applies next close to avoid look-ahead."""
    if request.fast_sma >= request.slow_sma:
        raise HTTPException(status_code=422, detail="fast_sma must be lower than slow_sma")
    try:
        rows = await get_ohlcv(request.exchange, request.symbol, request.start, request.end)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except TejHQError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    clean = []
    for row in rows:
        try:
            close = float(row["close"])
            day = str(row["date"])
            if close > 0:
                clean.append({"date": day, "close": close})
        except (KeyError, TypeError, ValueError):
            continue
    clean.sort(key=lambda item: item["date"])
    if len(clean) < request.slow_sma + 2:
        raise HTTPException(status_code=422, detail=f"Need at least {request.slow_sma + 2} valid daily rows")

    closes = [row["close"] for row in clean]
    cash = request.initial_capital
    shares = 0.0
    position = False
    equity_curve = []
    trades = []
    fee_rate = request.fee_bps / 10000.0
    prev_signal = False

    for i, row in enumerate(clean):
        if i >= request.slow_sma - 1:
            fast = sum(closes[i-request.fast_sma+1:i+1]) / request.fast_sma
            slow = sum(closes[i-request.slow_sma+1:i+1]) / request.slow_sma
            signal = fast > slow
        else:
            signal = False

        # Use yesterday's completed signal at today's close to avoid look-ahead.
        if i > 0 and prev_signal and not position:
            price = row["close"]
            shares = cash / (price * (1 + fee_rate))
            cost = shares * price
            fee = cost * fee_rate
            cash -= cost + fee
            position = True
            trades.append({"date": row["date"], "side": "BUY", "price": price, "shares": shares, "fee": fee})
        elif i > 0 and not prev_signal and position:
            price = row["close"]
            proceeds = shares * price
            fee = proceeds * fee_rate
            cash += proceeds - fee
            trades.append({"date": row["date"], "side": "SELL", "price": price, "shares": shares, "fee": fee})
            shares = 0.0
            position = False

        equity_curve.append({"date": row["date"], "equity": round(cash + shares * row["close"], 2)})
        prev_signal = signal

    last = clean[-1]
    final_equity = cash + shares * last["close"]
    if position:
        trades.append({"date": last["date"], "side": "OPEN_POSITION_MARKED_TO_MARKET",
                       "price": last["close"], "shares": shares, "fee": 0.0})
    peak = request.initial_capital
    max_drawdown = 0.0
    for point in equity_curve:
        peak = max(peak, point["equity"])
        if peak:
            max_drawdown = max(max_drawdown, (peak - point["equity"]) / peak)

    # Calculate risk/performance statistics from the daily marked-to-market curve.
    curve_values = [float(point["equity"]) for point in equity_curve]
    daily_returns = [
        (curve_values[index] / curve_values[index - 1]) - 1
        for index in range(1, len(curve_values))
        if curve_values[index - 1] > 0
    ]
    mean_daily = sum(daily_returns) / len(daily_returns) if daily_returns else 0.0
    variance = (
        sum((value - mean_daily) ** 2 for value in daily_returns) / (len(daily_returns) - 1)
        if len(daily_returns) > 1 else 0.0
    )
    daily_volatility = variance ** 0.5
    sharpe_ratio = (mean_daily / daily_volatility * (252 ** 0.5)) if daily_volatility else 0.0

    elapsed_days = max(
        (date.fromisoformat(clean[-1]["date"]) - date.fromisoformat(clean[0]["date"])).days,
        1,
    )
    years = elapsed_days / 365.25
    cagr_pct = ((final_equity / request.initial_capital) ** (1 / years) - 1) * 100 if final_equity > 0 else -100.0

    # Buy-and-hold benchmark: invest initial capital at the first close and mark at last close.
    benchmark_equity = request.initial_capital * (last["close"] / clean[0]["close"])
    benchmark_return_pct = (benchmark_equity / request.initial_capital - 1) * 100

    realized_trade_returns = []
    buy_cost = None
    for trade in trades:
        if trade["side"] == "BUY":
            buy_cost = trade["price"] * trade["shares"] + trade["fee"]
        elif trade["side"] == "SELL" and buy_cost is not None:
            sell_value = trade["price"] * trade["shares"] - trade["fee"]
            realized_trade_returns.append((sell_value / buy_cost) - 1 if buy_cost else 0.0)
            buy_cost = None
    winners = [value for value in realized_trade_returns if value > 0]
    losers = [value for value in realized_trade_returns if value < 0]
    gross_profit = sum(winners)
    gross_loss = abs(sum(losers))
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else (None if gross_profit == 0 else "infinity")

    return {
        "provider": "TejHQ / Tej Bazaar", "strategy": "Long-only SMA crossover",
        "exchange": request.exchange.upper(), "symbol": request.symbol.upper(),
        "period": {"from": clean[0]["date"], "to": clean[-1]["date"]},
        "parameters": {"fast_sma": request.fast_sma, "slow_sma": request.slow_sma,
                      "initial_capital": request.initial_capital, "fee_bps_one_way": request.fee_bps},
        "metrics": {"initial_capital": round(request.initial_capital, 2),
                    "final_equity": round(final_equity, 2),
                    "net_return_pct": round((final_equity / request.initial_capital - 1) * 100, 2),
                    "max_drawdown_pct": round(max_drawdown * 100, 2),
                    "closed_trades": sum(1 for t in trades if t["side"] == "SELL"),
                    "open_position": position,
                    "cagr_pct": round(cagr_pct, 2),
                    "annualized_sharpe_ratio": round(sharpe_ratio, 3),
                    "daily_volatility_pct": round(daily_volatility * (252 ** 0.5) * 100, 2),
                    "win_rate_pct": round((len(winners) / len(realized_trade_returns) * 100), 2) if realized_trade_returns else 0.0,
                    "profit_factor": round(profit_factor, 3) if isinstance(profit_factor, float) else profit_factor,
                    "benchmark_buy_hold_final_equity": round(benchmark_equity, 2),
                    "benchmark_buy_hold_return_pct": round(benchmark_return_pct, 2),
                    "strategy_vs_benchmark_pct": round((final_equity / request.initial_capital - 1) * 100 - benchmark_return_pct, 2),
                    "completed_round_trips": len(realized_trade_returns)},
        "equity_curve": equity_curve, "trades": trades,
        "disclaimer": "Research simulation only; daily close signals, next-close execution, fees modeled as one-way bps. No live orders or investment advice.",
    }


class StrategyCompareRequest(BaseModel):
    """Bounded SMA parameter comparison; limits provider calls and runtime."""
    exchange: Literal["nse", "bse"] = "nse"
    symbol: str = Field(min_length=1, max_length=30)
    start: date
    end: date
    initial_capital: float = Field(default=100000, gt=0, le=1000000000)
    fee_bps: float = Field(default=10, ge=0, le=500)
    fast_periods: list[int] = Field(default=[10, 20], min_length=1, max_length=4)
    slow_periods: list[int] = Field(default=[30, 50], min_length=1, max_length=4)


@router.post("/backtest/compare-sma")
async def compare_sma_strategies(request: StrategyCompareRequest):
    """Compare a bounded grid of SMA pairs on the same requested ticker and period."""
    pairs = sorted({
        (fast, slow)
        for fast in request.fast_periods
        for slow in request.slow_periods
        if 2 <= fast < slow <= 300
    })
    if not pairs:
        raise HTTPException(status_code=422, detail="Provide valid SMA pairs where 2 <= fast < slow <= 300")
    if len(pairs) > 12:
        raise HTTPException(status_code=422, detail="Maximum 12 SMA combinations per comparison")

    results = []
    for fast, slow in pairs:
        bt_request = BacktestRequest(
            exchange=request.exchange, symbol=request.symbol,
            start=request.start, end=request.end,
            fast_sma=fast, slow_sma=slow,
            initial_capital=request.initial_capital, fee_bps=request.fee_bps,
        )
        result = await sma_crossover_backtest(bt_request)
        results.append({
            "fast_sma": fast, "slow_sma": slow,
            **result["metrics"],
        })
    results.sort(key=lambda row: row["net_return_pct"], reverse=True)
    return {
        "provider": "TejHQ / Tej Bazaar",
        "exchange": request.exchange.upper(),
        "symbol": request.symbol.upper(),
        "period": {"from": request.start.isoformat(), "to": request.end.isoformat()},
        "combinations_tested": len(results),
        "ranking": results,
        "best_by_net_return": results[0],
        "disclaimer": "Parameter search is exploratory, not a forecast. Repeatedly optimizing on the same historical period can overfit. Validate selected parameters on a separate out-of-sample period. Each combination currently requests provider history independently.",
    }


class PortfolioBacktestRequest(BaseModel):
    exchange: Literal["nse", "bse"] = "nse"
    symbols: list[str] = Field(min_length=2, max_length=10)
    start: date
    end: date
    fast_sma: int = Field(default=20, ge=2, le=200)
    slow_sma: int = Field(default=50, ge=3, le=300)
    initial_capital: float = Field(default=100000, gt=0, le=1000000000)
    fee_bps: float = Field(default=10, ge=0, le=500)


@router.post("/backtest/portfolio")
async def portfolio_backtest(request: PortfolioBacktestRequest):
    """Equal-weight buy-and-hold portfolio using aligned daily closes."""
    if request.fast_sma >= request.slow_sma:
        raise HTTPException(status_code=422, detail="fast_sma must be lower than slow_sma")
    symbols = list(dict.fromkeys(s.strip().upper() for s in request.symbols if s.strip()))
    if len(symbols) < 2:
        raise HTTPException(status_code=422, detail="Provide at least two distinct non-empty symbols")
    price_map = {}
    for symbol in symbols:
        try:
            rows = await get_ohlcv(request.exchange, symbol, request.start, request.end)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=f"{symbol}: {exc}") from exc
        except TejHQError as exc:
            raise HTTPException(status_code=502, detail=f"{symbol}: {exc}") from exc
        prices = {}
        for row in rows:
            try:
                day, close = str(row["date"]), float(row["close"])
                if close > 0:
                    prices[day] = close
            except (KeyError, TypeError, ValueError):
                continue
        if not prices:
            raise HTTPException(status_code=422, detail=f"No valid history for {symbol}")
        price_map[symbol] = prices
    dates = sorted(set.intersection(*(set(v) for v in price_map.values())))
    if len(dates) < request.slow_sma + 2:
        raise HTTPException(status_code=422, detail=f"Need at least {request.slow_sma + 2} common daily rows")
    weight = 1 / len(symbols)
    fee_rate = request.fee_bps / 10000
    initial_net = request.initial_capital * (1 - fee_rate)
    shares = {s: initial_net * weight / price_map[s][dates[0]] for s in symbols}
    curve = [{"date": day, "equity": round(sum(shares[s]*price_map[s][day] for s in symbols), 2)} for day in dates]
    vals = [p["equity"] for p in curve]
    returns = [vals[i]/vals[i-1]-1 for i in range(1,len(vals)) if vals[i-1]>0]
    mean = sum(returns)/len(returns) if returns else 0.0
    variance = sum((x-mean)**2 for x in returns)/(len(returns)-1) if len(returns)>1 else 0.0
    vol = variance**0.5
    peak, dd = request.initial_capital, 0.0
    for value in vals:
        peak=max(peak,value)
        if peak: dd=max(dd,(peak-value)/peak)
    final=vals[-1]
    elapsed=max((date.fromisoformat(dates[-1])-date.fromisoformat(dates[0])).days,1)
    years=elapsed/365.25
    cagr=((final/request.initial_capital)**(1/years)-1)*100 if final>0 else -100.0
    return {"provider":"TejHQ / Tej Bazaar","strategy":"Equal-weight buy-and-hold",
        "exchange":request.exchange.upper(),"symbols":symbols,
        "period":{"from":dates[0],"to":dates[-1]},
        "metrics":{"initial_capital":round(request.initial_capital,2),"final_equity":round(final,2),
            "net_return_pct":round((final/request.initial_capital-1)*100,2),"cagr_pct":round(cagr,2),
            "max_drawdown_pct":round(dd*100,2),
            "annualized_sharpe_ratio":round(mean/vol*(252**0.5),3) if vol else 0.0,
            "annualized_volatility_pct":round(vol*(252**0.5)*100,2),"equal_weight_pct":round(weight*100,2),
            "initial_entry_fee_bps":request.fee_bps},
        "allocations":[{"symbol":s,"weight_pct":round(weight*100,2),"shares":round(shares[s],6),
            "start_close":price_map[s][dates[0]],"end_close":price_map[s][dates[-1]]} for s in symbols],
        "equity_curve":curve,
        "disclaimer":"Equal-weight buy-and-hold simulation, not live portfolio management. Uses only common dates, fractional shares and one initial entry fee; excludes taxes, slippage, dividends unless reflected in provider adjusted prices, and ongoing rebalancing. Not investment advice."}
