from __future__ import annotations

from typing import Protocol

from morning_digest.domain.models import AnalysisReport, DailyMetric


class MetricsSource(Protocol):
    def load(self) -> tuple[list[DailyMetric], int]: ...


class DigestStore(Protocol):
    def save_run(
        self,
        report: AnalysisReport,
        summary_mode: str,
        delivery_status: str,
        digest_text: str,
    ) -> int: ...


class SummaryGenerator(Protocol):
    def generate(self, report: AnalysisReport) -> str: ...


class Notifier(Protocol):
    def send(self, text: str) -> tuple[bool, str]: ...
