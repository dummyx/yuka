from decimal import Decimal

from ledger.models import Transaction


def test_transaction_fields():
    txn = Transaction(id=1, account="cash", amount=Decimal("10.50"), kind="credit")
    assert txn.memo == ""
    assert txn.timestamp.tzinfo is not None
