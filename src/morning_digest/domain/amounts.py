from collections.abc import Iterable
from decimal import Decimal


def total_kopecks(amounts: Iterable[float]) -> int:
    """Round the period total once, before computing ratios in integer kopecks."""
    return round(sum((Decimal(str(amount)) for amount in amounts), Decimal(0)) * 100)


def format_rub(amount: float) -> str:
    places = 0 if amount == int(amount) else 2
    return f"{amount:,.{places}f} ₽".replace(",", " ")
