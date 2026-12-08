from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Query
from titan_x.api.dependencies import get_current_active_user
from titan_x.models.user import User
from titan_x.services.crypto_market_data import candles, derivatives_overview, market_overview, ticker, universe

router=APIRouter(prefix="/crypto-market",tags=["crypto-market"])

@router.get("/universe")
async def get_universe(current_user:Annotated[User,Depends(get_current_active_user)],q:str="",limit:int=Query(250,ge=1,le=1000)):
    try:return await universe(q,limit)
    except Exception as exc:raise HTTPException(502,f"Crypto universe unavailable: {exc}") from exc

@router.get("/overview")
async def get_overview(current_user:Annotated[User,Depends(get_current_active_user)]):
    try:return await market_overview()
    except Exception as exc:raise HTTPException(502,f"Crypto market unavailable: {exc}") from exc

@router.get("/ticker")
async def get_ticker(current_user:Annotated[User,Depends(get_current_active_user)],symbol:str=Query(...,min_length=5,max_length=30)):
    try:return (lambda x: {"provider":x[1],"ticker":x[0]})(await ticker(symbol))
    except Exception as exc:raise HTTPException(502,f"Crypto ticker unavailable: {exc}") from exc

@router.get("/candles")
async def get_candles(current_user:Annotated[User,Depends(get_current_active_user)],symbol:str=Query(...),interval:str=Query("15m"),limit:int=Query(220,ge=50,le=1000)):
    if interval not in {"1m","3m","5m","15m","30m","1h","2h","4h","6h","12h","1d","1w","1M"}:
        raise HTTPException(400,"Unsupported crypto timeframe")
    try:
        rows,provider=await candles(symbol,interval,limit)
        return {"symbol":symbol.upper(),"interval":interval,"provider":provider,"candles":rows}
    except Exception as exc:raise HTTPException(502,f"Crypto candles unavailable: {exc}") from exc


@router.get("/derivatives")
async def get_derivatives(current_user:Annotated[User,Depends(get_current_active_user)],limit:int=Query(100,ge=1,le=500)):
    try:return await derivatives_overview(limit)
    except Exception as exc:raise HTTPException(502,f"Crypto derivatives unavailable: {exc}") from exc

@router.get("/backtest")
async def crypto_backtest(
    current_user: Annotated[User, Depends(get_current_active_user)],
    symbol: str = Query("BTCUSDT", min_length=5, max_length=20),
    interval: str = Query("1h"),
    fast: int = Query(20, ge=2, le=100),
    slow: int = Query(50, ge=3, le=200),
    capital: float = Query(10000, gt=0, le=100000000),
    fee_bps: float = Query(10, ge=0, le=100),
):
    symbol = symbol.strip().upper()
    if not symbol.endswith("USDT"):
        raise HTTPException(400, "Crypto symbols must use a USDT pair")
    if fast >= slow:
        raise HTTPException(400, "Fast moving average must be lower than slow moving average")
    if interval not in {"5m", "15m", "30m", "1h", "4h", "1d"}:
        raise HTTPException(400, "Unsupported backtest timeframe")
    try:
        rows, provider = await candles(symbol, interval, 1000)
        closes = [float(row["close"]) for row in rows]
        if len(closes) < slow + 3:
            raise HTTPException(422, "Not enough candles for the selected slow moving average")
        def average(values, end, period):
            return sum(values[end - period + 1:end + 1]) / period
        cash = float(capital)
        quantity = 0.0
        entry_value = 0.0
        fee = float(fee_bps) / 10000.0
        closed = []
        curve = []
        peak = float(capital)
        max_drawdown = 0.0
        for index in range(slow + 1, len(rows)):
            fast_prev = average(closes, index - 2, fast)
            slow_prev = average(closes, index - 2, slow)
            fast_now = average(closes, index - 1, fast)
            slow_now = average(closes, index - 1, slow)
            open_price = float(rows[index]["open"])
            cross_up = fast_prev <= slow_prev and fast_now > slow_now
            cross_down = fast_prev >= slow_prev and fast_now < slow_now
            if cross_up and quantity == 0 and cash > 0:
                quantity = (cash * (1 - fee)) / open_price
                entry_value = cash
                cash = 0.0
            elif cross_down and quantity > 0:
                proceeds = quantity * open_price * (1 - fee)
                closed.append(proceeds - entry_value)
                cash = proceeds
                quantity = 0.0
                entry_value = 0.0
            equity = cash + quantity * float(rows[index]["close"])
            peak = max(peak, equity)
            if peak > 0:
                max_drawdown = max(max_drawdown, (peak - equity) / peak * 100)
            curve.append(equity)
        final_price = closes[-1]
        equity = cash + quantity * final_price
        if quantity > 0:
            closed.append(quantity * final_price * (1 - fee) - entry_value)
        wins = sum(1 for pnl in closed if pnl > 0)
        return {
            "symbol": symbol, "interval": interval, "provider": provider,
            "fast_period": fast, "slow_period": slow, "candles": len(rows),
            "initial_capital": round(float(capital), 2), "final_equity": round(equity, 2),
            "total_return_pct": round((equity / float(capital) - 1) * 100, 3),
            "buy_hold_return_pct": round((final_price / closes[slow] - 1) * 100, 3),
            "closed_trades": len(closed), "winning_trades": wins,
            "win_rate_pct": round(wins / len(closed) * 100, 2) if closed else 0,
            "max_drawdown_pct": round(max_drawdown, 3),
            "open_position": quantity > 0,
            "equity_curve": [round(value, 2) for value in curve[-200:]],
            "note": "Illustrative long-only SMA crossover simulation; fees included, slippage and taxes excluded."
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, f"Crypto backtest unavailable: {exc}") from exc
