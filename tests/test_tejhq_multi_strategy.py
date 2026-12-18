"""Tests for blended multi-strategy portfolio backtest."""
from datetime import date, timedelta

import pytest
from fastapi import HTTPException

from titan_x.api.v1 import tejhq_multi_strategy as multi


def rows(values):
    start = date(2024, 1, 1)
    return [{"date": (start + timedelta(days=i)).isoformat(), "close": v}
            for i, v in enumerate(values)]


@pytest.mark.asyncio
async def test_blended_strategy_returns_sleeve_and_combined_curves(monkeypatch):
    dataset = {
        "AAA": rows([10 + i * 0.3 for i in range(90)]),
        "BBB": rows([20 + i * 0.1 for i in range(90)]),
    }
    async def fake_get(exchange, symbol, start, end):
        return dataset[symbol]
    monkeypatch.setattr(multi, "get_ohlcv", fake_get)
    request = multi.MultiStrategyRequest(
        symbols=["AAA", "BBB"], start=date(2024, 1, 1), end=date(2024, 4, 1),
        fast_sma=3, slow_sma=5, risk_lookback=20, initial_capital=10000,
        strategy_weight_pct=70, benchmark_weight_pct=30, max_positions=1,
        max_weight_pct=100, fee_bps=0, rebalance_every=5,
    )
    result = await multi.multi_strategy_allocation(request)
    assert result["combined_metrics"]["initial_capital"] == 10000
    assert result["strategy_sleeve_metrics"]["initial_capital"] == 7000
    assert result["benchmark_sleeve_metrics"]["initial_capital"] == 3000
    assert len(result["combined_equity_curve"]) == 90
    assert result["strategy_equity_curve"]
    assert result["benchmark_equity_curve"]
    assert "rebalance_log" in result and "trade_log" in result


@pytest.mark.asyncio
async def test_blended_strategy_requires_weights_sum_to_100():
    request = multi.MultiStrategyRequest(
        symbols=["AAA", "BBB"], start=date(2024, 1, 1), end=date(2024, 5, 1),
        strategy_weight_pct=60, benchmark_weight_pct=30,
    )
    with pytest.raises(HTTPException) as exc:
        await multi.multi_strategy_allocation(request)
    assert exc.value.status_code == 422


@pytest.mark.asyncio
async def test_blended_strategy_rejects_invalid_sma_and_positions():
    request = multi.MultiStrategyRequest(
        symbols=["AAA", "BBB"], start=date(2024, 1, 1), end=date(2024, 5, 1),
        fast_sma=50, slow_sma=20,
    )
    with pytest.raises(HTTPException) as exc:
        await multi.multi_strategy_allocation(request)
    assert exc.value.status_code == 422


@pytest.mark.asyncio
async def test_blended_strategy_uses_common_dates(monkeypatch):
    a, b = rows([10 + i for i in range(80)]), rows([20 + i for i in range(80)])[2:]
    async def fake_get(exchange, symbol, start, end):
        return a if symbol == "AAA" else b
    monkeypatch.setattr(multi, "get_ohlcv", fake_get)
    request = multi.MultiStrategyRequest(
        symbols=["AAA", "BBB"], start=date(2024, 1, 1), end=date(2024, 5, 1),
        fast_sma=3, slow_sma=5, risk_lookback=20, max_positions=1,
        max_weight_pct=100, fee_bps=0,
    )
    result = await multi.multi_strategy_allocation(request)
    assert result["period"]["from"] == "2024-01-03"
    assert len(result["combined_equity_curve"]) == 78
