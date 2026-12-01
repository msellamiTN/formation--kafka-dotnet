from pydantic import BaseModel


class Transaction(BaseModel):
    """Transaction bancaire publiée dans le topic `transactions` (format snake_case ksqlDB)."""

    transaction_id: str = ""
    account_id: str = ""
    amount: float = 0.0
    transaction_time: int = 0
    type: str = ""  # DEBIT | CREDIT
    merchant: str = ""
    country: str = ""
    is_online: bool = False


class VerifiedTransaction(BaseModel):
    """Ligne du stream `verified_transactions` (push query) — miroir du DTO .NET."""

    transaction_id: str | None = None
    account_id: str | None = None
    amount: float | None = None
    is_fraud: bool | None = None
    risk_score: float | None = None


class FraudAlert(BaseModel):
    """Ligne du stream `fraud_alerts` (push query) — miroir du DTO .NET."""

    transaction_id: str | None = None
    account_id: str | None = None
    reason: str | None = None
    risk_score: float | None = None


class AccountBalance(BaseModel):
    """Résultat de la pull query sur la table `account_balances`."""

    account_id: str = ""
    balance: float = 0.0
    transaction_count: int = 0
