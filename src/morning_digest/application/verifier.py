from __future__ import annotations

import re

from morning_digest.domain.models import AnalysisReport

TELEGRAM_SAFE_CHAR_LIMIT = 3800


def _extract_sku_tokens(text: str) -> set[str]:
    return set(re.findall(r"\bSKU-\d+\b", text))


def _extract_pct_tokens(text: str) -> set[str]:
    return {m.replace(",", ".") for m in re.findall(r"\b\d+(?:[.,]\d+)?(?=%)", text)}


def verify_summary_facts(text: str, report: AnalysisReport) -> tuple[bool, list[str]]:
    errors: list[str] = []
    cleaned = text.strip()
    if not cleaned:
        return False, ["empty_summary"]
    if len(cleaned) > TELEGRAM_SAFE_CHAR_LIMIT:
        errors.append("exceeds_telegram_limit")

    allowed_skus = {s.sku for s in report.signals}
    mentioned_skus = _extract_sku_tokens(cleaned)
    invented_skus = mentioned_skus - allowed_skus
    if invented_skus:
        errors.append(f"invented_skus:{','.join(sorted(invented_skus))}")

    critical_skus = {s.sku for s in report.signals if s.severity == "critical"}
    missing_critical = critical_skus - mentioned_skus
    if missing_critical:
        errors.append(f"missing_critical_skus:{','.join(sorted(missing_critical))}")

    allowed_pcts = {f"{report.store_drr_pct:.1f}"}
    for sig in report.signals:
        allowed_pcts.update(_extract_pct_tokens(sig.metrics_note))
    mentioned_pcts = _extract_pct_tokens(cleaned)
    invented_pcts = mentioned_pcts - allowed_pcts
    if invented_pcts:
        errors.append(f"invented_percentages:{','.join(sorted(invented_pcts))}")

    return len(errors) == 0, errors
