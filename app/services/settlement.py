"""Debt simplification.

Given a group of friends with a list of expenses (who paid, who owed how much),
we compute a *minimum-transfers* plan to settle everyone up.

Why this matters: in the dinner-party scenario, the naïve approach is N-1
transfers per expense. A roommates' month with 12 expenses across 4 people
becomes 36 transfers. Most of those cancel each other out — A owes B for
groceries, B owes A for the bill. Greedy netting + min-transfers reduces 36
real bank transfers to (in the worst case) N-1 = 3.

The minimum-transactions problem is NP-hard in general (it reduces to
subset-sum), but a greedy "biggest creditor pays biggest debtor" heuristic
gives at most N-1 transfers and matches the optimum on the vast majority of
realistic group-balance shapes — which is the same approach Splitwise uses.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Transfer:
    from_user_id: int
    to_user_id: int
    amount: int


def compute_net_balances(
    *, paid_by: dict[int, int], owed_by: dict[int, int]
) -> dict[int, int]:
    """For each user, net = paid - owed. Sum over all users must be zero."""
    users = set(paid_by) | set(owed_by)
    net = {u: paid_by.get(u, 0) - owed_by.get(u, 0) for u in users}
    if sum(net.values()) != 0:
        raise ValueError(
            f"net balances do not sum to zero: {sum(net.values())}. "
            "This means a peso was created or destroyed somewhere upstream."
        )
    return net


def minimize_transfers(net: dict[int, int]) -> list[Transfer]:
    """Greedy min-transfers settlement."""
    creditors = sorted(
        ((u, amt) for u, amt in net.items() if amt > 0),
        key=lambda p: p[1],
        reverse=True,
    )
    debtors = sorted(
        ((u, -amt) for u, amt in net.items() if amt < 0),
        key=lambda p: p[1],
        reverse=True,
    )

    plan: list[Transfer] = []
    ci, di = 0, 0
    creditors = [list(p) for p in creditors]
    debtors = [list(p) for p in debtors]

    while ci < len(creditors) and di < len(debtors):
        c_user, c_amt = creditors[ci]
        d_user, d_amt = debtors[di]
        amount = min(c_amt, d_amt)
        plan.append(Transfer(from_user_id=d_user, to_user_id=c_user, amount=amount))
        creditors[ci][1] -= amount
        debtors[di][1] -= amount
        if creditors[ci][1] == 0:
            ci += 1
        if debtors[di][1] == 0:
            di += 1

    if any(c[1] != 0 for c in creditors) or any(d[1] != 0 for d in debtors):
        raise ValueError("settlement plan failed conservation check")

    return plan
