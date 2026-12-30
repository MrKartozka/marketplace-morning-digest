from __future__ import annotations

import csv
from datetime import date as calendar_date
from math import isfinite
from pathlib import Path

from morning_digest.domain.models import DailyMetric

REQUIRED_COLUMNS = frozenset(
    {
        "date",
        "sku",
        "name",
        "category",
        "orders",
        "revenue_rub",
        "ad_spend_rub",
        "stock_units",
        "views",
        "cart_adds",
    }
)


class CsvMetricsSource:
    def __init__(self, csv_path: Path) -> None:
        self._csv_path = csv_path

    def load(self) -> tuple[list[DailyMetric], int]:
        if not self._csv_path.exists():
            raise FileNotFoundError(f"CSV file not found: {self._csv_path}")

        rows: list[DailyMetric] = []
        seen_keys: set[tuple[str, str]] = set()
        skipped = 0

        with self._csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            header = set(reader.fieldnames or [])
            if not REQUIRED_COLUMNS.issubset(header):
                missing = sorted(REQUIRED_COLUMNS - header)
                raise ValueError(f"CSV missing required columns: {', '.join(missing)}")

            for raw in reader:
                parsed = _parse_row(raw)
                if parsed is None or (parsed.date, parsed.sku) in seen_keys:
                    skipped += 1
                    continue
                seen_keys.add((parsed.date, parsed.sku))
                rows.append(parsed)

        if not rows:
            raise ValueError("CSV contains no valid rows to analyze.")
        return rows, skipped


def _parse_row(raw: dict[str, str | None]) -> DailyMetric | None:
    try:
        date = (raw.get("date") or "").strip()
        if calendar_date.fromisoformat(date).isoformat() != date:
            return None
        sku = (raw.get("sku") or "").strip()
        name = (raw.get("name") or "").strip()
        category = (raw.get("category") or "").strip()
        orders = int(raw["orders"] or "")
        revenue_rub = float(raw["revenue_rub"] or "")
        ad_spend_rub = float(raw["ad_spend_rub"] or "")
        stock_units = int(raw["stock_units"] or "")
        views = int(raw["views"] or "")
        cart_adds = int(raw["cart_adds"] or "")
    except (KeyError, TypeError, ValueError):
        return None

    if not sku or not name or not (name + sku).isprintable():
        return None
    if not isfinite(revenue_rub) or not isfinite(ad_spend_rub):
        return None
    if min(orders, revenue_rub, ad_spend_rub, stock_units, views, cart_adds) < 0:
        return None

    return DailyMetric(
        date=date,
        sku=sku,
        name=name,
        category=category,
        orders=orders,
        revenue_rub=revenue_rub,
        ad_spend_rub=ad_spend_rub,
        stock_units=stock_units,
        views=views,
        cart_adds=cart_adds,
    )
