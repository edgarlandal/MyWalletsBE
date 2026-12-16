from app.modules.finance.domain.entities import Account, Transaction, TransactionKind
from app.modules.finance.infrastructure.models import AccountModel, TransactionModel


class AccountMapper:
    @staticmethod
    def to_entity(model: AccountModel) -> Account:
        return Account(
            id=model.id,
            user_id=model.user_id,
            name=model.name,
            product_type=model.product_type,
            currency=model.currency,
            balance=model.balance,
            annual_rate=model.annual_rate,
            rate_type=model.rate_type,
            is_archived=model.is_archived,
            created_at=model.created_at,
        )

    @staticmethod
    def to_model(entity: Account) -> AccountModel:
        return AccountModel(
            id=entity.id,
            user_id=entity.user_id,
            name=entity.name,
            product_type=entity.product_type,
            currency=entity.currency,
            balance=entity.balance,
            annual_rate=entity.annual_rate,
            rate_type=entity.rate_type,
            is_archived=entity.is_archived,
            created_at=entity.created_at,
        )


class TransactionMapper:
    @staticmethod
    def to_entity(model: TransactionModel) -> Transaction:
        return Transaction(
            id=model.id,
            user_id=model.user_id,
            account_id=model.account_id,
            kind=TransactionKind(model.kind),
            amount=model.amount,
            description=model.description,
            category=model.category,
            effective_date=model.effective_date,
            created_at=model.created_at,
            voided_at=model.voided_at,
        )

    @staticmethod
    def to_model(entity: Transaction) -> TransactionModel:
        return TransactionModel(
            id=entity.id,
            user_id=entity.user_id,
            account_id=entity.account_id,
            kind=str(entity.kind),
            amount=entity.amount,
            description=entity.description,
            category=entity.category,
            effective_date=entity.effective_date,
            created_at=entity.created_at,
            voided_at=entity.voided_at,
        )
