from __future__ import annotations

import json
import re
from dataclasses import asdict
from pathlib import Path

from morning_digest.adapters._http import post_json
from morning_digest.domain.models import AnalysisReport

DEFAULT_SYSTEM_PROMPT = (
    "<task>\n"
    "Сформируй короткую утреннюю сводку для менеджера магазина на маркетплейсе на русском языке для Telegram.\n"
    "</task>\n\n"
    "<constraints>\n"
    "- Используй только числа, артикулы (SKU) и факты из блока <input_json>. Ничего не выдумывай.\n"
    "- Включай только проблемные сигналы по приоритету; товары в норме не перечисляй.\n"
    "- Сохраняй каждый критичный SKU без пропусков. Длина сообщения — до 1800 символов.\n"
    "</constraints>\n\n"
    "<output_format>\n"
    "Краткая шапка с выручкой и ДРР, затем список сигналов: факт (1 строка) и действие (1 шаг).\n"
    "</output_format>"
)


class OpenAICompatibleSummaryGenerator:
    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        prompt_path: Path | None = None,
        timeout_sec: float = 20.0,
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._system_prompt = _load_system_prompt(prompt_path)
        self._timeout_sec = timeout_sec

    def generate(self, report: AnalysisReport) -> str:
        payload = {
            "period": f"{report.period_start}..{report.period_end}",
            "store_revenue_rub": report.total_revenue_rub,
            "store_ad_spend_rub": report.total_ad_spend_rub,
            "store_drr_pct": report.store_drr_pct,
            "total_skus": report.total_skus,
            "healthy_skus": report.healthy_skus,
            "signals": [asdict(s) for s in report.signals],
        }
        payload_json = json.dumps(payload, ensure_ascii=False)
        data = post_json(
            url=f"{self._base_url}/chat/completions",
            payload={
                "model": self._model,
                "temperature": 0.1,
                "messages": [
                    {"role": "system", "content": self._system_prompt},
                    {
                        "role": "user",
                        "content": (
                            "Собери утреннюю сводку для Telegram строго по данным ниже:\n"
                            f"<input_json>\n{payload_json}\n</input_json>"
                        ),
                    },
                ],
            },
            headers={"Authorization": f"Bearer {self._api_key}"},
            timeout_sec=self._timeout_sec,
        )
        return str(data["choices"][0]["message"]["content"]).strip()


def _load_system_prompt(prompt_path: Path | None) -> str:
    if prompt_path is None or not prompt_path.exists():
        return DEFAULT_SYSTEM_PROMPT
    content = prompt_path.read_text(encoding="utf-8")
    match = re.search(r"## System Prompt\s*```text\s*(.*?)\s*```", content, flags=re.DOTALL)
    return match.group(1).strip() if match else DEFAULT_SYSTEM_PROMPT
