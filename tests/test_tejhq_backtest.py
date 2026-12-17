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


@pytest.mark.asyncio
async def test_advanced_metrics_include_benchmark_and_risk_statistics(monkeypatch):
    rows = sample_rows([10, 11, 12, 13, 14, 15, 16, 17, 18, 19])

    async def fake_get_ohlcv(exchange, symbol, start, end):
        return rows

    monkeypatch.setattr(history, "get_ohlcv", fake_get_ohlcv)
    request = history.BacktestRequest(
        symbol="TEST",
        start=date(2025, 1, 1),
        end=date(2025, 1, 10),
        fast_sma=2,
        slow_sma=3,
        initial_capital=1000,
        fee_bps=0,
    )

    result = await history.sma_crossover_backtest(request)
    metrics = result["metrics"]

    assert "cagr_pct" in metrics
    assert "annualized_sharpe_ratio" in metrics
    assert "daily_volatility_pct" in metrics
    assert "win_rate_pct" in metrics
    assert "profit_factor" in metrics
    assert "benchmark_buy_hold_final_equity" in metrics
    assert "benchmark_buy_hold_return_pct" in metrics
    assert "strategy_vs_benchmark_pct" in metrics
    assert metrics["benchmark_buy_hold_final_equity"] == 1900


@pytest.mark.asyncio
async def test_compare_sma_ranks_valid_combinations_and_rejects_empty_grid(monkeypatch):
    async def fake_backtest(request):
        return {"metrics": {"net_return_pct": float(request.fast_sma),
                           "final_equity": 100000 + request.fast_sma,
                           "max_drawdown_pct": 2.0}}
    monkeypatch.setattr(history, "sma_crossover_backtest", fake_backtest)
    request = history.StrategyCompareRequest(
        symbol="TEST", start=date(2025, 1, 1), end=date(2025, 2, 1),
        fast_periods=[5, 10], slow_periods=[20, 30],
    )
    result = await history.compare_sma_strategies(request)
    assert result["combinations_tested"] == 4
    assert result["ranking"][0]["net_return_pct"] >= result["ranking"][-1]["net_return_pct"]
    assert result["best_by_net_return"]["fast_sma"] == 10

    invalid = history.StrategyCompareRequest(
        symbol="TEST", start=date(2025, 1, 1), end=date(2025, 2, 1),
        fast_periods=[20], slow_periods=[10],
    )
    with pytest.raises(HTTPException) as exc:
        await history.compare_sma_strategies(invalid)
    assert exc.value.status_code == 422


@pytest.mark.asyncio
async def test_compare_sma_limits_parameter_grid(monkeypatch):
    request = history.StrategyCompareRequest(
        symbol="TEST", start=date(2025, 1, 1), end=date(2025, 2, 1),
        fast_periods=[2, 3, 4, 5], slow_periods=[10, 20, 30, 40],
    )
    with pytest.raises(HTTPException) as exc:
        await history.compare_sma_strategies(request)
    assert exc.value.status_code == 422
    assert "Maximum 12" in exc.value.detail


@pytest.mark.asyncio
async def test_portfolio_backtest_equal_weight_and_common_date_alignment(monkeypatch):
    prices = {
        "AAA": sample_rows([10, 11, 12, 13, 14, 15, 16, 17]),
        "BBB": sample_rows([20, 22, 24, 26, 28, 30, 32, 34]),
    }
    async def fake_get_ohlcv(exchange, symbol, start, end):
        return prices[symbol]
    monkeypatch.setattr(history, "get_ohlcv", fake_get_ohlcv)
    request = history.PortfolioBacktestRequest(
        symbols=["AAA", "BBB"], start=date(2025,1,1), end=date(2025,1,8),
        initial_capital=1000, fee_bps=0, slow_sma=3,
    )
    result = await history.portfolio_backtest(request)
    assert result["symbols"] == ["AAA", "BBB"]
    assert result["metrics"]["equal_weight_pct"] == 50
    assert result["metrics"]["final_equity"] == 1700
    assert len(result["equity_curve"]) == 8
    assert all(a["weight_pct"] == 50 for a in result["allocations"])


@pytest.mark.asyncio
async def test_portfolio_backtest_requires_distinct_symbols(monkeypatch):
    request = history.PortfolioBacktestRequest(
        symbols=["AAA", "AAA"], start=date(2025,1,1), end=date(2025,1,8),
    )
    with pytest.raises(HTTPException) as exc:
        await history.portfolio_backtest(request)
    assert exc.value.status_code == 422
