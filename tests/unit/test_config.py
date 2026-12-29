from __future__ import annotations

from pathlib import Path

import pytest

from morning_digest.config import Settings
from morning_digest.domain.models import Thresholds


def test_thresholds_reject_invalid_invariants() -> None:
    with pytest.raises(ValueError, match="drr_pct"):
        Thresholds(drr_pct=0.0)
    with pytest.raises(ValueError, match="Stock day thresholds"):
        Thresholds(critical_stock_days=0.0)
    with pytest.raises(ValueError, match="smaller than low_stock_days"):
        Thresholds(low_stock_days=3.0, critical_stock_days=3.0)
    with pytest.raises(ValueError, match="sales_drop_pct"):
        Thresholds(sales_drop_pct=150.0)


def test_settings_from_env_reads_dotenv_without_overriding_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / ".env").write_text(
        "# comment\n"
        "TELEGRAM_BOT_TOKEN=from_dotenv\n"
        "TELEGRAM_CHAT_ID='12345'\n"
        "DRR_THRESHOLD_PCT=18.5\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "from_os_env")
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    monkeypatch.delenv("DRR_THRESHOLD_PCT", raising=False)

    settings = Settings.from_env(project_root=tmp_path)

    assert settings.telegram_bot_token == "from_os_env"
    assert settings.telegram_chat_id == "12345"
    assert settings.thresholds.drr_pct == 18.5
    assert settings.csv_path == tmp_path / "data" / "marketplace_metrics.csv"
