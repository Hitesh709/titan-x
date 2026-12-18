"""Risk controls and position sizing for daily historical SMA research backtests."""
from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from titan_x.services.tejhq_market_data import TejHQError, get_ohlcv

router = APIRouter(prefix="/market-history", tags=["TejHQ Risk Controls"])


class RiskBacktestRequest(BaseModel):
    exchange: Literal["nse", "bse"] = "nse"
    symbol: str = Field(min_length=1, max_length=30)
    start: date
    end: date
    fast_sma: int = Field(default=20, ge=2, le=200)
    slow_sma: int = Field(default=50, ge=3, le=300)
    initial_capital: float = Field(default=100000, gt=0, le=1000000000)
    fee_bps: float = Field(default=10, ge=0, le=500)
    risk_per_trade_pct: float = Field(default=1.0, gt=0, le=5)
    max_position_pct: float = Field(default=95.0, gt=0, le=100)
    stop_loss_pct: float = Field(default=8.0, gt=0, le=50)
    take_profit_pct: float = Field(default=20.0, gt=0, le=100)
    max_drawdown_pct: float = Field(default=20.0, gt=0, le=80)
    cooldown_days: int = Field(default=3, ge=0, le=60)


@router.post("/backtest/risk-managed-sma")
async def risk_managed_sma_backtest(request: RiskBacktestRequest):
    """SMA signal with fixed fractional risk sizing, protective exits and drawdown circuit breaker."""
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
            close, day = float(row["close"]), str(row["date"])
            if close > 0:
                clean.append({"date": day, "close": close})
        except (KeyError, TypeError, ValueError):
            continue
    clean.sort(key=lambda x: x["date"])
    if len(clean) < request.slow_sma + 2:
        raise HTTPException(status_code=422, detail=f"Need at least {request.slow_sma + 2} valid daily rows")
    closes = [r["close"] for r in clean]
    cash, shares, entry, position = request.initial_capital, 0.0, 0.0, False
    high_water = request.initial_capital
    halted = False
    cooldown_until = -1
    fee = request.fee_bps / 10000
    curve, trades = [], []
    realized_equity = request.initial_capital
    prev_signal = False
    for i, row in enumerate(clean):
        signal = False
        if i >= request.slow_sma - 1:
            signal = sum(closes[i-request.fast_sma+1:i+1])/request.fast_sma > sum(closes[i-request.slow_sma+1:i+1])/request.slow_sma
        price = row["close"]
        equity = cash + shares * price
        high_water = max(high_water, equity)
        drawdown = (high_water-equity)/high_water if high_water else 0
        exit_reason = None
        if position:
            if price <= entry * (1-request.stop_loss_pct/100):
                exit_reason = "STOP_LOSS"
            elif price >= entry * (1+request.take_profit_pct/100):
                exit_reason = "TAKE_PROFIT"
            elif not prev_signal:
                exit_reason = "SMA_EXIT"
            elif drawdown*100 >= request.max_drawdown_pct:
                exit_reason = "DRAWDOWN_LIMIT"
        if position and exit_reason:
            proceeds=shares*price
            charge=proceeds*fee
            cash += proceeds-charge
            trades.append({"date":row["date"],"side":"SELL","price":price,"shares":round(shares,6),
                           "fee":round(charge,2),"reason":exit_reason})
            shares,position=0.0,False
            realized_equity=cash
            cooldown_until=i+request.cooldown_days
            if exit_reason=="DRAWDOWN_LIMIT":
                halted=True
        equity=cash+shares*price
        high_water=max(high_water,equity)
        drawdown=(high_water-equity)/high_water if high_water else 0
        if not position and not halted and signal and i>0 and i>cooldown_until and prev_signal:
            risk_budget=max(equity*request.risk_per_trade_pct/100,0)
            stop_distance=price*request.stop_loss_pct/100
            risk_shares=risk_budget/stop_distance if stop_distance else 0
            max_shares=(cash/(price*(1+fee)))*(request.max_position_pct/100)
            shares=max(0,min(risk_shares,max_shares))
            if shares>0:
                cost=shares*price
                charge=cost*fee
                cash-=cost+charge
                entry=price
                position=True
                trades.append({"date":row["date"],"side":"BUY","price":price,"shares":round(shares,6),
                               "fee":round(charge,2),"risk_budget":round(risk_budget,2)})
        equity=cash+shares*price
        curve.append({"date":row["date"],"equity":round(equity,2),"drawdown_pct":round(drawdown*100,3),
                      "in_market":position,"trading_halted":halted})
        prev_signal=signal
    final=cash+shares*closes[-1]
    peak=request.initial_capital
    max_dd=0.0
    for point in curve:
        peak=max(peak,point["equity"])
        max_dd=max(max_dd,(peak-point["equity"])/peak if peak else 0)
    returns=[curve[i]["equity"]/curve[i-1]["equity"]-1 for i in range(1,len(curve)) if curve[i-1]["equity"]>0]
    mean=sum(returns)/len(returns) if returns else 0
    variance=sum((x-mean)**2 for x in returns)/(len(returns)-1) if len(returns)>1 else 0
    vol=variance**0.5
    elapsed=max((date.fromisoformat(clean[-1]["date"])-date.fromisoformat(clean[0]["date"])).days,1)
    years=elapsed/365.25
    cagr=((final/request.initial_capital)**(1/years)-1)*100 if final>0 else -100
    benchmark=request.initial_capital*closes[-1]/closes[0]
    return {"provider":"TejHQ / Tej Bazaar","strategy":"Risk-managed long-only SMA",
            "symbol":request.symbol.upper(),"exchange":request.exchange.upper(),
            "period":{"from":clean[0]["date"],"to":clean[-1]["date"]},
            "risk_settings":{"risk_per_trade_pct":request.risk_per_trade_pct,"max_position_pct":request.max_position_pct,
                "stop_loss_pct":request.stop_loss_pct,"take_profit_pct":request.take_profit_pct,
                "max_drawdown_pct":request.max_drawdown_pct,"cooldown_days":request.cooldown_days,
                "fast_sma":request.fast_sma,"slow_sma":request.slow_sma,"fee_bps_one_way":request.fee_bps},
            "metrics":{"initial_capital":request.initial_capital,"final_equity":round(final,2),
                "net_return_pct":round((final/request.initial_capital-1)*100,2),"cagr_pct":round(cagr,2),
                "max_drawdown_pct":round(max_dd*100,2),"annualized_volatility_pct":round(vol*(252**0.5)*100,2),
                "annualized_sharpe_ratio":round(mean/vol*(252**0.5),3) if vol else 0,
                "closed_trades":sum(t["side"]=="SELL" for t in trades),"trading_halted_by_drawdown":halted,
                "buy_hold_return_pct":round((benchmark/request.initial_capital-1)*100,2),
                "strategy_vs_buy_hold_pct":round((final/request.initial_capital-1)*100-(benchmark/request.initial_capital-1)*100,2)},
            "equity_curve":curve,"trades":trades,
            "disclaimer":"Daily EOD close-only research simulation. Stop-loss/take-profit execute only when a daily close crosses the threshold; gaps and intraday movement are not modeled. Risk budget is an approximation, not guaranteed maximum loss. No live orders, taxes, slippage or investment advice."}
