from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite
from typing import Literal

Severity = Literal["critical", "high", "medium"]
SignalType = Literal[
    "double_alert",
    "ad_burn_zero_sales",
    "stockout_risk",
    "high_drr",
    "sales_drop",
]


@dataclass(frozen=True, slots=True)
class Thresholds:
    drr_pct: float = 15.0
    low_stock_days: float = 7.0
    critical_stock_days: float = 3.0
    sales_drop_pct: float = 40.0

    def __post_init__(self) -> None:
        if not all(
            map(
                isfinite,
                (self.drr_pct, self.low_stock_days, self.critical_stock_days, self.sales_drop_pct),
            )
        ):
            raise ValueError("Thresholds must be finite.")
        if self.drr_pct <= 0:
            raise ValueError("drr_pct must be positive.")
        if self.critical_stock_days <= 0 or self.low_stock_days <= 0:
            raise ValueError("Stock day thresholds must be positive.")
        if self.critical_stock_days >= self.low_stock_days:
            raise ValueError("critical_stock_days must be smaller than low_stock_days.")
        if not 0 < self.sales_drop_pct <= 100:
            raise ValueError("sales_drop_pct must be in (0, 100].")


@dataclass(frozen=True, slots=True)
class DailyMetric:
    date: str
    sku: str
    name: str
    category: str
    orders: int
    revenue_rub: float
    ad_spend_rub: float
    stock_units: int
    views: int
    cart_adds: int


@dataclass(frozen=True, slots=True)
class SkuSummary:
    sku: str
    name: str
    category: str
    days_count: int
    total_orders: int
    avg_daily_orders: float
    total_revenue_rub: float
    total_ad_spend_rub: float
    drr_pct: float | None
    latest_stock_units: int
    stock_days_left: float | None
    latest_day_orders: int
    prev_day_orders: int | None
    orders_drop_pct: float | None
    total_cart_adds: int
    funnel: str


@dataclass(frozen=True, slots=True)
class Signal:
    sku: str
    name: str
    category: str
    severity: Severity
    signal_type: SignalType
    headline: str
    metrics_note: str
    action: str
    priority_score: int
    alternative: str = ""
    funnel: str = ""


@dataclass(frozen=True, slots=True)
class AnalysisReport:
    period_start: str
    period_end: str
    total_skus: int
    healthy_skus: int
    total_revenue_rub: float
    total_ad_spend_rub: float
    store_drr_pct: float | None
    signals: tuple[Signal, ...] = field(default_factory=tuple)
    skipped_rows: int = 0


@dataclass(frozen=True, slots=True)
class DigestResult:
    run_id: int
    report: AnalysisReport
    digest_text: str
    summary_mode: str
    delivery_status: str
    delivered: bool
