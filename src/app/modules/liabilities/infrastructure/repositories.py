from collections.abc import Collection
from datetime import UTC, date, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.modules.liabilities.domain.entities import DebtData
from app.modules.liabilities.domain.exceptions import LiabilityConflictError
from app.modules.liabilities.infrastructure.mappers import debt_to_data
from app.modules.liabilities.infrastructure.models import DebtAuditRecord, DebtRecord
from app.modules.liabilities.infrastructure.payment_repository import SqlAlchemyPaymentRepository


class SqlAlchemyLiabilityRepository(SqlAlchemyPaymentRepository):
    """Implementación SQLAlchemy de LiabilityRepository; no hace commit."""

    def list_user_ids_with_debts(self) -> list[UUID]:
        return list(self._session.scalars(select(DebtRecord.user_id).distinct()))

    def list_debts(
        self,
        user_id: UUID,
        kinds: Collection[str] | None,
        status: str | None,
        limit: int,
        offset: int,
    ) -> tuple[list[DebtData], int]:
        query = select(DebtRecord).where(DebtRecord.user_id == user_id)
        if kinds:
            query = query.where(DebtRecord.kind.in_(list(kinds)))
        if status:
            query = query.where(DebtRecord.status == status)
        total = self._session.scalar(select(func.count()).select_from(query.subquery())) or 0
        records = self._session.scalars(
            query.order_by(DebtRecord.created_at.desc()).limit(limit).offset(offset)
        )
        return [self._debt_data(record) for record in records], total

    def get_debt(self, user_id: UUID, debt_id: UUID, lock: bool = False) -> DebtData | None:
        query = select(DebtRecord).where(DebtRecord.user_id == user_id, DebtRecord.id == debt_id)
        if lock:
            query = query.with_for_update()
        record = self._session.scalar(query)
        return self._debt_data(record) if record else None

    def create_debt(
        self,
        user_id: UUID,
        values: dict[str, object],
        today: date,
        idempotency_key: str,
        idempotency_signature: str,
    ) -> DebtData:
        existing = self._replayed_debt(user_id, idempotency_key, idempotency_signature)
        if existing:
            return existing
        record = DebtRecord(
            user_id=user_id,
            idempotency_key=idempotency_key,
            idempotency_signature=idempotency_signature,
            initial_credit_balance=values.get("credit_balance", 0),
            **values,
        )
        try:
            with self._session.begin_nested():
                self._session.add(record)
        except IntegrityError:
            # Otra solicitud simultánea con la misma clave ganó: se devuelve su deuda.
            existing = self._replayed_debt(user_id, idempotency_key, idempotency_signature)
            if existing is None:
                raise
            return existing
        if record.statement_day and record.due_day:
            self._ensure_cycle(record, today)
        self._session.add(
            DebtAuditRecord(
                user_id=user_id,
                debt_id=record.id,
                entity_type="debt",
                entity_id=record.id,
                action="created",
                details={"name": record.name, "kind": record.kind},
            )
        )
        self._session.flush()
        self._session.refresh(record)
        return self._debt_data(record)

    def _replayed_debt(self, user_id: UUID, key: str, signature: str) -> DebtData | None:
        existing = self._session.scalar(
            select(DebtRecord).where(
                DebtRecord.user_id == user_id, DebtRecord.idempotency_key == key
            )
        )
        if existing is None:
            return None
        if existing.idempotency_signature != signature:
            raise LiabilityConflictError("La clave de idempotencia ya se usó con otros datos")
        return self._debt_data(existing)

    def update_debt(
        self, user_id: UUID, debt_id: UUID, values: dict[str, object]
    ) -> DebtData | None:
        record = self._session.scalar(
            select(DebtRecord)
            .where(DebtRecord.user_id == user_id, DebtRecord.id == debt_id)
            .with_for_update()
        )
        if record is None:
            return None
        before = {key: str(getattr(record, key)) for key in values}
        for key, value in values.items():
            setattr(record, key, value)
        record.last_manually_updated_at = datetime.now(UTC)
        record.version += 1
        self._session.add(
            DebtAuditRecord(
                user_id=user_id,
                debt_id=record.id,
                entity_type="debt",
                entity_id=record.id,
                action="updated",
                details={key: f"{before[key]} -> {value}" for key, value in values.items()},
            )
        )
        self._session.flush()
        self._session.refresh(record)
        return self._debt_data(record)

    def archive_debt(self, user_id: UUID, debt_id: UUID) -> bool:
        record = self._session.scalar(
            select(DebtRecord)
            .where(DebtRecord.user_id == user_id, DebtRecord.id == debt_id)
            .with_for_update()
        )
        if record is None:
            return False
        record.status = "archived"
        record.version += 1
        self._session.add(
            DebtAuditRecord(
                user_id=user_id,
                debt_id=record.id,
                entity_type="debt",
                entity_id=record.id,
                action="archived",
                details={},
            )
        )
        self._session.flush()
        return True

    @staticmethod
    def _debt_data(record: DebtRecord) -> DebtData:
        return debt_to_data(record)
