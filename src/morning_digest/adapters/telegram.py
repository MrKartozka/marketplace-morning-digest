from __future__ import annotations

from morning_digest.adapters._http import post_json


class TelegramNotifier:
    def __init__(
        self,
        bot_token: str,
        chat_id: str,
        timeout_sec: float = 15.0,
        proxy_url: str = "",
    ) -> None:
        self._bot_token = bot_token
        self._chat_id = chat_id
        self._timeout_sec = timeout_sec
        self._proxy_url = proxy_url

    def send(self, text: str) -> tuple[bool, str]:
        if not self._bot_token or not self._chat_id:
            return False, "missing_telegram_credentials"

        try:
            data = post_json(
                url=f"https://api.telegram.org/bot{self._bot_token}/sendMessage",
                payload={
                    "chat_id": self._chat_id,
                    "text": text,
                    "disable_web_page_preview": True,
                },
                timeout_sec=self._timeout_sec,
                proxy_url=self._proxy_url or None,
            )
            if data.get("ok"):
                msg_id = data.get("result", {}).get("message_id", "ok")
                return True, f"sent:message_id={msg_id}"
            return False, f"telegram_error:{data.get('description', 'unknown')}"
        except (OSError, ValueError) as exc:
            return False, f"network_error:{type(exc).__name__}"
