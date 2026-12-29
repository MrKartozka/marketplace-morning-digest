from __future__ import annotations

from morning_digest.domain.models import AnalysisReport, Severity

TELEGRAM_SAFE_CHAR_LIMIT = 3800

SEVERITY_BADGE: dict[Severity, str] = {
    "critical": "🔴",
    "high": "🟠",
    "medium": "🟡",
}


def format_rub(amount: float) -> str:
    return f"{round(amount):,} ₽".replace(",", " ")


def build_deterministic_digest(report: AnalysisReport) -> str:
    header = [
        f"Утренняя сводка магазина ({report.period_start} — {report.period_end})",
        (
            f"Выручка: {format_rub(report.total_revenue_rub)} | "
            f"Реклама: {format_rub(report.total_ad_spend_rub)} (ДРР {report.store_drr_pct:.1f}%)"
        ),
        f"Сигналов: {len(report.signals)} из {report.total_skus} SKU (🟢 {report.healthy_skus} в норме)",
    ]

    if not report.signals:
        return "\n".join(
            [*header, "", "🟢 Все товары в норме. Критичных отклонений за период нет."]
        )

    blocks: list[str] = ["\n".join(header)]
    omitted = 0
    for idx, sig in enumerate(report.signals, start=1):
        badge = SEVERITY_BADGE.get(sig.severity, "•")
        block = "\n".join(
            [
                f"{idx}. {badge} {sig.sku} — {sig.name}",
                f"   Факт: {sig.headline}. {sig.metrics_note}.",
                f"   Действие: {sig.action}",
            ]
        )
        candidate = "\n\n".join([*blocks, block])
        if len(candidate) > TELEGRAM_SAFE_CHAR_LIMIT - 80:
            omitted = len(report.signals) - idx + 1
            break
        blocks.append(block)

    if omitted > 0:
        blocks.append(f"…и ещё {omitted} сигналов (см. полный журнал в SQLite).")

    if report.skipped_rows > 0:
        blocks.append(
            f"Примечание: пропущено {report.skipped_rows} некорректных/дублирующих строк CSV."
        )

    return "\n\n".join(blocks).strip()
