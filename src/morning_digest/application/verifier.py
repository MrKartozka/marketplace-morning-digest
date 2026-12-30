from __future__ import annotations

import json
from dataclasses import replace

from morning_digest.domain.models import AnalysisReport


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate_sku")
    return result


def apply_choices(text: str, report: AnalysisReport) -> AnalysisReport:
    """Only allow an action choice per known SKU. Never render generated text."""
    if len(text) > 4096:
        raise ValueError("response_too_long")
    choices = json.loads(text, object_pairs_hook=_unique_pairs)
    expected = {s.sku for s in report.signals}
    if not isinstance(choices, dict) or set(choices) != expected:
        raise ValueError("sku_mismatch")

    selected = []
    for signal in report.signals:
        choice = choices[signal.sku]
        if choice not in ("A", "B") or (choice == "B" and not signal.alternative):
            raise ValueError("invalid_action")
        action = signal.action if choice == "A" else signal.alternative
        selected.append(replace(signal, action=action))
    return replace(report, signals=tuple(selected))
