from __future__ import annotations

from pathlib import Path

from morning_digest.adapters import (
    CsvMetricsSource,
    OpenAICompatibleSummaryGenerator,
    SqliteDigestStore,
    TelegramNotifier,
)
from morning_digest.application import MorningDigestService
from morning_digest.config import Settings


def build_service(settings: Settings, csv_override: Path | None = None) -> MorningDigestService:
    source = CsvMetricsSource(csv_override or settings.csv_path)
    store = SqliteDigestStore(settings.db_path)
    notifier = TelegramNotifier(
        settings.telegram_bot_token,
        settings.telegram_chat_id,
        proxy_url=settings.telegram_proxy_url,
    )
    summarizer = (
        OpenAICompatibleSummaryGenerator(
            api_key=settings.llm_api_key,
            base_url=settings.llm_base_url,
            model=settings.llm_model,
            prompt_path=settings.prompt_path,
        )
        if settings.llm_api_key
        else None
    )
    return MorningDigestService(
        source=source,
        store=store,
        notifier=notifier,
        thresholds=settings.thresholds,
        summarizer=summarizer,
    )
