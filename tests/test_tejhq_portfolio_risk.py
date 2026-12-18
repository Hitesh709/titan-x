"""Regression tests for TejHQ portfolio risk and walk-forward APIs."""
from datetime import date, timedelta
import pytest
from fastapi import HTTPException
from titan_x.api.v1 import tejhq_portfolio_risk as risk
from titan_x.api.v1 import tejhq_walk_forward as wf

def sample(closes):
    start = date(2025, 1, 1)
    return [{"date": (start + timedelta(days=i)).isoformat(), "close": v} for i, v in enumerate(closes)]

@pytest.mark.asyncio
async def test_inverse_volatility_weights_sum_and_risk_metrics(monkeypatch):
    data = {"CALM": sample([100, 101, 102, 103, 104, 105]), "VOL": sample([100, 110, 95, 115, 90, 120])}
    async def fake(exchange, symbol, start, end): return data[symbol]
    monkeypatch.setattr(risk, "get_ohlcv", fake)
    req = risk.PortfolioRiskRequest(symbols=["CALM", "VOL"], start=date(2025,1,1), end=date(2025,1,6), initial_capital=1000, fee_bps=0)
    result = await risk.portfolio_risk_allocation(req)
    weights = [item["weight_pct"] for item in result["allocations"]]
    assert sum(weights) == pytest.approx(100, abs=0.01)
    assert result["allocations"][0]["weight_pct"] > result["allocations"][1]["weight_pct"]
    assert "max_drawdown_pct" in result["metrics"]

@pytest.mark.asyncio
async def test_risk_rejects_duplicate_or_empty_symbol_list(monkeypatch):
    req = risk.PortfolioRiskRequest(symbols=["AAA", "AAA"], start=date(2025,1,1), end=date(2025,1,5))
    with pytest.raises(HTTPException) as exc: await risk.portfolio_risk_allocation(req)
    assert exc.value.status_code == 422

@pytest.mark.asyncio
async def test_walk_forward_train_test_split_and_test_metrics(monkeypatch):
    data = sample([10 + i * 0.5 for i in range(100)])
    async def fake(exchange, symbol, start, end): return data
    monkeypatch.setattr(wf, "get_ohlcv", fake)
    req = wf.WalkForwardRequest(symbol="TEST", start=date(2025,1,1), end=date(2025,4,10), fast_periods=[2,3], slow_periods=[5,8], train_fraction=0.7, fee_bps=0)
    result = await wf.walk_forward_sma(req)
    assert result["split"]["train_to"] < result["split"]["test_from"]
    assert result["split"]["test_rows"] > 0
    assert result["selected_parameters"]["fast_sma"] < result["selected_parameters"]["slow_sma"]
    assert "buy_hold_return_pct" in result["test_metrics"]

@pytest.mark.asyncio
async def test_walk_forward_rejects_invalid_pair_grid():
    req = wf.WalkForwardRequest(symbol="TEST", start=date(2025,1,1), end=date(2025,2,1), fast_periods=[10], slow_periods=[5])
    with pytest.raises(HTTPException) as exc: await wf.walk_forward_sma(req)
    assert exc.value.status_code == 422
