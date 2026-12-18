"""Regression tests for portfolio stress scenarios and risk alert signals."""
from datetime import date, timedelta

import pytest
from fastapi import HTTPException

from titan_x.api.v1 import tejhq_portfolio_stress as stress


def rows(values):
    first = date(2025, 1, 1)
    return [{"date": (first + timedelta(days=i)).isoformat(), "close": v}
            for i, v in enumerate(values)]


@pytest.mark.asyncio
async def test_stress_endpoint_returns_curve_alerts_and_scenarios(monkeypatch):
    data = {"AAA": rows([100, 105, 110, 95, 80, 85]), "BBB": rows([50, 51, 52, 48, 40, 42])}
    async def fake_get(exchange, symbol, start, end):
        return data[symbol]
    monkeypatch.setattr(stress, "get_ohlcv", fake_get)
    req = stress.StressRequest(symbols=["AAA", "BBB"], start=date(2025, 1, 1), end=date(2025, 1, 6),
                               initial_capital=10000, alert_drawdown_pct=5, critical_drawdown_pct=10,
                               daily_loss_alert_pct=5, stress_shocks_pct=[-10, -20])
    result = await stress.portfolio_stress_alerts(req)
    assert len(result["historical_equity_curve"]) == 6
    assert result["metrics"]["final_equity"] > 0
    assert result["stress_scenarios"][0]["shock_pct"] == -10
    assert result["metrics"]["alert_count"] == len(result["alerts"])
    assert result["weights_pct"]["AAA"] == 50


@pytest.mark.asyncio
async def test_stress_endpoint_rejects_warning_at_or_above_critical():
    req = stress.StressRequest(symbols=["AAA"], start=date(2025, 1, 1), end=date(2025, 1, 5),
                               alert_drawdown_pct=20, critical_drawdown_pct=20)
    with pytest.raises(HTTPException) as exc:
        await stress.portfolio_stress_alerts(req)
    assert exc.value.status_code == 422


@pytest.mark.asyncio
async def test_stress_endpoint_normalizes_weights_and_checks_shocks(monkeypatch):
    async def fake_get(exchange, symbol, start, end):
        return rows([10, 11, 12, 13])
    monkeypatch.setattr(stress, "get_ohlcv", fake_get)
    req = stress.StressRequest(symbols=["AAA", "BBB"], start=date(2025, 1, 1), end=date(2025, 1, 4),
                               weights_pct={"AAA": 3, "BBB": 1}, stress_shocks_pct=[-15])
    result = await stress.portfolio_stress_alerts(req)
    assert result["weights_pct"]["AAA"] == 75
    assert result["weights_pct"]["BBB"] == 25
    bad = req.model_copy(update={"stress_shocks_pct": [5]})
    with pytest.raises(HTTPException) as exc:
        await stress.portfolio_stress_alerts(bad)
    assert exc.value.status_code == 422


@pytest.mark.asyncio
async def test_stress_endpoint_uses_common_dates(monkeypatch):
    a, b = rows([10, 11, 12, 13, 14]), rows([20, 21, 22, 23, 24])[1:]
    async def fake_get(exchange, symbol, start, end):
        return a if symbol == "AAA" else b
    monkeypatch.setattr(stress, "get_ohlcv", fake_get)
    req = stress.StressRequest(symbols=["AAA", "BBB"], start=date(2025, 1, 1), end=date(2025, 1, 5))
    result = await stress.portfolio_stress_alerts(req)
    assert result["period"]["from"] == "2025-01-02"
    assert len(result["historical_equity_curve"]) == 4


@pytest.mark.asyncio
async def test_stress_endpoint_rejects_unknown_symbols_and_nonfinite_weights(monkeypatch):
    async def fake_get(exchange, symbol, start, end):
        return rows([10, 11, 12])
    monkeypatch.setattr(stress, "get_ohlcv", fake_get)
    unknown = stress.StressRequest(symbols=["AAA"], start=date(2025, 1, 1), end=date(2025, 1, 3),
                                  weights_pct={"BBB": 100})
    with pytest.raises(HTTPException) as exc:
        await stress.portfolio_stress_alerts(unknown)
    assert exc.value.status_code == 422
    invalid = unknown.model_copy(update={"weights_pct": {"AAA": float("nan")}})
    with pytest.raises(HTTPException) as exc:
        await stress.portfolio_stress_alerts(invalid)
    assert exc.value.status_code == 422


@pytest.mark.asyncio
async def test_stress_endpoint_rejects_nonfinite_or_extreme_shocks(monkeypatch):
    async def fake_get(exchange, symbol, start, end):
        return rows([10, 11, 12])
    monkeypatch.setattr(stress, "get_ohlcv", fake_get)
    req = stress.StressRequest(symbols=["AAA"], start=date(2025, 1, 1), end=date(2025, 1, 3),
                               stress_shocks_pct=[float("nan")])
    with pytest.raises(HTTPException) as exc:
        await stress.portfolio_stress_alerts(req)
    assert exc.value.status_code == 422
    req = req.model_copy(update={"stress_shocks_pct": [-100]})
    with pytest.raises(HTTPException) as exc:
        await stress.portfolio_stress_alerts(req)
    assert exc.value.status_code == 422


@pytest.mark.asyncio
async def test_stress_endpoint_rejects_reversed_dates():
    req = stress.StressRequest(symbols=["AAA"], start=date(2025, 1, 5), end=date(2025, 1, 1))
    with pytest.raises(HTTPException) as exc:
        await stress.portfolio_stress_alerts(req)
    assert exc.value.status_code == 422
