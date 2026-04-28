from app.services.settlement import (
    Transfer,
    compute_net_balances,
    minimize_transfers,
)


def _total(transfers: list[Transfer]) -> int:
    return sum(t.amount for t in transfers)


def test_dinner_party_one_payer():
    paid = {1: 120_000, 2: 0, 3: 0, 4: 0}
    owed = {1: 30_000, 2: 30_000, 3: 30_000, 4: 30_000}
    net = compute_net_balances(paid_by=paid, owed_by=owed)
    plan = minimize_transfers(net)
    assert len(plan) == 3
    assert _total(plan) == 90_000


def test_simplification_cancels_round_trips():
    paid = {1: 100, 2: 100}
    owed = {1: 100, 2: 100}
    net = compute_net_balances(paid_by=paid, owed_by=owed)
    plan = minimize_transfers(net)
    assert plan == []


def test_three_way_chain_collapses():
    paid = {1: 300, 2: 0, 3: 0}
    owed = {1: 100, 2: 100, 3: 100}
    plan = minimize_transfers(compute_net_balances(paid_by=paid, owed_by=owed))
    assert len(plan) == 2
    assert _total(plan) == 200


def test_roommates_month():
    paid = {1: 1_500_000, 2: 800_000, 3: 200_000, 4: 0}
    owed = {1: 625_000, 2: 625_000, 3: 625_000, 4: 625_000}
    net = compute_net_balances(paid_by=paid, owed_by=owed)
    plan = minimize_transfers(net)
    assert sum(net.values()) == 0
    assert len(plan) <= 3


def test_rejects_unbalanced_input():
    import pytest
    with pytest.raises(ValueError):
        compute_net_balances(paid_by={1: 100}, owed_by={1: 50})
