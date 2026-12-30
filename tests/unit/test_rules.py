from __future__ import annotations

import pytest

from morning_digest.domain.models import DailyMetric, Thresholds
from morning_digest.domain.rules import analyze_store, summarize_sku


def _row(
    *,
    date: str = "2026-12-27",
    sku: str = "SKU-100",
    name: str = "Товар",
    orders: int = 10,
    revenue: float = 20000.0,
    ad_spend: float = 1500.0,
    stock: int = 150,
) -> DailyMetric:
    return DailyMetric(
        date=date,
        sku=sku,
        name=name,
        category="Дом",
        orders=orders,
        revenue_rub=revenue,
        ad_spend_rub=ad_spend,
        stock_units=stock,
        views=500,
        cart_adds=40,
    )


def test_summarize_sku_computes_drr_stock_days_and_drop() -> None:
    summary = summarize_sku(
        [
            _row(date="2026-12-26", orders=20, revenue=40000, ad_spend=4000, stock=100),
            _row(date="2026-12-27", orders=10, revenue=20000, ad_spend=2000, stock=90),
        ]
    )
    assert summary.avg_daily_orders == 15.0
    assert summary.drr_pct == 10.0
    assert summary.stock_days_left == 6.0
    assert summary.orders_drop_pct == 50.0


def test_analyze_store_prioritizes_double_alert_above_single_risks() -> None:
    rows = [
        _row(sku="SKU-DROP", date="2026-12-26", orders=20, revenue=40000, ad_spend=2000, stock=500),
        _row(sku="SKU-DROP", date="2026-12-27", orders=8, revenue=16000, ad_spend=800, stock=492),
        _row(sku="SKU-BURN", date="2026-12-27", orders=0, revenue=0, ad_spend=3200, stock=90),
        _row(
            sku="SKU-DOUBLE", date="2026-12-27", orders=10, revenue=10000, ad_spend=2500, stock=30
        ),
        _row(sku="SKU-OK", date="2026-12-27", orders=12, revenue=36000, ad_spend=2000, stock=300),
    ]
    report = analyze_store(rows, Thresholds())

    assert report.total_skus == 4
    assert report.healthy_skus == 1
    assert [s.sku for s in report.signals] == ["SKU-DOUBLE", "SKU-BURN", "SKU-DROP"]
    assert report.signals[0].signal_type == "double_alert"
    assert report.signals[1].signal_type == "ad_burn_zero_sales"
    assert report.signals[2].signal_type == "sales_drop"


def test_rules_reject_empty_inputs() -> None:
    with pytest.raises(ValueError, match="empty SKU"):
        summarize_sku([])
    with pytest.raises(ValueError, match="empty dataset"):
        analyze_store([], Thresholds())


def test_thresholds_must_be_finite() -> None:
    with pytest.raises(ValueError, match="finite"):
        Thresholds(drr_pct=float("nan"))


def test_rules_at_thresholds() -> None:
    limit = Thresholds()
    assert not analyze_store([_row(stock=70, ad_spend=3000)], limit).signals
    assert analyze_store([_row(stock=30)], limit).signals[0].severity == "high"
    assert analyze_store([_row(stock=29)], limit).signals[0].severity == "critical"
    rows = [_row(date="2026-12-26", orders=5), _row(orders=3)]
    assert analyze_store(rows, limit).signals[0].signal_type == "sales_drop"
