from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from morning_digest.bootstrap import build_service
from morning_digest.config import Settings


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="morning-digest",
        description="Утренняя сводка по магазину на маркетплейсе (CSV -> анализ -> Telegram -> SQLite).",
    )
    parser.add_argument(
        "--csv",
        type=Path,
        default=None,
        help="Путь к CSV-файлу с метриками товаров.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Сформировать сводку и сохранить прогон в SQLite без отправки в Telegram.",
    )
    parser.add_argument(
        "--offline", action="store_true", help="Без сетевых запросов к модели и Telegram."
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = Settings.from_env()
    if args.offline:
        settings = replace(settings, llm_api_key="")
    service = build_service(settings, csv_override=args.csv)
    result = service.run(dry_run=args.dry_run or args.offline)

    if not result.delivered:
        print(f"[warn] Telegram delivery skipped/failed: {result.delivery_status}", file=sys.stderr)

    print(result.digest_text)
    print("\n---")
    print(
        f"run_id={result.run_id} | mode={result.summary_mode} | "
        f"delivery={result.delivery_status} | db={settings.db_path.name}"
    )
    return 0 if result.delivered else 2


if __name__ == "__main__":
    raise SystemExit(main())
