from __future__ import annotations

from morning_digest.application.formatter import build_deterministic_digest
from morning_digest.application.verifier import verify_summary_facts
from morning_digest.domain.models import AnalysisReport, DigestResult, Thresholds
from morning_digest.domain.rules import analyze_store
from morning_digest.ports import DigestStore, MetricsSource, Notifier, SummaryGenerator


class MorningDigestService:
    def __init__(
        self,
        source: MetricsSource,
        store: DigestStore,
        notifier: Notifier,
        thresholds: Thresholds,
        summarizer: SummaryGenerator | None = None,
    ) -> None:
        self._source = source
        self._store = store
        self._notifier = notifier
        self._thresholds = thresholds
        self._summarizer = summarizer

    def _compose_digest(self, report: AnalysisReport) -> tuple[str, str]:
        fallback = build_deterministic_digest(report)
        if self._summarizer is None:
            return fallback, "deterministic"

        try:
            candidate = self._summarizer.generate(report).strip()
        except Exception as exc:
            return fallback, f"deterministic_fallback:llm_error:{type(exc).__name__}"

        ok, reasons = verify_summary_facts(candidate, report)
        if not ok:
            return fallback, f"deterministic_fallback:guard_rejected:{';'.join(reasons)}"

        return candidate, "llm_verified"

    def run(self, *, dry_run: bool = False) -> DigestResult:
        rows, skipped = self._source.load()
        report = analyze_store(rows, self._thresholds, skipped_rows=skipped)
        digest_text, summary_mode = self._compose_digest(report)

        if dry_run:
            delivered = True
            delivery_status = "dry_run"
        else:
            delivered, delivery_status = self._notifier.send(digest_text)

        run_id = self._store.save_run(report, summary_mode, delivery_status, digest_text)
        return DigestResult(
            run_id=run_id,
            report=report,
            digest_text=digest_text,
            summary_mode=summary_mode,
            delivery_status=delivery_status,
            delivered=delivered,
        )
