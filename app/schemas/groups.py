from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class GroupCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=400)
    created_by: int


class GroupOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    created_by: int
    created_at: datetime


class GroupMemberIn(BaseModel):
    user_id: int


class GroupBalance(BaseModel):
    user_id: int
    name: str
    paid: int
    owed: int
    net: int


class SettlementTransfer(BaseModel):
    from_user_id: int
    to_user_id: int
    amount: int


class SettlementPlan(BaseModel):
    group_id: int
    transfers: list[SettlementTransfer]
    total_to_settle: int
    naive_transfer_count: int


class SettlementExecuteIn(BaseModel):
    pass
