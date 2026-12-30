from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import replace
from datetime import date
from decimal import Decimal

from morning_digest.domain.amounts import format_rub, total_kopecks
from morning_digest.domain.models import (
    AnalysisReport,
    DailyMetric,
    Severity,
    Signal,
    SkuSummary,
    Thresholds,
)


def _display_metric(value: float | None, *limits: float) -> str:
    """Keep the usual one decimal unless rounding obscures a threshold."""
    if value is None:
        return "—"
    for places in range(1, 5):
        rounded = round(value, places)
        if all(
            (value < limit and rounded < limit)
            or (value > limit and rounded > limit)
            or value == rounded == limit
            for limit in limits
        ):
            return f"{value:.{places}f}"
    return str(value)


def summarize_sku(sku_rows: Sequence[DailyMetric]) -> SkuSummary:
    if not sku_rows:
        raise ValueError("Cannot summarize an empty SKU sequence.")

    ordered = sorted(sku_rows, key=lambda r: r.date)
    days_count = len(ordered)
    total_orders = sum(r.orders for r in ordered)
    avg_daily_orders = total_orders / days_count
    revenue = total_kopecks(r.revenue_rub for r in ordered)
    spend = total_kopecks(r.ad_spend_rub for r in ordered)
    drr_pct = spend * 100 / revenue if revenue > 0 else None

    latest = ordered[-1]
    stock_days_left = latest.stock_units * days_count / total_orders if total_orders > 0 else None

    adjacent = (
        days_count >= 2
        and (date.fromisoformat(latest.date) - date.fromisoformat(ordered[-2].date)).days == 1
    )
    prev_orders = ordered[-2].orders if adjacent else None
    orders_drop_pct: float | None = None
    if prev_orders is not None and prev_orders >= 5:
        drop = (prev_orders - latest.orders) * 100 / prev_orders
        if drop > 0:
            orders_drop_pct = drop

    return SkuSummary(
        sku=latest.sku,
        name=latest.name,
        category=latest.category,
        days_count=days_count,
        total_orders=total_orders,
        avg_daily_orders=avg_daily_orders,
        total_revenue_rub=revenue / 100,
        total_ad_spend_rub=spend / 100,
        drr_pct=drr_pct,
        latest_stock_units=latest.stock_units,
        stock_days_left=stock_days_left,
        latest_day_orders=latest.orders,
        prev_day_orders=prev_orders,
        orders_drop_pct=orders_drop_pct,
        total_cart_adds=sum(r.cart_adds for r in ordered),
        funnel=" → ".join(f"{r.date}: {r.views}/{r.cart_adds}/{r.orders}" for r in ordered[-2:]),
    )


def _stock_signal(summary: SkuSummary, is_critical_stock: bool, stock_days: str) -> Signal:
    if summary.latest_stock_units == 0:
        return Signal(
            sku=summary.sku,
            name=summary.name,
            category=summary.category,
            severity="critical",
            signal_type="stockout_risk",
            headline="Нет на складе",
            metrics_note=f"Остаток 0 шт., расходы на рекламу за период {format_rub(summary.total_ad_spend_rub)}",
            action="Проверить активные кампании и срочно пополнить склад.",
            alternative="Проверить остатки на других складах и остановить рекламу до поставки.",
            priority_score=105,
        )

    severity: Severity = "critical" if is_critical_stock else "high"
    return Signal(
        sku=summary.sku,
        name=summary.name,
        category=summary.category,
        severity=severity,
        signal_type="stockout_risk",
        headline="Нужна поставка" if is_critical_stock else "Мало товара",
        metrics_note=(
            f"Остаток {summary.latest_stock_units} шт "
            f"(~{stock_days} дн. при {summary.avg_daily_orders:.1f} шт/день)"
        ),
        action=(
            "Оформить срочную отгрузку сегодня."
            if is_critical_stock
            else "Забронировать ближайшую поставку."
        ),
        alternative=(
            "Сегодня проверить возможность переброски с другого склада."
            if is_critical_stock
            else "Сверить дату следующей поставки с запасом."
        ),
        priority_score=90 if is_critical_stock else 75,
    )


def evaluate_sku_signal(summary: SkuSummary, thresholds: Thresholds) -> Signal | None:
    is_zero_sales_burn = summary.total_orders == 0 and summary.total_ad_spend_rub > 0
    is_high_drr = summary.drr_pct is not None and summary.drr_pct > thresholds.drr_pct
    is_low_stock = (
        summary.stock_days_left is not None and summary.stock_days_left < thresholds.low_stock_days
    )
    is_critical_stock = (
        summary.stock_days_left is not None
        and summary.stock_days_left < thresholds.critical_stock_days
    )
    is_sales_drop = (
        summary.orders_drop_pct is not None
        and summary.orders_drop_pct >= thresholds.sales_drop_pct
        and not is_low_stock
    )

    stock_days = _display_metric(
        summary.stock_days_left, thresholds.low_stock_days, thresholds.critical_stock_days
    )
    high_priority_drr = float(Decimal(str(thresholds.drr_pct)) + 8)
    drr = _display_metric(summary.drr_pct, thresholds.drr_pct, high_priority_drr)

    if summary.latest_stock_units == 0 or (is_low_stock and not is_high_drr):
        return _stock_signal(summary, is_critical_stock, stock_days)
    if is_high_drr and is_low_stock:
        return Signal(
            sku=summary.sku,
            name=summary.name,
            category=summary.category,
            severity="critical",
            signal_type="double_alert",
            headline="Дорогая реклама и мало товара",
            metrics_note=(
                f"ДРР {drr}% (расход {format_rub(summary.total_ad_spend_rub)}), "
                f"остаток {summary.latest_stock_units} шт (~{stock_days} дн.)"
            ),
            action="Приостановить рекламу и согласовать поставку.",
            alternative="Уточнить дату поставки и снизить ставки до пополнения.",
            priority_score=100,
        )

    if is_zero_sales_burn:
        return Signal(
            sku=summary.sku,
            name=summary.name,
            category=summary.category,
            severity="critical",
            signal_type="ad_burn_zero_sales",
            headline="Реклама без заказов",
            metrics_note=(
                f"Расход {format_rub(summary.total_ad_spend_rub)} за {summary.days_count} дн., "
                f"добавлений в корзину {summary.total_cart_adds}, заказов 0"
            ),
            action="Приостановить кампанию и проверить поисковые запросы.",
            alternative=(
                "Приостановить рекламу и проверить цену и срок доставки."
                if summary.total_cart_adds
                else "Приостановить рекламу и проверить соответствие карточки запросам."
            ),
            priority_score=95,
        )

    if is_high_drr:
        severity: Severity = "high" if (summary.drr_pct or 0.0) >= high_priority_drr else "medium"
        return Signal(
            sku=summary.sku,
            name=summary.name,
            category=summary.category,
            severity=severity,
            signal_type="high_drr",
            headline="Высокая доля рекламы",
            metrics_note=(
                f"ДРР {drr}% "
                f"(реклама {format_rub(summary.total_ad_spend_rub)} "
                f"при выручке {format_rub(summary.total_revenue_rub)})"
            ),
            action="Снизить ставки по дорогим запросам.",
            alternative="Проверить конверсию в заказ и пересмотреть ставки.",
            priority_score=80 if severity == "high" else 65,
        )

    if is_sales_drop:
        return Signal(
            sku=summary.sku,
            name=summary.name,
            category=summary.category,
            severity="medium",
            signal_type="sales_drop",
            headline="Падение заказов",
            metrics_note=(
                f"Заказы упали с {summary.prev_day_orders} до {summary.latest_day_orders} шт "
                f"(−{_display_metric(summary.orders_drop_pct, thresholds.sales_drop_pct)}%), остаток {summary.latest_stock_units} шт"
            ),
            action="Проверить позиции в поиске и показы рекламы.",
            alternative="Сравнить цену и срок доставки с конкурентами.",
            priority_score=60,
        )

    return None


def analyze_store(
    rows: Sequence[DailyMetric],
    thresholds: Thresholds,
    skipped_rows: int = 0,
) -> AnalysisReport:
    if not rows:
        raise ValueError("Cannot analyze an empty dataset.")

    by_sku: dict[str, list[DailyMetric]] = defaultdict(list)
    dates: set[str] = set()
    for row in rows:
        by_sku[row.sku].append(row)
        dates.add(row.date)

    summaries = [summarize_sku(group) for group in by_sku.values()]
    signals = [
        replace(sig, funnel=summary.funnel)
        for summary in summaries
        if (sig := evaluate_sku_signal(summary, thresholds)) is not None
    ]
    signals.sort(key=lambda sig: (-sig.priority_score, sig.sku))

    revenue = total_kopecks(s.total_revenue_rub for s in summaries)
    spend = total_kopecks(s.total_ad_spend_rub for s in summaries)
    store_drr_pct = round(spend * 100 / revenue, 1) if revenue > 0 else None

    flagged_skus = {sig.sku for sig in signals}
    sorted_dates = sorted(dates)
    return AnalysisReport(
        period_start=sorted_dates[0],
        period_end=sorted_dates[-1],
        total_skus=len(summaries),
        healthy_skus=len(summaries) - len(flagged_skus),
        total_revenue_rub=revenue / 100,
        total_ad_spend_rub=spend / 100,
        store_drr_pct=store_drr_pct,
        signals=tuple(signals),
        skipped_rows=skipped_rows,
    )
