from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import Account
from app.schemas.transactions import TransactionOut, TransferIn
from app.services import idempotency, ledger

router = APIRouter(prefix="/transfers", tags=["transfers"])


@router.post("", response_model=TransactionOut, status_code=status.HTTP_201_CREATED)
def transfer(
    payload: TransferIn,
    session: Session = Depends(get_session),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> TransactionOut:
    if session.get(Account, payload.source_account_id) is None:
        raise HTTPException(404, "cuenta de origen no existe")
    if session.get(Account, payload.dest_account_id) is None:
        raise HTTPException(404, "cuenta de destino no existe")

    endpoint = "POST /transfers"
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

    description = payload.description
    if payload.tag:
        description = f"[{payload.tag}] {description or ''}".strip()

    try:
        tx = ledger.transfer(
            session,
            source_account_id=payload.source_account_id,
            dest_account_id=payload.dest_account_id,
            amount=payload.amount,
            description=description,
            idempotency_key=idempotency_key,
        )
    except ledger.InsufficientFunds as exc:
        session.rollback()
        raise HTTPException(422, str(exc))
    except ledger.SameAccountTransfer as exc:
        session.rollback()
        raise HTTPException(400, str(exc))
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
