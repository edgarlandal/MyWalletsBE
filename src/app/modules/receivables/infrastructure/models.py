from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.infrastructure.base_model import Base


def _now() -> datetime:
    return datetime.now(UTC)


class ReceivableModel(Base):
    __tablename__ = "receivables"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_receivables_amount"),
        CheckConstraint("paid_amount >= 0 AND paid_amount <= amount", name="ck_receivables_paid"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    debtor: Mapped[str] = mapped_column(String(120))
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    paid_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
