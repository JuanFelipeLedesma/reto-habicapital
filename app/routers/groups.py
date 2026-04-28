from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import Group, User
from app.schemas.expenses import ExpenseCreate, ExpenseOut
from app.schemas.groups import (
    GroupBalance,
    GroupCreate,
    GroupMemberIn,
    GroupOut,
    SettlementPlan,
    SettlementTransfer,
)
from app.schemas.transactions import TransactionOut
from app.services import expenses as expense_service
from app.services import groups as group_service
from app.services import ledger

router = APIRouter(prefix="/groups", tags=["groups"])


@router.post("", response_model=GroupOut, status_code=status.HTTP_201_CREATED)
def create_group(payload: GroupCreate, session: Session = Depends(get_session)) -> GroupOut:
    if session.get(User, payload.created_by) is None:
        raise HTTPException(404, "creador no existe")
    group = Group(
        name=payload.name, description=payload.description, created_by=payload.created_by
    )
    session.add(group)
    session.commit()
    session.refresh(group)
    group_service.add_member(session, group_id=group.id, user_id=payload.created_by)
    session.commit()
    return group


@router.post("/{group_id}/members", status_code=status.HTTP_201_CREATED)
def add_member(
    group_id: int, payload: GroupMemberIn, session: Session = Depends(get_session)
) -> dict:
    try:
        group_service.add_member(session, group_id=group_id, user_id=payload.user_id)
    except group_service.GroupOperationError as exc:
        raise HTTPException(404, str(exc))
    session.commit()
    return {"group_id": group_id, "user_id": payload.user_id}


@router.post(
    "/{group_id}/expenses",
    response_model=ExpenseOut,
    status_code=status.HTTP_201_CREATED,
)
def add_expense(
    group_id: int, payload: ExpenseCreate, session: Session = Depends(get_session)
) -> ExpenseOut:
    try:
        expense = expense_service.add_expense(session, group_id=group_id, payload=payload)
    except expense_service.GroupError as exc:
        session.rollback()
        raise HTTPException(400, str(exc))
    session.commit()
    session.refresh(expense)
    return expense


@router.get("/{group_id}/balances", response_model=list[GroupBalance])
def get_balances(group_id: int, session: Session = Depends(get_session)) -> list[GroupBalance]:
    if session.get(Group, group_id) is None:
        raise HTTPException(404, "grupo no existe")
    return [GroupBalance(**b) for b in expense_service.group_balances(session, group_id)]


@router.get("/{group_id}/settlement-plan", response_model=SettlementPlan)
def get_settlement_plan(group_id: int, session: Session = Depends(get_session)) -> SettlementPlan:
    if session.get(Group, group_id) is None:
        raise HTTPException(404, "grupo no existe")
    plan, total, naive = expense_service.settlement_plan(session, group_id)
    transfers = [
        SettlementTransfer(
            from_user_id=t.from_user_id, to_user_id=t.to_user_id, amount=t.amount
        )
        for t in plan
    ]
    return SettlementPlan(
        group_id=group_id,
        transfers=transfers,
        total_to_settle=total,
        naive_transfer_count=naive,
    )


@router.post("/{group_id}/settle", response_model=list[TransactionOut])
def execute_settlement(
    group_id: int, session: Session = Depends(get_session)
) -> list[TransactionOut]:
    if session.get(Group, group_id) is None:
        raise HTTPException(404, "grupo no existe")
    try:
        txs = group_service.execute_settlement(session, group_id)
    except ledger.InsufficientFunds as exc:
        session.rollback()
        raise HTTPException(
            422,
            f"liquidación abortada — alguien no tiene saldo suficiente: {exc}",
        )
    except (group_service.GroupOperationError, ledger.LedgerError) as exc:
        session.rollback()
        raise HTTPException(400, str(exc))
    session.commit()
    return [TransactionOut.model_validate(tx) for tx in txs]
