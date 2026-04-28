from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ShareInput(BaseModel):
    user_id: int
    value: int = Field(ge=0, description="Monto exacto en EXACT, peso de share en SHARES")


class ExpenseCreate(BaseModel):
    paid_by: int
    amount: int = Field(gt=0)
    description: str = Field(min_length=1, max_length=240)
    split_strategy: Literal["EQUAL", "EXACT", "SHARES"] = "EQUAL"
    participants: list[int] | None = None
    shares: list[ShareInput] | None = None

    @model_validator(mode="after")
    def _validate_strategy(self) -> "ExpenseCreate":
        if self.split_strategy == "EQUAL":
            if not self.participants:
                raise ValueError("EQUAL requiere lista de participants")
        else:
            if not self.shares:
                raise ValueError(f"{self.split_strategy} requiere shares")
            if self.split_strategy == "EXACT":
                total = sum(s.value for s in self.shares)
                if total != self.amount:
                    raise ValueError(
                        f"En EXACT la suma de shares ({total}) debe ser igual al amount ({self.amount})"
                    )
        return self


class ExpenseShareOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: int
    amount_owed: int


class ExpenseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    group_id: int
    paid_by: int
    amount: int
    description: str
    split_strategy: str
    created_at: datetime
    shares: list[ExpenseShareOut]
