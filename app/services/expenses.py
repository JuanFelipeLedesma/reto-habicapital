"""Expense splitting and group balances."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Expense,
    ExpenseShare,
    Group,
    GroupMember,
    SPLIT_EQUAL,
    SPLIT_EXACT,
    SPLIT_SHARES,
    User,
)
from app.money import split_by_shares, split_evenly
from app.schemas.expenses import ExpenseCreate
from app.services.settlement import (
    Transfer,
    compute_net_balances,
    minimize_transfers,
)


class GroupError(Exception):
    pass


def _members(session: Session, group_id: int) -> list[int]:
    rows = session.execute(
        select(GroupMember.user_id).where(GroupMember.group_id == group_id)
    ).scalars().all()
    return list(rows)


def add_expense(session: Session, *, group_id: int, payload: ExpenseCreate) -> Expense:
    group = session.get(Group, group_id)
    if group is None:
        raise GroupError(f"grupo {group_id} no existe")

    members = set(_members(session, group_id))
    if payload.paid_by not in members:
        raise GroupError(f"el pagador {payload.paid_by} no es miembro del grupo {group_id}")

    if payload.split_strategy == SPLIT_EQUAL:
        if not payload.participants:
            raise GroupError("EQUAL requiere participants")
        if not set(payload.participants).issubset(members):
            raise GroupError("hay participants que no son miembros del grupo")
        amounts = split_evenly(payload.amount, len(payload.participants))
        share_pairs = list(zip(payload.participants, amounts))
    elif payload.split_strategy == SPLIT_EXACT:
        assert payload.shares
        if not {s.user_id for s in payload.shares}.issubset(members):
            raise GroupError("hay shares que no son de miembros del grupo")
        share_pairs = [(s.user_id, s.value) for s in payload.shares]
    elif payload.split_strategy == SPLIT_SHARES:
        assert payload.shares
        if not {s.user_id for s in payload.shares}.issubset(members):
            raise GroupError("hay shares que no son de miembros del grupo")
        weights = [s.value for s in payload.shares]
        amounts = split_by_shares(payload.amount, weights)
        share_pairs = [(s.user_id, amt) for s, amt in zip(payload.shares, amounts)]
    else:
        raise GroupError(f"split_strategy desconocido: {payload.split_strategy}")

    if sum(amt for _, amt in share_pairs) != payload.amount:
        raise GroupError(
            "la suma de shares no coincide con el monto del gasto — esto no debería pasar"
        )

    expense = Expense(
        group_id=group_id,
        paid_by=payload.paid_by,
        amount=payload.amount,
        description=payload.description,
        split_strategy=payload.split_strategy,
    )
    session.add(expense)
    session.flush()

    for uid, owed in share_pairs:
        session.add(
            ExpenseShare(expense_id=expense.id, user_id=uid, amount_owed=owed)
        )
    session.flush()
    return expense


def group_balances(session: Session, group_id: int) -> list[dict]:
    members = _members(session, group_id)
    if not members:
        return []

    paid_by: dict[int, int] = {uid: 0 for uid in members}
    owed_by: dict[int, int] = {uid: 0 for uid in members}

    expenses = session.execute(
        select(Expense).where(Expense.group_id == group_id)
    ).scalars().all()
    for exp in expenses:
        paid_by[exp.paid_by] = paid_by.get(exp.paid_by, 0) + exp.amount
        for sh in exp.shares:
            owed_by[sh.user_id] = owed_by.get(sh.user_id, 0) + sh.amount_owed

    names = {
        u.id: u.name
        for u in session.execute(select(User).where(User.id.in_(members))).scalars()
    }

    out = []
    for uid in members:
        out.append(
            {
                "user_id": uid,
                "name": names.get(uid, ""),
                "paid": paid_by.get(uid, 0),
                "owed": owed_by.get(uid, 0),
                "net": paid_by.get(uid, 0) - owed_by.get(uid, 0),
            }
        )
    return out


def settlement_plan(session: Session, group_id: int) -> tuple[list[Transfer], int, int]:
    """Returns (transfers, total_to_settle, naive_count).

    naive_count = number of bank transfers if every expense were settled
    individually (one transfer per debtor per expense), used to show how much
    the smart plan saves.
    """
    balances = group_balances(session, group_id)
    paid_by = {b["user_id"]: b["paid"] for b in balances}
    owed_by = {b["user_id"]: b["owed"] for b in balances}
    net = compute_net_balances(paid_by=paid_by, owed_by=owed_by)
    plan = minimize_transfers(net)
    total_to_settle = sum(amt for amt in net.values() if amt > 0)

    expenses = session.execute(
        select(Expense).where(Expense.group_id == group_id)
    ).scalars().all()
    naive = 0
    for exp in expenses:
        for sh in exp.shares:
            if sh.user_id != exp.paid_by and sh.amount_owed > 0:
                naive += 1

    return plan, total_to_settle, naive
