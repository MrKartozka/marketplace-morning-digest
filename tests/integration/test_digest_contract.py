from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest

from morning_digest.adapters import CsvMetricsSource
from morning_digest.application import MorningDigestService, build_deterministic_digest
from morning_digest.domain import AnalysisReport, Thresholds, analyze_store

SAMPLE = Path(__file__).resolve().parents[2] / "data" / "marketplace_metrics.csv"


@pytest.fixture
def report() -> AnalysisReport:
    rows, _ = CsvMetricsSource(SAMPLE).load()
    return analyze_store(rows, Thresholds())


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("4 800", "48 000"),
        ("35 шт", "350 шт"),
        ("22.5%", "28.4%"),
    ],
)
def test_forged_digest_never_reaches_manager(
    report: AnalysisReport, before: str, after: str
) -> None:
    original = build_deterministic_digest(report)
    assert before in original
    model = Mock()
    model.generate.return_value = original.replace(before, after)
    notifier = Mock()
    notifier.send.return_value = (True, "sent")
    result = MorningDigestService(
        CsvMetricsSource(SAMPLE), Mock(), notifier, Thresholds(), model
    ).run()
    assert result.summary_mode.startswith("deterministic_fallback")
    notifier.send.assert_called_once_with(original)


def test_zero_revenue_and_empty_stock() -> None:
    rows, _ = CsvMetricsSource(SAMPLE).load()
    lamp = [replace(r, stock_units=0, ad_spend_rub=0) for r in rows if r.sku == "SKU-106"]
    result = analyze_store(lamp, Thresholds())
    assert result.healthy_skus == 0
    assert result.signals[0].severity == "critical"
    assert "ДРР —" in build_deterministic_digest(result)


def test_gap_is_not_a_daily_drop() -> None:
    rows, _ = CsvMetricsSource(SAMPLE).load()
    sales = [r for r in rows if r.sku == "SKU-107" and r.date != "2026-12-26"]
    assert not analyze_store(sales, Thresholds()).signals


def test_no_cart_adds_limits_lamp_advice_to_traffic_and_listing() -> None:
    rows, _ = CsvMetricsSource(SAMPLE).load()
    lamp = [replace(r, cart_adds=0) for r in rows if r.sku == "SKU-106"]
    signal = analyze_store(lamp, Thresholds()).signals[0]
    assert "запрос" in signal.action
    assert "запрос" in signal.alternative
    assert "добавлений в корзину 0" in signal.metrics_note


def test_suggestions_change_actions_only(report: AnalysisReport) -> None:
    decisions = {s.sku: "B" for s in reversed(report.signals)}
    model = Mock()
    model.generate.return_value = json.dumps(decisions)
    store = Mock()
    result = MorningDigestService(CsvMetricsSource(SAMPLE), store, Mock(), Thresholds(), model).run(
        dry_run=True
    )
    assert result.summary_mode == "llm_verified"
    assert result.digest_text != build_deterministic_digest(report)
    assert result.report == store.save_run.call_args.args[0]
    assert [s.sku for s in result.report.signals] == [s.sku for s in report.signals]
    for original, chosen in zip(report.signals, result.report.signals, strict=True):
        assert chosen.metrics_note == original.metrics_note
        assert chosen.metrics_note in result.digest_text
        assert chosen.action in result.digest_text
    assert len(result.digest_text) <= 1800


def test_healthy_store_skips_model_call() -> None:
    rows, _ = CsvMetricsSource(SAMPLE).load()
    source, model = Mock(), Mock()
    source.load.return_value = ([r for r in rows if r.sku == "SKU-109"], 0)
    result = MorningDigestService(source, Mock(), Mock(), Thresholds(), model).run(dry_run=True)
    model.generate.assert_not_called()
    assert "Все товары в норме" in result.digest_text
