from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from morning_digest.cli import main
from morning_digest.config import Settings

SAMPLE_CSV = Path(__file__).resolve().parents[2] / "data" / "marketplace_metrics.csv"


def test_offline_never_calls_model_or_telegram(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    custom = replace(
        Settings.from_env(project_root=tmp_path), csv_path=SAMPLE_CSV, llm_api_key="test-key"
    )
    monkeypatch.setattr(Settings, "from_env", classmethod(lambda cls: custom))
    monkeypatch.setattr(
        "morning_digest.adapters.llm_client.post_json",
        lambda **_kwargs: pytest.fail("unexpected model request"),
    )
    monkeypatch.setattr(
        "morning_digest.adapters.telegram.post_json",
        lambda **_kwargs: pytest.fail("unexpected Telegram request"),
    )
    assert main(["--offline"]) == 0
    assert "mode=deterministic | delivery=dry_run" in capsys.readouterr().out


def test_cli_dry_run_succeeds_and_writes_sqlite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "cli.db"
    base = Settings.from_env()
    custom = Settings(
        csv_path=SAMPLE_CSV,
        db_path=db_path,
        prompt_path=base.prompt_path,
        telegram_bot_token="",
        telegram_chat_id="",
        llm_api_key="",
        llm_base_url=base.llm_base_url,
        llm_model=base.llm_model,
        thresholds=base.thresholds,
    )
    monkeypatch.setattr(Settings, "from_env", classmethod(lambda cls: custom))

    code = main(["--dry-run"])
    out = capsys.readouterr().out

    assert code == 0
    assert db_path.exists()
    assert "SKU-105" in out
    assert "delivery=dry_run" in out


def test_cli_without_telegram_creds_returns_nonzero_and_persists_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "cli_fail.db"
    base = Settings.from_env()
    custom = Settings(
        csv_path=SAMPLE_CSV,
        db_path=db_path,
        prompt_path=base.prompt_path,
        telegram_bot_token="",
        telegram_chat_id="",
        llm_api_key="",
        llm_base_url=base.llm_base_url,
        llm_model=base.llm_model,
        thresholds=base.thresholds,
    )
    monkeypatch.setattr(Settings, "from_env", classmethod(lambda cls: custom))

    code = main([])
    captured = capsys.readouterr()

    assert code == 2
    assert "missing_telegram_credentials" in captured.err
    assert "delivery=missing_telegram_credentials" in captured.out
