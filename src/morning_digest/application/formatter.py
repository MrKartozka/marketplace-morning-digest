from __future__ import annotations

from morning_digest.domain.amounts import format_rub
from morning_digest.domain.models import AnalysisReport, Severity

__all__ = ["DIGEST_LIMIT", "SEVERITY_BADGE", "build_deterministic_digest", "format_rub"]

DIGEST_LIMIT = 1800
SEVERITY_BADGE: dict[Severity, str] = {"critical": "🔴", "high": "🟠", "medium": "🟡"}


def build_deterministic_digest(report: AnalysisReport) -> str:
    drr = f"{report.store_drr_pct:.1f}%" if report.store_drr_pct is not None else "—"
    urgent = sum(s.severity == "critical" for s in report.signals)
    parts = [
        f"Утренняя сводка · {report.period_start} — {report.period_end}\n"
        f"Выручка {format_rub(report.total_revenue_rub)} · Реклама {format_rub(report.total_ad_spend_rub)} · ДРР {drr}\n"
        f"Требуют внимания {len(report.signals)} из {report.total_skus} · Срочно {urgent} · В норме {report.healthy_skus}"
    ]
    if report.skipped_rows:
        parts.append(f"⚠️ В расчёте пропущено {report.skipped_rows} строк CSV. Проверьте выгрузку.")
    if not report.signals:
        parts.append(
            "По доступным данным отклонений нет."
            if report.skipped_rows
            else "🟢 Все товары в норме."
        )

    for index, signal in enumerate(report.signals):
        block = (
            f"{SEVERITY_BADGE[signal.severity]} {signal.name} · {signal.sku}\n"
            f"{signal.headline} · {signal.metrics_note}\n→ {signal.action}"
        )
        if len("\n\n".join([*parts, block])) > DIGEST_LIMIT - 70:
            parts.append(f"…и ещё {len(report.signals) - index} сигналов в журнале SQLite.")
            break
        parts.append(block)
    return "\n\n".join(parts)
