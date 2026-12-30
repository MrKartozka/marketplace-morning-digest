from __future__ import annotations

from dataclasses import replace

import pytest

from morning_digest.application.formatter import build_deterministic_digest
from morning_digest.application.verifier import apply_choices
from morning_digest.domain.models import AnalysisReport, Signal


def _sample_report() -> AnalysisReport:
    return AnalysisReport(
        period_start="2026-12-25",
        period_end="2026-12-27",
        total_skus=2,
        healthy_skus=1,
        total_revenue_rub=100000.0,
        total_ad_spend_rub=18500.0,
        store_drr_pct=18.5,
        signals=(
            Signal(
                sku="SKU-105",
                name="Коврик для ванной",
                category="Дом",
                severity="critical",
                signal_type="double_alert",
                headline="Двойной риск: высокий ДРР и заканчивается остаток",
                metrics_note="ДРР 22.5% (расход 14 200 ₽), остаток 35 шт (~3.5 дн.)",
                action="Поставить рекламу на паузу и запланировать поставку.",
                priority_score=100,
            ),
        ),
    )


def test_verifier_accepts_action_for_exact_sku() -> None:
    report = _sample_report()
    assert apply_choices('{"SKU-105":"A"}', report) == report
    lamp = replace(report, signals=(replace(report.signals[0], sku="LAMP-01"),))
    assert apply_choices('{"LAMP-01":"A"}', lamp) == lamp


@pytest.mark.parametrize(
    "reply",
    [
        '{"SKU-105":"A","SKU-999":"A"}',
        '{"SKU-105":"A","SKU-105":"B"}',
        '{"SKU-105":"99.9%"}',
        '{"SKU-105":"А"}',  # Cyrillic letter
        '{"SKU-105": ["A"]}',
        '{"SKU-105":"B"}',  # No alternative defined in this fixture
        "{}",
        "[]",
        "   ",
        "x" * 4100,
    ],
)
def test_verifier_rejects_hallucinated_sku_percentage_and_missing_critical(reply: str) -> None:
    with pytest.raises(
        ValueError,
        match=r"duplicate_sku|sku_mismatch|invalid_action|response_too_long|Expecting value",
    ):
        apply_choices(reply, _sample_report())


def test_formatter_handles_all_healthy_and_truncates_huge_signal_lists() -> None:
    healthy_report = AnalysisReport(
        period_start="2026-12-25",
        period_end="2026-12-27",
        total_skus=5,
        healthy_skus=5,
        total_revenue_rub=50000.0,
        total_ad_spend_rub=4000.0,
        store_drr_pct=8.0,
    )
    assert "Все товары в норме" in build_deterministic_digest(healthy_report)

    many_signals = tuple(
        Signal(
            sku=f"SKU-{i:03d}",
            name=f"Очень длинное название товара для проверки обрезки #{i}",
            category="Дом",
            severity="high",
            signal_type="high_drr",
            headline="Пережог рекламного бюджета (ДРР выше порога)",
            metrics_note="ДРР 25.0% (реклама 25 000 ₽ при выручке 100 000 ₽)",
            action="Снизить ставки и почистить нерелевантные запросы.",
            priority_score=80,
        )
        for i in range(1, 35)
    )
    huge_report = AnalysisReport(
        period_start="2026-12-25",
        period_end="2026-12-27",
        total_skus=34,
        healthy_skus=0,
        total_revenue_rub=1000000.0,
        total_ad_spend_rub=250000.0,
        store_drr_pct=25.0,
        signals=many_signals,
        skipped_rows=2,
    )
    rendered = build_deterministic_digest(huge_report)
    assert len(rendered) <= 1800
    assert "…и ещё" in rendered
    assert "пропущено 2" in rendered
