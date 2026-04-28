from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


KIND_TOPUP = "TOPUP"
KIND_TRANSFER = "TRANSFER"
KIND_GROUP_SETTLEMENT = "GROUP_SETTLEMENT"

STATUS_COMPLETED = "COMPLETED"
STATUS_FAILED = "FAILED"


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_tx_amount_positive"),
        CheckConstraint(
            "(kind = 'TOPUP' AND source_account_id IS NULL AND dest_account_id IS NOT NULL) "
            "OR (kind != 'TOPUP' AND source_account_id IS NOT NULL AND dest_account_id IS NOT NULL)",
            name="ck_tx_endpoints_match_kind",
        ),
        Index("ix_tx_source", "source_account_id", "created_at"),
        Index("ix_tx_dest", "dest_account_id", "created_at"),
        Index("ix_tx_group", "group_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String, nullable=False)
    source_account_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("accounts.id"), nullable=True
    )
    dest_account_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("accounts.id"), nullable=False
    )
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, default=STATUS_COMPLETED)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    context_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    group_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("groups.id"), nullable=True
    )
    expense_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("expenses.id"), nullable=True
    )
    idempotency_key: Mapped[str | None] = mapped_column(String, unique=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )
