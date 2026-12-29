from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from morning_digest.domain.models import Thresholds


@dataclass(frozen=True, slots=True)
class Settings:
    csv_path: Path
    db_path: Path
    prompt_path: Path
    telegram_bot_token: str
    telegram_chat_id: str
    llm_api_key: str
    llm_base_url: str
    llm_model: str
    thresholds: Thresholds
    telegram_proxy_url: str = ""

    @classmethod
    def from_env(cls, project_root: Path | None = None) -> Settings:
        root = project_root or Path(__file__).resolve().parents[2]
        _load_dotenv(root / ".env")
        return cls(
            csv_path=root / "data" / "marketplace_metrics.csv",
            db_path=root / "data" / "digests.db",
            prompt_path=root / "prompts" / "morning_digest_prompt.md",
            telegram_bot_token=os.environ.get("TELEGRAM_BOT_TOKEN", "").strip(),
            telegram_chat_id=os.environ.get("TELEGRAM_CHAT_ID", "").strip(),
            telegram_proxy_url=os.environ.get("TELEGRAM_PROXY_URL", "").strip(),
            llm_api_key=os.environ.get("LLM_API_KEY", "").strip(),
            llm_base_url=os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1")
            .strip()
            .rstrip("/"),
            llm_model=os.environ.get("LLM_MODEL", "gpt-4o-mini").strip(),
            thresholds=Thresholds(
                drr_pct=float(os.environ.get("DRR_THRESHOLD_PCT", "15.0")),
                low_stock_days=float(os.environ.get("LOW_STOCK_DAYS", "7.0")),
                critical_stock_days=float(os.environ.get("CRITICAL_STOCK_DAYS", "3.0")),
                sales_drop_pct=float(os.environ.get("SALES_DROP_THRESHOLD_PCT", "40.0")),
            ),
        )


def _load_dotenv(env_path: Path) -> None:
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value
