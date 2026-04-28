from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_session
from app.models import Account, Transaction, User
from app.schemas.accounts import AccountCreate, AccountOut, BalanceOut
from app.schemas.transactions import TopUpIn, TransactionOut
from app.services import idempotency, ledger

router = APIRouter(prefix="/accounts", tags=["accounts"])


@router.post("", response_model=AccountOut, status_code=status.HTTP_201_CREATED)
def create_account(payload: AccountCreate, session: Session = Depends(get_session)) -> AccountOut:
    if session.get(User, payload.user_id) is None:
        raise HTTPException(404, "usuario no existe")
    account = Account(user_id=payload.user_id, alias=payload.alias)
    session.add(account)
    session.commit()
    session.refresh(account)
    return account


@router.get("/{account_id}", response_model=AccountOut)
def get_account(account_id: int, session: Session = Depends(get_session)) -> AccountOut:
    account = session.get(Account, account_id)
    if account is None:
        raise HTTPException(404, "cuenta no existe")
    return account


@router.get("/{account_id}/balance", response_model=BalanceOut)
def get_balance(account_id: int, session: Session = Depends(get_session)) -> BalanceOut:
    account = session.get(Account, account_id)
    if account is None:
        raise HTTPException(404, "cuenta no existe")
    return BalanceOut(account_id=account.id, balance=account.balance, currency=settings.currency)


@router.get("/{account_id}/transactions", response_model=list[TransactionOut])
def list_transactions(
    account_id: int,
    limit: int = 50,
    session: Session = Depends(get_session),
) -> list[TransactionOut]:
    if session.get(Account, account_id) is None:
        raise HTTPException(404, "cuenta no existe")
    stmt = (
        select(Transaction)
        .where(
            (Transaction.source_account_id == account_id)
            | (Transaction.dest_account_id == account_id)
        )
        .order_by(Transaction.created_at.desc())
        .limit(limit)
    )
    return list(session.execute(stmt).scalars().all())


@router.post(
    "/{account_id}/topup",
    response_model=TransactionOut,
    status_code=status.HTTP_201_CREATED,
)
def topup(
    account_id: int,
    payload: TopUpIn,
    session: Session = Depends(get_session),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> TransactionOut:
    if session.get(Account, account_id) is None:
        raise HTTPException(404, "cuenta no existe")

    endpoint = f"POST /accounts/{account_id}/topup"
    payload_dict = payload.model_dump()

    if idempotency_key:
        try:
            cached = idempotency.get_cached(
                session, key=idempotency_key, endpoint=endpoint, payload=payload_dict
            )
        except idempotency.IdempotencyConflict as exc:
            raise HTTPException(409, str(exc))
        if cached is not None:
            return TransactionOut(**cached.body)

    try:
        tx = ledger.topup(
            session,
            account_id=account_id,
            amount=payload.amount,
            description=payload.description,
            idempotency_key=idempotency_key,
        )
    except ledger.LedgerError as exc:
        session.rollback()
        raise HTTPException(400, str(exc))

    response = TransactionOut.model_validate(tx)
    if idempotency_key:
        idempotency.store(
            session,
            key=idempotency_key,
            endpoint=endpoint,
            payload=payload_dict,
            status_code=201,
            body=response.model_dump(),
        )
    session.commit()
    return response
