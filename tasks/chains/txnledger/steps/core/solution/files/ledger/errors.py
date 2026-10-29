"""Exception hierarchy for the ledger package."""


class LedgerError(Exception):
    """Base class for all ledger errors."""


class InsufficientFunds(LedgerError):
    """A debit would make an account balance negative."""
