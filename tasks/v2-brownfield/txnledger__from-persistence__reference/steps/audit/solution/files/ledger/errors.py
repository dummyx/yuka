"""Exception hierarchy for the ledger package."""


class LedgerError(Exception):
    """Base class for all ledger errors."""


class InsufficientFunds(LedgerError):
    """A debit would make an account balance negative."""


class CurrencyMismatch(LedgerError):
    """An operation used a currency different from the account's currency."""


class UnknownRate(LedgerError):
    """No exchange rate is known between two currencies."""


class LedgerFormatError(LedgerError):
    """A saved ledger file is malformed or has an unsupported version."""


class VoidError(LedgerError):
    """A transaction cannot be voided: it already is, or it is itself a reversal."""


class AccountClosed(LedgerError):
    """An entry was to be recorded on a closed account, or the account is closed already."""
