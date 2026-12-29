from __future__ import annotations

from morning_digest.application.service import MorningDigestService
from morning_digest.domain.models import AnalysisReport, DailyMetric, Thresholds


class FakeMetricsSource:
    def __init__(self, rows: list[DailyMetric], skipped: int = 0) -> None:
        self._rows = rows
        self._skipped = skipped

    def load(self) -> tuple[list[DailyMetric], int]:
        return self._rows, self._skipped


class FakeDigestStore:
    def __init__(self) -> None:
        self.saved: list[tuple[AnalysisReport, str, str, str]] = []

    def save_run(
        self,
        report: AnalysisReport,
        summary_mode: str,
        delivery_status: str,
        digest_text: str,
    ) -> int:
        self.saved.append((report, summary_mode, delivery_status, digest_text))
        return len(self.saved)


class FakeNotifier:
    def __init__(self) -> None:
        self.sent_texts: list[str] = []

    def send(self, text: str) -> tuple[bool, str]:
        self.sent_texts.append(text)
        return True, "sent:message_id=42"


class StubSummarizer:
    def __init__(self, response: str | None = None, exc: Exception | None = None) -> None:
        self._response = response
        self._exc = exc

    def generate(self, report: AnalysisReport) -> str:
        if self._exc is not None:
            raise self._exc
        return self._response or ""


def _sample_rows() -> list[DailyMetric]:
    return [
        DailyMetric(
            date="2026-12-27",
            sku="SKU-105",
            name="Коврик",
            category="Дом",
            orders=10,
            revenue_rub=10000.0,
            ad_spend_rub=2500.0,
            stock_units=30,
            views=500,
            cart_adds=30,
        )
    ]


def test_service_dry_run_skips_notifier_and_persists_deterministic_digest() -> None:
    store = FakeDigestStore()
    notifier = FakeNotifier()
    service = MorningDigestService(
        source=FakeMetricsSource(_sample_rows()),
        store=store,
        notifier=notifier,
        thresholds=Thresholds(),
    )

    result = service.run(dry_run=True)

    assert result.run_id == 1
    assert result.summary_mode == "deterministic"
    assert result.delivery_status == "dry_run"
    assert result.delivered is True
    assert notifier.sent_texts == []
    assert len(store.saved) == 1


def test_service_uses_verified_llm_output_when_facts_match() -> None:
    store = FakeDigestStore()
    notifier = FakeNotifier()
    valid_llm = (
        "Утренняя сводка | ДРР 25.0%\n"
        "1. 🔴 SKU-105 — Коврик\n"
        "   Факт: ДРР 25.0%, остаток 30 шт (~3.0 дн.).\n"
        "   Действие: Поставить рекламу на паузу и запланировать поставку."
    )
    service = MorningDigestService(
        source=FakeMetricsSource(_sample_rows()),
        store=store,
        notifier=notifier,
        thresholds=Thresholds(),
        summarizer=StubSummarizer(response=valid_llm),
    )

    result = service.run(dry_run=False)

    assert result.summary_mode == "llm_verified"
    assert result.digest_text == valid_llm
    assert result.delivered is True
    assert notifier.sent_texts == [valid_llm]


def test_service_falls_back_when_llm_hallucinates() -> None:
    store = FakeDigestStore()
    notifier = FakeNotifier()
    service = MorningDigestService(
        source=FakeMetricsSource(_sample_rows()),
        store=store,
        notifier=notifier,
        thresholds=Thresholds(),
        summarizer=StubSummarizer(response="Сводка: SKU-999 горит на 88.8%!"),
    )

    result = service.run(dry_run=False)

    assert result.summary_mode.startswith("deterministic_fallback:guard_rejected:")
    assert result.delivered is True
    assert "SKU-105" in result.digest_text
    assert len(notifier.sent_texts) == 1


def test_service_falls_back_when_llm_raises_network_error() -> None:
    store = FakeDigestStore()
    notifier = FakeNotifier()
    service = MorningDigestService(
        source=FakeMetricsSource(_sample_rows()),
        store=store,
        notifier=notifier,
        thresholds=Thresholds(),
        summarizer=StubSummarizer(exc=TimeoutError("upstream timeout")),
    )

    result = service.run(dry_run=True)

    assert result.summary_mode == "deterministic_fallback:llm_error:TimeoutError"
    assert "SKU-105" in result.digest_text
