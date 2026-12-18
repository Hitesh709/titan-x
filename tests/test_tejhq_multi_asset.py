"""Regression tests for the multi-asset SMA rotation endpoint."""
from datetime import date, timedelta

import pytest
from fastapi import HTTPException

from titan_x.api.v1 import tejhq_multi_asset as multi


def rows(closes: list[float]) -> list[dict[str, object]]:
    first = date(2025, 1, 1)
    return [{"date": (first + timedelta(days=i)).isoformat(), "close": close}
            for i, close in enumerate(closes)]


@pytest.mark.asyncio
async def test_rotation_backtest_returns_metrics_curve_and_trade_log(monkeypatch):
    data = {
        "AAA": rows([10, 10, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19]),
        "BBB": rows([20, 20, 20, 20, 20, 20, 20, 20, 20, 20, 20, 20]),
    }

    async def fake_get(exchange, symbol, start, end):
        return data[symbol]

    monkeypatch.setattr(multi, "get_ohlcv", fake_get)
    request = multi.RotationRequest(
        symbols=["AAA", "BBB"], start=date(2025, 1, 1), end=date(2025, 1, 12),
        fast_sma=2, slow_sma=3, initial_capital=1000, fee_bps=0,
        rebalance_every=2, max_positions=1, max_weight_pct=100,
    )
    result = await multi.multi_asset_sma_rotation(request)
    assert result["metrics"]["initial_capital"] == 1000
    assert result["metrics"]["final_equity"] > 0
    assert len(result["equity_curve"]) == 12
    assert result["period"]["from"] == "2025-01-01"
    assert result["period"]["to"] == "2025-01-12"
    assert "rebalance_log" in result
    assert "ending_holdings" in result


@pytest.mark.asyncio
async def test_rotation_rejects_fast_period_not_below_slow():
    request = multi.RotationRequest(
        symbols=["AAA", "BBB"], start=date(2025, 1, 1), end=date(2025, 2, 1),
        fast_sma=5, slow_sma=5,
    )
    with pytest.raises(HTTPException) as exc:
        await multi.multi_asset_sma_rotation(request)
    assert exc.value.status_code == 422


@pytest.mark.asyncio
async def test_rotation_rejects_duplicate_or_too_few_symbols():
    request = multi.RotationRequest(
        symbols=["AAA", "AAA"], start=date(2025, 1, 1), end=date(2025, 2, 1),
    )
    with pytest.raises(HTTPException) as exc:
        await multi.multi_asset_sma_rotation(request)
    assert exc.value.status_code == 422


@pytest.mark.asyncio
async def test_rotation_requires_max_positions_not_exceed_universe():
    request = multi.RotationRequest(
        symbols=["AAA", "BBB"], start=date(2025, 1, 1), end=date(2025, 2, 1),
        max_positions=3,
    )
    with pytest.raises(HTTPException) as exc:
        await multi.multi_asset_sma_rotation(request)
    assert exc.value.status_code == 422
    assert "max_positions" in exc.value.detail


@pytest.mark.asyncio
async def test_rotation_aligns_only_common_dates_and_valid_prices(monkeypatch):
    a = rows([10, 11, 12, 13, 14, 15, 16, 17])
    b = rows([20, 21, 22, 23, 24, 25, 26, 27])[1:]
    async def fake_get(exchange, symbol, start, end):
        return a if symbol == "AAA" else b
    monkeypatch.setattr(multi, "get_ohlcv", fake_get)
    request = multi.RotationRequest(
        symbols=["AAA", "BBB"], start=date(2025, 1, 1), end=date(2025, 1, 9),
        fast_sma=2, slow_sma=3, max_positions=1, max_weight_pct=100,
    )
    result = await multi.multi_asset_sma_rotation(request)
    assert result["period"]["from"] == "2025-01-02"
    assert result["period"]["to"] == "2025-01-08"
    assert len(result["equity_curve"]) == 7
