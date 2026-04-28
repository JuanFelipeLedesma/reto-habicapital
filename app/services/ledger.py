"""Money operations.

Everything here must be atomic and conserve pesos. The DB enforces non-negative
balances with a CHECK constraint as a last-resort guarantee — even if this code
has a bug, the DB will refuse to write a negative balance and the transaction
rolls back.
"""
from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    Account,
    KIND_GROUP_SETTLEMENT,
    KIND_TOPUP,
    KIND_TRANSFER,
    STATUS_COMPLETED,
    Transaction,
)
from app.money import assert_positive


class LedgerError(Exception):
    pass


class InsufficientFunds(LedgerError):
    pass


class AccountNotFound(LedgerError):
    pass


class SameAccountTransfer(LedgerError):
    pass


def _lock_account(session: Session, account_id: int) -> Account:
    stmt = select(Account).where(Account.id == account_id).with_for_update()
    account = session.execute(stmt).scalar_one_or_none()
    if account is None:
        raise AccountNotFound(f"account {account_id} not found")
    return account


def topup(
    session: Session,
    *,
    account_id: int,
    amount: int,
    description: str | None = None,
    idempotency_key: str | None = None,
) -> Transaction:
    assert_positive(amount, "amount")

    account = _lock_account(session, account_id)

    new_balance = account.balance + amount
    result = session.execute(
        update(Account)
        .where(Account.id == account.id, Account.version == account.version)
        .values(balance=new_balance, version=account.version + 1)
    )
    if result.rowcount != 1:
        raise LedgerError("optimistic lock failed on topup")

    tx = Transaction(
        kind=KIND_TOPUP,
        source_account_id=None,
        dest_account_id=account.id,
        amount=amount,
        status=STATUS_COMPLETED,
        description=description,
        idempotency_key=idempotency_key,
    )
    session.add(tx)
    try:
        session.flush()
    except IntegrityError as exc:
        raise LedgerError(f"integrity error on topup: {exc}") from exc
    return tx


def transfer(
    session: Session,
    *,
    source_account_id: int,
    dest_account_id: int,
    amount: int,
    description: str | None = None,
    idempotency_key: str | None = None,
    kind: str = KIND_TRANSFER,
    group_id: int | None = None,
    expense_id: int | None = None,
) -> Transaction:
    assert_positive(amount, "amount")
    if source_account_id == dest_account_id:
        raise SameAccountTransfer("origen y destino son la misma cuenta")
    if kind not in (KIND_TRANSFER, KIND_GROUP_SETTLEMENT):
        raise LedgerError(f"unsupported kind: {kind}")

    # Lock both rows in a deterministic order to avoid deadlocks.
    first_id, second_id = sorted([source_account_id, dest_account_id])
    a = _lock_account(session, first_id)
    b = _lock_account(session, second_id)
    source = a if a.id == source_account_id else b
    dest = a if a.id == dest_account_id else b

    if source.balance < amount:
        raise InsufficientFunds(
            f"saldo insuficiente: cuenta {source.id} tiene {source.balance}, requiere {amount}"
        )

    src_result = session.execute(
        update(Account)
        .where(Account.id == source.id, Account.version == source.version)
        .values(balance=source.balance - amount, version=source.version + 1)
    )
    dst_result = session.execute(
        update(Account)
        .where(Account.id == dest.id, Account.version == dest.version)
        .values(balance=dest.balance + amount, version=dest.version + 1)
    )
    if src_result.rowcount != 1 or dst_result.rowcount != 1:
        raise LedgerError("optimistic lock failed on transfer")

    tx = Transaction(
        kind=kind,
        source_account_id=source.id,
        dest_account_id=dest.id,
        amount=amount,
        status=STATUS_COMPLETED,
        description=description,
        idempotency_key=idempotency_key,
        group_id=group_id,
        expense_id=expense_id,
    )
    session.add(tx)
    try:
        session.flush()
    except IntegrityError as exc:
        raise LedgerError(f"integrity error on transfer: {exc}") from exc
    return tx


def total_balance(session: Session) -> int:
    """Sum of all account balances. Used by tests to assert conservation."""
    balances = session.execute(select(Account.balance)).scalars().all()
    return sum(balances)
