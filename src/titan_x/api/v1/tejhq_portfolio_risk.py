"""Historical portfolio risk metrics and inverse-volatility allocation research API."""
from __future__ import annotations

from datetime import date
from math import sqrt
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from titan_x.services.tejhq_market_data import TejHQError, get_ohlcv

router = APIRouter(prefix="/market-history", tags=["TejHQ Portfolio Risk"])


class PortfolioRiskRequest(BaseModel):
    exchange: Literal["nse", "bse"] = "nse"
    symbols: list[str] = Field(min_length=2, max_length=10)
    start: date
    end: date
    initial_capital: float = Field(default=100000, gt=0, le=1000000000)
    fee_bps: float = Field(default=10, ge=0, le=500)
    allocation: Literal["equal_weight", "inverse_volatility"] = "inverse_volatility"


@router.post("/portfolio/risk-allocation")
async def portfolio_risk_allocation(request: PortfolioRiskRequest):
    """Calculate historical risk metrics and equal/inverse-volatility weights."""
    symbols = list(dict.fromkeys(s.strip().upper() for s in request.symbols if s.strip()))
    if len(symbols) < 2:
        raise HTTPException(status_code=422, detail="Provide at least two distinct symbols")
    prices_by_symbol = {}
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
        if len(prices) < 3:
            raise HTTPException(status_code=422, detail=f"{symbol}: insufficient valid history")
        prices_by_symbol[symbol] = prices
    dates = sorted(set.intersection(*(set(p) for p in prices_by_symbol.values())))
    if len(dates) < 3:
        raise HTTPException(status_code=422, detail="Need at least three common daily dates")
    returns = {s: [prices_by_symbol[s][dates[i]] / prices_by_symbol[s][dates[i-1]] - 1
                   for i in range(1, len(dates))] for s in symbols}
    annual_vol = {}
    for symbol, values in returns.items():
        avg = sum(values) / len(values)
        variance = sum((v-avg)**2 for v in values) / max(len(values)-1, 1)
        annual_vol[symbol] = sqrt(variance * 252)
    inverse = {s: 1 / annual_vol[s] if annual_vol[s] else 0 for s in symbols}
    total = sum(inverse.values())
    iv_weights = {s: inverse[s] / total if total else 1 / len(symbols) for s in symbols}
    equal = {s: 1 / len(symbols) for s in symbols}
    weights = iv_weights if request.allocation == "inverse_volatility" else equal
    investable = request.initial_capital * (1 - request.fee_bps / 10000)
    shares = {s: investable * weights[s] / prices_by_symbol[s][dates[0]] for s in symbols}
    curve = [{"date": d, "equity": round(sum(shares[s] * prices_by_symbol[s][d] for s in symbols), 2)} for d in dates]
    equity = [p["equity"] for p in curve]
    daily = [equity[i] / equity[i-1] - 1 for i in range(1, len(equity)) if equity[i-1] > 0]
    mean = sum(daily) / len(daily) if daily else 0
    variance = sum((x-mean)**2 for x in daily) / max(len(daily)-1, 1) if daily else 0
    volatility = sqrt(variance)
    peak, drawdown = request.initial_capital, 0.0
    for value in equity:
        peak = max(peak, value)
        drawdown = max(drawdown, (peak-value)/peak if peak else 0)
    final = equity[-1]
    days = max((date.fromisoformat(dates[-1])-date.fromisoformat(dates[0])).days, 1)
    years = days / 365.25
    cagr = ((final/request.initial_capital)**(1/years)-1)*100 if final > 0 else -100
    allocations = [{"symbol": s, "weight_pct": round(weights[s]*100, 3),
                    "equal_weight_pct": round(equal[s]*100, 3),
                    "inverse_volatility_pct": round(iv_weights[s]*100, 3),
                    "annualized_volatility_pct": round(annual_vol[s]*100, 3),
                    "shares": round(shares[s], 6)} for s in symbols]
    return {"provider": "TejHQ / Tej Bazaar", "strategy": request.allocation,
            "symbols": symbols, "period": {"from": dates[0], "to": dates[-1]},
            "metrics": {"initial_capital": request.initial_capital, "final_equity": round(final, 2),
                        "net_return_pct": round((final/request.initial_capital-1)*100, 2),
                        "cagr_pct": round(cagr, 2), "max_drawdown_pct": round(drawdown*100, 2),
                        "annualized_volatility_pct": round(volatility*sqrt(252)*100, 2),
                        "annualized_sharpe_ratio": round(mean/volatility*sqrt(252), 3) if volatility else 0,
                        "initial_entry_fee_bps": request.fee_bps},
            "allocations": allocations, "equity_curve": curve,
            "disclaimer": "Inverse-volatility is a historical risk heuristic, not mean-variance optimization or a return forecast. Buy-and-hold, fractional shares, one entry fee; excludes taxes, slippage, ongoing rebalance and dividends unless reflected in adjusted prices. Research only; not investment advice."}
