"""Regression tests for TejHQ historical data and SMA backtest endpoints."""
from datetime import date, timedelta

import pytest
from fastapi import HTTPException

from titan_x.api.v1 import tejhq_history as history


def sample_rows(closes: list[float]) -> list[dict[str, object]]:
    start = date(2025, 1, 1)
    return [
        {"date": (start + timedelta(days=index)).isoformat(), "close": close}
        for index, close in enumerate(closes)
    ]


@pytest.mark.asyncio
async def test_backtest_uses_completed_day_signal_and_accounts_for_fees(monkeypatch):
    rows = sample_rows([10, 10, 10, 20, 20, 20, 10, 10])

    async def fake_get_ohlcv(exchange, symbol, start, end):
        return rows

    monkeypatch.setattr(history, "get_ohlcv", fake_get_ohlcv)
    request = history.BacktestRequest(
        exchange="nse",
        symbol="TEST",
        start=date(2025, 1, 1),
        end=date(2025, 1, 8),
        fast_sma=2,
        slow_sma=3,
        initial_capital=1000,
        fee_bps=10,
    )

    result = await history.sma_crossover_backtest(request)

    assert result["metrics"]["initial_capital"] == 1000
    assert result["metrics"]["final_equity"] > 0
    assert result["metrics"]["closed_trades"] >= 1
    assert result["equity_curve"][-1]["date"] == rows[-1]["date"]
    assert all(point["equity"] >= 0 for point in result["equity_curve"])
    assert all(trade["fee"] >= 0 for trade in result["trades"])


@pytest.mark.asyncio
async def test_backtest_rejects_fast_sma_not_lower_than_slow(monkeypatch):
    async def fake_get_ohlcv(exchange, symbol, start, end):
        return sample_rows([10] * 10)

    monkeypatch.setattr(history, "get_ohlcv", fake_get_ohlcv)
    request = history.BacktestRequest(
        symbol="TEST",
        start=date(2025, 1, 1),
        end=date(2025, 1, 10),
        fast_sma=5,
        slow_sma=5,
    )

    with pytest.raises(HTTPException) as exc:
        await history.sma_crossover_backtest(request)

    assert exc.value.status_code == 422
    assert "fast_sma" in exc.value.detail


@pytest.mark.asyncio
async def test_backtest_rejects_insufficient_history(monkeypatch):
    async def fake_get_ohlcv(exchange, symbol, start, end):
        return sample_rows([10, 11, 12])

    monkeypatch.setattr(history, "get_ohlcv", fake_get_ohlcv)
    request = history.BacktestRequest(
        symbol="TEST",
        start=date(2025, 1, 1),
        end=date(2025, 1, 3),
        fast_sma=2,
        slow_sma=5,
    )

    with pytest.raises(HTTPException) as exc:
        await history.sma_crossover_backtest(request)

    assert exc.value.status_code == 422
    assert "valid daily rows" in exc.value.detail


@pytest.mark.asyncio
async def test_backtest_skips_invalid_close_rows_and_sorts_dates(monkeypatch):
    rows = [
        {"date": "2025-01-04", "close": "14"},
        {"date": "2025-01-02", "close": "12"},
        {"date": "2025-01-01", "close": "10"},
        {"date": "2025-01-03", "close": "bad"},
        {"date": "2025-01-05", "close": 0},
        {"date": "2025-01-06", "close": 15},
        {"date": "2025-01-07", "close": 16},
    ]

    async def fake_get_ohlcv(exchange, symbol, start, end):
        return rows

    monkeypatch.setattr(history, "get_ohlcv", fake_get_ohlcv)
    request = history.BacktestRequest(
        symbol="TEST",
        start=date(2025, 1, 1),
        end=date(2025, 1, 7),
        fast_sma=2,
        slow_sma=3,
    )

    result = await history.sma_crossover_backtest(request)

    dates = [point["date"] for point in result["equity_curve"]]
    assert dates == sorted(dates)
    assert len(dates) == 5
