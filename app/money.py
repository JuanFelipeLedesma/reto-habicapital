"""Money primitives.

The unit is a whole COP (Colombian peso). Internally we never use floats — every
amount is an `int`. COP has no centavos in everyday commerce; bank transfers and
fintech apps in Colombia all settle on whole pesos. Using integers eliminates
floating-point rounding bugs at the cost of being explicit when we split.
"""
from __future__ import annotations

from typing import Iterable


COP = "COP"


class MoneyError(ValueError):
    pass


def assert_positive(amount: int, label: str = "amount") -> None:
    if not isinstance(amount, int) or isinstance(amount, bool):
        raise MoneyError(f"{label} must be an int")
    if amount <= 0:
        raise MoneyError(f"{label} must be > 0")


def assert_non_negative(amount: int, label: str = "amount") -> None:
    if not isinstance(amount, int) or isinstance(amount, bool):
        raise MoneyError(f"{label} must be an int")
    if amount < 0:
        raise MoneyError(f"{label} must be >= 0")


def split_evenly(total: int, n: int) -> list[int]:
    """Split `total` into `n` integer parts that sum exactly to `total`.

    The remainder (total mod n) is distributed one peso at a time to the first
    entries. This guarantees no peso is created or destroyed during a split.
    """
    if n <= 0:
        raise MoneyError("n must be > 0")
    assert_positive(total, "total")
    base, remainder = divmod(total, n)
    parts = [base + (1 if i < remainder else 0) for i in range(n)]
    if sum(parts) != total:
        raise MoneyError("split_evenly conservation broken")
    return parts


def split_by_shares(total: int, shares: list[int]) -> list[int]:
    """Split `total` proportional to `shares`, with remainder going to the
    largest shares first so the result sums to `total` exactly."""
    if not shares:
        raise MoneyError("shares cannot be empty")
    if any(s < 0 for s in shares):
        raise MoneyError("shares must be non-negative")
    s = sum(shares)
    if s <= 0:
        raise MoneyError("sum of shares must be > 0")
    assert_positive(total, "total")
    raw = [(total * w) // s for w in shares]
    remainder = total - sum(raw)
    order = sorted(range(len(shares)), key=lambda i: shares[i], reverse=True)
    for i in range(remainder):
        raw[order[i % len(order)]] += 1
    if sum(raw) != total:
        raise MoneyError("split_by_shares conservation broken")
    return raw


def assert_sum(parts: Iterable[int], expected: int) -> None:
    s = sum(parts)
    if s != expected:
        raise MoneyError(f"parts sum to {s}, expected {expected}")
