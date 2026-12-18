"""Chronological train/test SMA walk-forward research endpoint."""
from __future__ import annotations
from datetime import date
from typing import Literal
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from titan_x.services.tejhq_market_data import TejHQError, get_ohlcv
router = APIRouter(prefix="/market-history", tags=["TejHQ Walk Forward"])
class WalkForwardRequest(BaseModel):
    exchange: Literal["nse", "bse"] = "nse"
    symbol: str = Field(min_length=1, max_length=30)
    start: date
    end: date
    initial_capital: float = Field(default=100000, gt=0, le=1000000000)
    fee_bps: float = Field(default=10, ge=0, le=500)
    fast_periods: list[int] = Field(default=[5, 10, 15], min_length=1, max_length=5)
    slow_periods: list[int] = Field(default=[30, 40, 50], min_length=1, max_length=5)
    train_fraction: float = Field(default=0.7, gt=0.5, lt=0.9)
@router.post("/backtest/walk-forward-sma")
async def walk_forward_sma(request: WalkForwardRequest):
    """Choose SMA periods on earlier training history; evaluate only later test dates."""
    pairs = sorted({(f, s) for f in request.fast_periods for s in request.slow_periods if 2 <= f < s <= 300})
    if not pairs:
        raise HTTPException(status_code=422, detail="Provide valid SMA pairs with fast < slow")
    if len(pairs) > 20:
        raise HTTPException(status_code=422, detail="Maximum 20 parameter combinations")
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
            if close > 0: clean.append({"date": day, "close": close})
        except (KeyError, TypeError, ValueError): continue
    clean.sort(key=lambda x: x["date"])
    max_slow = max(s for _, s in pairs)
    if len(clean) < max_slow + 10:
        raise HTTPException(status_code=422, detail="Insufficient valid history for train/test split")
    split = max(int(len(clean) * request.train_fraction), max_slow + 2)
    if split >= len(clean) - 2:
        raise HTTPException(status_code=422, detail="Test window too short; reduce slow periods or train fraction")
    closes = [r["close"] for r in clean]
    def signal_at(index: int, fast: int, slow: int) -> bool:
        if index < slow - 1: return False
        return sum(closes[index-fast+1:index+1])/fast > sum(closes[index-slow+1:index+1])/slow
    def train_return(fast: int, slow: int) -> float:
        cash, shares, position, previous = request.initial_capital, 0.0, False, False
        fee = request.fee_bps / 10000
        for i in range(split):
            if i > 0 and previous and not position:
                shares = cash / (closes[i] * (1 + fee)); cash = 0; position = True
            elif i > 0 and not previous and position:
                cash = shares * closes[i] * (1 - fee); shares = 0; position = False
            previous = signal_at(i, fast, slow)
        return (cash + shares * closes[split-1]) / request.initial_capital * 100 - 100
    ranking = [{"fast_sma": f, "slow_sma": s, "train_return_pct": round(train_return(f, s), 3)} for f, s in pairs]
    ranking.sort(key=lambda r: r["train_return_pct"], reverse=True)
    chosen = ranking[0]; fast, slow = chosen["fast_sma"], chosen["slow_sma"]
    # Fresh test capital; training closes are used for indicator warm-up only.
    cash, shares, position, previous = request.initial_capital, 0.0, False, signal_at(split-1, fast, slow)
    fee = request.fee_bps / 10000; curve, trades = [], []
    for i in range(split, len(clean)):
        if previous and not position:
            shares = cash / (closes[i] * (1 + fee)); cost = shares * closes[i]; charge = cost * fee
            cash -= cost + charge; position = True
            trades.append({"date": clean[i]["date"], "side": "BUY", "close": closes[i], "fee": round(charge, 2)})
        elif not previous and position:
            proceeds = shares * closes[i]; charge = proceeds * fee
            cash += proceeds - charge; shares = 0; position = False
            trades.append({"date": clean[i]["date"], "side": "SELL", "close": closes[i], "fee": round(charge, 2)})
        curve.append({"date": clean[i]["date"], "equity": round(cash + shares * closes[i], 2)})
        previous = signal_at(i, fast, slow)
    final = cash + shares * closes[-1]; initial = request.initial_capital
    days = max((date.fromisoformat(clean[-1]["date"])-date.fromisoformat(clean[split]["date"])).days, 1)
    cagr = ((final/initial)**(365.25/days)-1)*100 if final > 0 else -100
    peak, drawdown = initial, 0.0
    for point in curve:
        peak = max(peak, point["equity"]); drawdown = max(drawdown, (peak-point["equity"])/peak if peak else 0)
    benchmark = initial * closes[-1] / closes[split]
    return {"provider": "TejHQ / Tej Bazaar", "strategy": "SMA walk-forward; train-only parameter selection",
        "symbol": request.symbol.upper(), "exchange": request.exchange.upper(),
        "split": {"train_from": clean[0]["date"], "train_to": clean[split-1]["date"], "test_from": clean[split]["date"],
                  "test_to": clean[-1]["date"], "train_rows": split, "test_rows": len(clean)-split},
        "selected_parameters": chosen, "training_ranking": ranking,
        "test_metrics": {"initial_capital": initial, "final_equity": round(final, 2), "return_pct": round((final/initial-1)*100, 2),
                         "cagr_pct": round(cagr, 2), "max_drawdown_pct": round(drawdown*100, 2),
                         "buy_hold_return_pct": round((benchmark/initial-1)*100, 2),
                         "strategy_vs_buy_hold_pct": round((final/initial-benchmark/initial)*100, 2),
                         "closed_trades": sum(t["side"] == "SELL" for t in trades), "open_position_at_end": position},
        "equity_curve": curve, "trades": trades,
        "disclaimer": "Parameters selected only on earlier training dates. Test starts flat with fresh capital and uses training history for SMA warm-up; it does not carry a training position into test. Simulation only; consider costs, survivorship and overfit. Not investment advice."}
