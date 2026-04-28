from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class AccountCreate(BaseModel):
    user_id: int
    alias: str = Field(default="Cuenta principal", min_length=1, max_length=80)


class AccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    alias: str
    balance: int
    created_at: datetime


class BalanceOut(BaseModel):
    account_id: int
    balance: int
    currency: str
