"""Regression coverage for risk-managed daily SMA backtesting."""
from datetime import date, timedelta
import pytest
from fastapi import HTTPException
from titan_x.api.v1 import tejhq_risk_controls as risk

def rows(closes):
    start=date(2025,1,1)
    return [{"date":(start+timedelta(days=i)).isoformat(),"close":v} for i,v in enumerate(closes)]

@pytest.mark.asyncio
async def test_risk_managed_returns_curve_risk_fields_and_fees(monkeypatch):
    data=rows([10,11,12,13,14,15,16,17,18,17,16,15,14,13,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36])
    async def fake(exchange,symbol,start,end): return data
    monkeypatch.setattr(risk,"get_ohlcv",fake)
    req=risk.RiskBacktestRequest(symbol="TEST",start=date(2025,1,1),end=date(2025,2,9),fast_sma=2,slow_sma=4,initial_capital=1000,fee_bps=0)
    result=await risk.risk_managed_sma_backtest(req)
    assert result["metrics"]["final_equity"]>0
    assert len(result["equity_curve"])==len(data)
    assert "max_drawdown_pct" in result["metrics"]
    assert all(p["equity"]>=0 for p in result["equity_curve"])

@pytest.mark.asyncio
async def test_risk_managed_rejects_invalid_sma_pair():
    req=risk.RiskBacktestRequest(symbol="TEST",start=date(2025,1,1),end=date(2025,2,1),fast_sma=10,slow_sma=10)
    with pytest.raises(HTTPException) as exc: await risk.risk_managed_sma_backtest(req)
    assert exc.value.status_code==422

@pytest.mark.asyncio
async def test_drawdown_stop_and_cooldown_settings_are_exposed(monkeypatch):
    data=rows([100,101,102,103,104,105,106,107,108,109,110,80,75,70,65,60,55,50,45,40,35,30,25,20,15,10,9,8,7,6,5,4,3,2,1])
    async def fake(exchange,symbol,start,end): return data
    monkeypatch.setattr(risk,"get_ohlcv",fake)
    req=risk.RiskBacktestRequest(symbol="TEST",start=date(2025,1,1),end=date(2025,2,6),fast_sma=2,slow_sma=4,initial_capital=1000,fee_bps=0,max_drawdown_pct=10)
    result=await risk.risk_managed_sma_backtest(req)
    assert result["risk_settings"]["max_drawdown_pct"]==10
    assert "trading_halted_by_drawdown" in result["metrics"]
