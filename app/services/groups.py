"""Group execution: turn a settlement plan into atomic transfers."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Account,
    Group,
    GroupMember,
    KIND_GROUP_SETTLEMENT,
    Transaction,
    User,
)
from app.services import ledger
from app.services.expenses import settlement_plan


class GroupOperationError(Exception):
    pass


def _primary_account(session: Session, user_id: int) -> Account:
    account = session.execute(
        select(Account).where(Account.user_id == user_id).order_by(Account.id)
    ).scalars().first()
    if account is None:
        raise GroupOperationError(
            f"el usuario {user_id} no tiene cuenta — no podemos liquidar"
        )
    return account


def execute_settlement(session: Session, group_id: int) -> list[Transaction]:
    """Resolve the smart plan into actual transfers, all in one DB transaction.

    If any single transfer fails (e.g. someone has insufficient balance), the
    whole settlement rolls back. We never leave a group half-settled — that
    would be the worst possible state to be in.
    """
    group = session.get(Group, group_id)
    if group is None:
        raise GroupOperationError(f"grupo {group_id} no existe")

    plan, _total, _naive = settlement_plan(session, group_id)
    if not plan:
        return []

    user_to_account: dict[int, int] = {}
    member_ids = (
        session.execute(
            select(GroupMember.user_id).where(GroupMember.group_id == group_id)
        )
        .scalars()
        .all()
    )
    for uid in member_ids:
        user_to_account[uid] = _primary_account(session, uid).id

    txs: list[Transaction] = []
    for transfer in plan:
        src = user_to_account.get(transfer.from_user_id)
        dst = user_to_account.get(transfer.to_user_id)
        if src is None or dst is None:
            raise GroupOperationError(
                f"no hay cuentas para liquidar {transfer.from_user_id}->{transfer.to_user_id}"
            )
        tx = ledger.transfer(
            session,
            source_account_id=src,
            dest_account_id=dst,
            amount=transfer.amount,
            description=f"Liquidación grupo {group_id}",
            kind=KIND_GROUP_SETTLEMENT,
            group_id=group_id,
        )
        txs.append(tx)
    return txs


def add_member(session: Session, *, group_id: int, user_id: int) -> GroupMember:
    if session.get(Group, group_id) is None:
        raise GroupOperationError(f"grupo {group_id} no existe")
    if session.get(User, user_id) is None:
        raise GroupOperationError(f"usuario {user_id} no existe")
    existing = session.get(GroupMember, {"group_id": group_id, "user_id": user_id})
    if existing is not None:
        return existing
    member = GroupMember(group_id=group_id, user_id=user_id)
    session.add(member)
    session.flush()
    return member
