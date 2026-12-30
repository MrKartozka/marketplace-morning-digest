from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlsplit

from morning_digest.adapters._http import post_json
from morning_digest.domain.models import AnalysisReport


class OpenAICompatibleSummaryGenerator:
    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        prompt_path: Path,
        timeout_sec: float = 20.0,
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._prompt_path = prompt_path
        self._timeout_sec = timeout_sec

    def generate(self, report: AnalysisReport) -> str:
        url = urlsplit(self._base_url)
        if url.scheme != "https" and url.hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError("Remote model requires HTTPS")
        system, user = self._prompt_path.read_text(encoding="utf-8").split("## User Prompt")
        signals = {
            s.sku: {"факт": s.metrics_note, "динамика": s.funnel, "A": s.action, "B": s.alternative}
            for s in report.signals
        }
        schema = {
            "type": "object",
            "properties": {sku: {"type": "string", "enum": ["A", "B"]} for sku in signals},
            "required": list(signals),
            "additionalProperties": False,
        }
        data = post_json(
            url=f"{self._base_url}/chat/completions",
            payload={
                "model": self._model,
                "temperature": 0,
                "messages": [
                    {"role": "system", "content": system.removeprefix("## System Prompt").strip()},
                    {
                        "role": "user",
                        "content": user.strip().replace(
                            "{signals}", json.dumps(signals, ensure_ascii=False)
                        ),
                    },
                ],
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {"name": "actions", "strict": True, "schema": schema},
                },
            },
            headers={"Authorization": f"Bearer {self._api_key}"},
            timeout_sec=self._timeout_sec,
        )
        return str(data["choices"][0]["message"]["content"]).strip()
