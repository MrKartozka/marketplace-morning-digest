from __future__ import annotations

from morning_digest.application.formatter import build_deterministic_digest
from morning_digest.application.verifier import verify_summary_facts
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


def test_verifier_accepts_deterministic_digest() -> None:
    report = _sample_report()
    digest = build_deterministic_digest(report)
    ok, errors = verify_summary_facts(digest, report)
    assert ok, f"Unexpected errors: {errors}"


def test_verifier_rejects_hallucinated_sku_percentage_and_missing_critical() -> None:
    report = _sample_report()
    clean = build_deterministic_digest(report)

    ok_sku, err_sku = verify_summary_facts(clean + "\n2. SKU-999 — Выдуманный", report)
    assert not ok_sku
    assert any("invented_skus:SKU-999" in e for e in err_sku)

    ok_pct, err_pct = verify_summary_facts(clean.replace("22.5%", "99.9%"), report)
    assert not ok_pct
    assert any("invented_percentages:99.9" in e for e in err_pct)

    ok_crit, err_crit = verify_summary_facts(clean.replace("SKU-105", "Товар"), report)
    assert not ok_crit
    assert any("missing_critical_skus:SKU-105" in e for e in err_crit)

    ok_empty, err_empty = verify_summary_facts("   ", report)
    assert not ok_empty
    assert err_empty == ["empty_summary"]

    ok_long, err_long = verify_summary_facts(clean + ("\nдетали" * 600), report)
    assert not ok_long
    assert "exceeds_telegram_limit" in err_long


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
    assert len(rendered) <= 3800
    assert "…и ещё" in rendered
    assert "пропущено 2" in rendered
