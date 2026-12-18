"""Historical portfolio drawdown stress scenarios and daily risk alert signals."""
from __future__ import annotations

from datetime import date
from math import isfinite
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from titan_x.services.tejhq_market_data import TejHQError, get_ohlcv

router = APIRouter(prefix="/market-history", tags=["TejHQ Portfolio Stress & Alerts"])


class StressRequest(BaseModel):
    exchange: Literal["nse", "bse"] = "nse"
    symbols: list[str] = Field(min_length=1, max_length=10)
    start: date
    end: date
    initial_capital: float = Field(default=100000, gt=0, le=1000000000)
    weights_pct: dict[str, float] | None = None
    stress_shocks_pct: list[float] = Field(default=[-5, -10, -15, -20, -30], min_length=1, max_length=12)
    alert_drawdown_pct: float = Field(default=10, gt=0, le=80)
    critical_drawdown_pct: float = Field(default=20, gt=0, le=90)
    daily_loss_alert_pct: float = Field(default=3, gt=0, le=50)


@router.post("/portfolio/stress-alerts")
async def portfolio_stress_alerts(request: StressRequest):
    if request.start > request.end:
        raise HTTPException(status_code=422, detail="start date must be on or before end date")
    if request.alert_drawdown_pct >= request.critical_drawdown_pct:
        raise HTTPException(status_code=422, detail="alert_drawdown_pct must be below critical_drawdown_pct")
    if any(not isfinite(shock) or shock >= 0 or shock <= -100 for shock in request.stress_shocks_pct):
        raise HTTPException(status_code=422, detail="Stress shocks must be finite negative percentages greater than -100")
    symbols = list(dict.fromkeys(s.strip().upper() for s in request.symbols if s.strip()))
    if not symbols:
        raise HTTPException(status_code=422, detail="Provide at least one symbol")
    prices = {}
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
                d, close = str(row["date"]), float(row["close"])
                if close > 0:
                    series[d] = close
            except (KeyError, TypeError, ValueError):
                continue
        if not series:
            raise HTTPException(status_code=422, detail=f"No valid closing prices for {symbol}")
        prices[symbol] = series
    dates = sorted(set.intersection(*(set(x) for x in prices.values())))
    if len(dates) < 2:
        raise HTTPException(status_code=422, detail="Need at least two common daily rows")
    if request.weights_pct:
        supplied = {key.strip().upper(): value for key, value in request.weights_pct.items()}
        unknown = sorted(set(supplied) - set(symbols))
        if unknown:
            raise HTTPException(status_code=422, detail=f"Weights supplied for symbols outside portfolio: {unknown}")
        normalized = {s: float(supplied.get(s, 0)) for s in symbols}
        if any(not isfinite(w) or w < 0 for w in normalized.values()) or sum(normalized.values()) <= 0:
            raise HTTPException(status_code=422, detail="Weights must be finite, non-negative and have a positive total")
        total = sum(normalized.values())
        weights = {s: normalized[s] / total for s in symbols}
    else:
        weights = {s: 1 / len(symbols) for s in symbols}

    units = {s: request.initial_capital * weights[s] / prices[s][dates[0]] for s in symbols}
    curve, alerts = [], []
    peak, previous = request.initial_capital, request.initial_capital
    for day in dates:
        equity = sum(units[s] * prices[s][day] for s in symbols)
        if not isfinite(equity) or equity <= 0:
            raise HTTPException(status_code=422, detail="Portfolio equity became invalid or non-positive")
        daily_return = equity / previous - 1 if previous else 0
        peak = max(peak, equity)
        dd = (peak - equity) / peak if peak else 0
        level = "NORMAL"
        if dd * 100 >= request.critical_drawdown_pct:
            level = "CRITICAL_DRAWDOWN"
        elif dd * 100 >= request.alert_drawdown_pct:
            level = "DRAWDOWN_WARNING"
        if daily_return * 100 <= -request.daily_loss_alert_pct:
            alerts.append({"date": day, "level": "DAILY_LOSS", "daily_loss_pct": round(-daily_return * 100, 2),
                           "equity": round(equity, 2), "message": "Daily portfolio close-to-close loss exceeded configured threshold"})
        if level != "NORMAL":
            alerts.append({"date": day, "level": level, "drawdown_pct": round(dd * 100, 2),
                           "equity": round(equity, 2), "message": "Portfolio drawdown threshold crossed"})
        curve.append({"date": day, "equity": round(equity, 2), "daily_return_pct": round(daily_return * 100, 3),
                      "drawdown_pct": round(dd * 100, 3), "risk_level": level})
        previous = equity
    final = float(curve[-1]["equity"])
    historical_max_dd = max(float(p["drawdown_pct"]) for p in curve)
    historical_min_day = min(curve, key=lambda p: float(p["daily_return_pct"]))
    stress = []
    for shock in request.stress_shocks_pct:
        if shock >= 0:
            raise HTTPException(status_code=422, detail="Stress shock values must be negative percentages")
        shock_equity = final * (1 + shock / 100)
        stress.append({"shock_pct": shock, "estimated_equity": round(shock_equity, 2),
                      "loss_amount": round(final - shock_equity, 2),
                      "loss_pct_of_current_equity": round(-shock, 2)})
    return {"provider": "TejHQ / Tej Bazaar", "exchange": request.exchange.upper(), "symbols": symbols,
            "period": {"from": dates[0], "to": dates[-1]}, "weights_pct": {s: round(weights[s] * 100, 3) for s in symbols},
            "metrics": {"initial_capital": request.initial_capital, "final_equity": round(final, 2),
                        "net_return_pct": round((final / request.initial_capital - 1) * 100, 2),
                        "historical_max_drawdown_pct": round(historical_max_dd, 2),
                        "worst_daily_return_pct": round(float(historical_min_day["daily_return_pct"]), 2),
                        "alert_count": len(alerts)},
            "thresholds": {"drawdown_warning_pct": request.alert_drawdown_pct,
                           "critical_drawdown_pct": request.critical_drawdown_pct,
                           "daily_loss_alert_pct": request.daily_loss_alert_pct},
            "historical_equity_curve": curve, "alerts": alerts, "stress_scenarios": stress,
            "disclaimer": "Close-based historical risk monitoring and static shock scenarios only. Stress shocks are instantaneous percentage drops applied to current marked equity and are not forecasts. Daily close data misses intraday/gap risk; portfolio weights assume buy-and-hold from period start. No automatic liquidation, live alerts, orders, taxes, slippage or investment advice."}
