from __future__ import annotations

import pytest

from morning_digest.application.formatter import build_deterministic_digest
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


@pytest.mark.parametrize(
    ("spend", "stock", "kind", "severity", "details"),
    [
        (1504, 700, "high_drr", "medium", ("15.04%",)),
        (2296, 700, "high_drr", "medium", ("22.96%",)),
        (2300, 700, "high_drr", "high", ("23.0%",)),
        (1500, 696, "stockout_risk", "high", ("6.96 дн.",)),
        (1500, 296, "stockout_risk", "critical", ("2.96 дн.",)),
        (1504, 696, "double_alert", "critical", ("15.04%", "6.96 дн.")),
        (1504, 0, "stockout_risk", "critical", ("Остаток 0",)),
    ],
)
def test_alerts_use_unrounded_metrics(
    spend: float, stock: int, kind: str, severity: str, details: tuple[str, ...]
) -> None:
    row = _row(orders=100, revenue=10000, ad_spend=spend, stock=stock)
    report = analyze_store([row], Thresholds())
    assert report.healthy_skus == 0
    (signal,) = report.signals
    assert (signal.signal_type, signal.severity) == (kind, severity)
    assert all(detail in signal.metrics_note for detail in details)


def test_no_false_alarm_at_exact_fractional_money_limit() -> None:
    row = _row(revenue=8.20, ad_spend=1.23)
    assert not analyze_store([row], Thresholds()).signals


def test_stock_at_seven_days_with_fractional_daily_orders() -> None:
    rows = [_row(date=f"2026-12-{day}", orders=1, stock=3) for day in range(21, 28)]
    rows[-1] = _row(orders=3, stock=9)
    assert summarize_sku(rows).stock_days_left == 7
    assert not analyze_store(rows, Thresholds()).signals


def test_sales_drop_just_below_limit_does_not_trigger() -> None:
    rows = [_row(date="2026-12-26", orders=1001), _row(orders=601, stock=10000)]
    assert not analyze_store(rows, Thresholds()).signals


def test_custom_limits_keep_small_differences_visible() -> None:
    row = _row(revenue=1000000, ad_spend=185001, orders=100, stock=749)
    report = analyze_store([row], Thresholds(drr_pct=18.5, low_stock_days=7.5))
    (signal,) = report.signals
    assert signal.signal_type == "double_alert"
    assert "18.5001%" in signal.metrics_note
    assert "7.49 дн." in signal.metrics_note


def test_kopeck_is_visible_in_both_header_and_details() -> None:
    row = _row(orders=0, revenue=0, ad_spend=0.01)
    report = analyze_store([row], Thresholds())
    assert build_deterministic_digest(report).count("0.01 ₽") == 2


def test_custom_drr_priority_at_exactly_eight_points_above_limit() -> None:
    report = analyze_store([_row(revenue=100, ad_spend=9.12)], Thresholds(drr_pct=1.12))
    assert report.signals[0].severity == "high"


def test_very_small_excess_is_not_displayed_as_equality() -> None:
    report = analyze_store([_row(revenue=100000, ad_spend=15000.01)], Thresholds())
    assert "15.00001%" in report.signals[0].metrics_note
