"""Приведение значений, приходящих из ответов API маркетплейсов."""

from decimal import Decimal, InvalidOperation


def as_decimal(value) -> Decimal | None:
    """Преобразует API/БД-значение в `Decimal`; `value`; возвращает `Decimal | None`."""
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value).replace(",", "."))
    except (InvalidOperation, TypeError, ValueError):
        return None


def to_float(value) -> float:
    """Преобразует значение в `float`; `value`; возвращает `float`; ошибка -> `0.0`."""
    try:
        return float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return 0.0
