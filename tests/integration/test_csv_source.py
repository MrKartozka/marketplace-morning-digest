from __future__ import annotations

from pathlib import Path

import pytest

from morning_digest.adapters.csv_source import CsvMetricsSource
from morning_digest.domain.models import Thresholds
from morning_digest.domain.rules import analyze_store

SAMPLE_CSV = Path(__file__).resolve().parents[2] / "data" / "marketplace_metrics.csv"


def test_sample_csv_detects_all_seven_scenarios_in_priority_order() -> None:
    rows, skipped = CsvMetricsSource(SAMPLE_CSV).load()
    assert skipped == 0
    assert len(rows) == 42

    report = analyze_store(rows, Thresholds())
    assert report.total_skus == 14
    assert report.healthy_skus == 7
    assert len(report.signals) == 7

    by_sku = {s.sku: s for s in report.signals}
    assert by_sku["SKU-105"].signal_type == "double_alert"
    assert by_sku["SKU-106"].signal_type == "ad_burn_zero_sales"
    assert by_sku["SKU-101"].signal_type == "stockout_risk"
    assert by_sku["SKU-101"].severity == "critical"
    assert by_sku["SKU-103"].signal_type == "high_drr"
    assert by_sku["SKU-102"].signal_type == "stockout_risk"
    assert by_sku["SKU-104"].signal_type == "high_drr"
    assert by_sku["SKU-107"].signal_type == "sales_drop"
    assert report.signals[0].sku == "SKU-105"
    assert report.total_revenue_rub == 711700
    assert report.total_ad_spend_rub == 98783
    assert report.store_drr_pct == 13.9
    assert "добавлений в корзину 28" in by_sku["SKU-106"].metrics_note
    assert "4 800 ₽" in by_sku["SKU-106"].metrics_note


def test_invalid_dates_and_nonfinite_values_are_skipped(tmp_path: Path) -> None:
    header, row = SAMPLE_CSV.read_text(encoding="utf-8").splitlines()[:2]
    path = tmp_path / "input.csv"
    path.write_text(
        "\n".join(
            [
                header,
                row.replace("2026-12-25", "2026-02-31"),
                row.replace("32300", "nan"),
                row.replace("2580", "inf"),
                row,
            ]
        ),
        encoding="utf-8",
    )
    rows, skipped = CsvMetricsSource(path).load()
    assert skipped == 3
    assert len(rows) == 1


def test_csv_source_skips_corrupted_and_duplicate_rows(tmp_path: Path) -> None:
    bad_csv = tmp_path / "dirty.csv"
    bad_csv.write_text(
        "date,sku,name,category,orders,revenue_rub,ad_spend_rub,stock_units,views,cart_adds\n"
        "2026-12-27,SKU-201,Товар А,Дом,10,10000,2500,200,500,40\n"
        "2026-12-27,SKU-201,Товар А дубль,Дом,10,10000,2500,200,500,40\n"
        "2026-12-27,SKU-BAD,Битый,Дом,-5,1000,100,10,100,5\n"
        "2026-12-27,SKU-NAN,Текст вместо числа,Дом,abc,1000,100,10,100,5\n"
        "2026-12-27,,Без SKU,Дом,5,1000,100,10,100,5\n",
        encoding="utf-8",
    )
    rows, skipped = CsvMetricsSource(bad_csv).load()
    assert len(rows) == 1
    assert skipped == 4


def test_csv_source_raises_when_all_rows_invalid(tmp_path: Path) -> None:
    empty_valid = tmp_path / "all_bad.csv"
    empty_valid.write_text(
        "date,sku,name,category,orders,revenue_rub,ad_spend_rub,stock_units,views,cart_adds\n"
        "2026-12-27,,Без SKU,Дом,5,1000,100,10,100,5\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="no valid rows"):
        CsvMetricsSource(empty_valid).load()


def test_csv_source_raises_on_missing_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        CsvMetricsSource(tmp_path / "missing.csv").load()


def test_csv_source_raises_on_missing_columns(tmp_path: Path) -> None:
    broken = tmp_path / "broken.csv"
    broken.write_text("date,sku\n2026-12-27,SKU-1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing required columns"):
        CsvMetricsSource(broken).load()
