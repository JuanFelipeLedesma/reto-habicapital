from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class TopUpIn(BaseModel):
    amount: int = Field(gt=0, description="Monto en COP, entero positivo")
    description: str | None = Field(default=None, max_length=240)


class TransferIn(BaseModel):
    source_account_id: int
    dest_account_id: int
    amount: int = Field(gt=0, description="Monto en COP, entero positivo")
    description: str | None = Field(default=None, max_length=240)
    tag: str | None = Field(default=None, max_length=40)


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    source_account_id: int | None
    dest_account_id: int
    amount: int
    status: str
    description: str | None
    group_id: int | None
    expense_id: int | None
    created_at: datetime
