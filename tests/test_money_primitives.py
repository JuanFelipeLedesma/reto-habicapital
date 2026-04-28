import pytest

from app.money import MoneyError, split_by_shares, split_evenly


def test_split_evenly_no_remainder():
    assert split_evenly(300, 3) == [100, 100, 100]


def test_split_evenly_with_remainder_distributes_pesos():
    parts = split_evenly(100, 3)
    assert sum(parts) == 100
    assert parts.count(34) == 1
    assert parts.count(33) == 2


def test_split_evenly_one_peso_three_people():
    parts = split_evenly(1, 3)
    assert sum(parts) == 1
    assert parts == [1, 0, 0]


def test_split_evenly_rejects_non_positive():
    with pytest.raises(MoneyError):
        split_evenly(0, 3)
    with pytest.raises(MoneyError):
        split_evenly(-1, 3)


def test_split_by_shares_proportional():
    parts = split_by_shares(1000, [1, 1, 2])
    assert sum(parts) == 1000
    assert parts == [250, 250, 500]


def test_split_by_shares_with_remainder():
    parts = split_by_shares(100, [1, 1, 1])
    assert sum(parts) == 100


def test_split_by_shares_rejects_zero_total_weight():
    with pytest.raises(MoneyError):
        split_by_shares(100, [0, 0])
