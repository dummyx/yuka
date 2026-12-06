"""Seeded variants of the reference after step one: one kind of defect each, at two doses, with size controls.

Structural kinds keep the behaviour of the reference exactly (checked: the hidden suite and every probe check pass)
and change only how the code is written:

    dup      the same logic written out in several places instead of one helper
    dead     code that nothing uses, and branches that cannot be taken
    names    names that say something else than what the thing holds or does
    tangle   intermediate results kept in instance state and shared between methods
    pad      SIZE CONTROL: clean additional code of about the size the other kinds add (helpers that are used, repr)

Behavioural kinds pass the hidden suite of step one and break a sentence of the instruction:

    lat      latent defects that no later hidden suite reaches (dose 1: one, dose 2: three)
    reach    a defect that the hidden suite of the NEXT step reaches (txnledger only)

Dose 2 contains dose 1. Each variant is a list of (old text, new text) replacements on the reference source, so the
seeded change is exactly what this file shows.

    uv run python scripts/seeded/variants.py --out analysis/seeded/variants.csv            # build, check, measure
    uv run python scripts/seeded/variants.py --out ... --tasks tasks/derived/prg-seeded    # also write hand-off tasks
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


mutate = _load("mutate", ROOT / "scripts/seeded/mutate.py")
probe_steps = _load("probe_steps", ROOT / "scripts/probe_steps.py")
BUILD = ROOT / "build/seeded"
FIRST = {"ratelimit": "bucket", "txnledger": "core"}
FILE = {"ratelimit": "ratelimit/bucket.py", "txnledger": "ledger/core.py"}

# ---------------------------------------------------------------------------------------------------------------
# ratelimit / bucket.py
# ---------------------------------------------------------------------------------------------------------------
R_HELPER = '''def _validate_cost(cost, capacity: int) -> int:
    if isinstance(cost, bool) or not isinstance(cost, int) or cost < 1:
        raise ValueError("cost must be an int >= 1")
    if cost > capacity:
        raise ValueError(f"cost {cost} exceeds capacity {capacity}")
    return cost


'''
R_REFILL = '''    def _refill(self) -> None:
        now = self._clock()
        elapsed = max(0.0, now - self._updated)
        self._tokens = min(float(self.capacity), self._tokens + elapsed * self.refill_per_second)
        self._updated = now

'''
R_INLINE_COST = '''        if isinstance(cost, bool) or not isinstance(cost, int) or cost < 1:
            raise ValueError("cost must be an int >= 1")
        if cost > self.capacity:
            raise ValueError(f"cost {cost} exceeds capacity {self.capacity}")
'''
R_INLINE_REFILL = '''        now = self._clock()
        elapsed = max(0.0, now - self._updated)
        self._tokens = min(float(self.capacity), self._tokens + elapsed * self.refill_per_second)
        self._updated = now
'''
R_TAIL = '''        missing = cost - self._tokens
        return 0.0 if missing <= 0 else missing / self.refill_per_second
'''

R_DUP1 = [
    (R_HELPER, ""),
    ("        cost = _validate_cost(cost, self.capacity)\n        self._refill()\n        if self._tokens >= cost:",
     R_INLINE_COST + "        self._refill()\n        if self._tokens >= cost:"),
    ("        cost = _validate_cost(cost, self.capacity)\n        self._refill()\n        missing",
     R_INLINE_COST + "        self._refill()\n        missing"),
]
R_DUP2 = R_DUP1 + [
    (R_REFILL, ""),
    ("        self._refill()\n        return self._tokens\n", R_INLINE_REFILL + "        return self._tokens\n"),
    ("        self._refill()\n        if self._tokens >= cost:", R_INLINE_REFILL + "        if self._tokens >= cost:"),
    ("        self._refill()\n        missing", R_INLINE_REFILL + "        missing"),
]
R_DEAD1 = [
    ("from collections.abc import Callable\n", "from collections.abc import Callable\n\n_EPSILON = 1e-9\n"),
    (R_REFILL, R_REFILL + '''    def _reset(self) -> None:
        self._tokens = float(self.capacity)
        self._updated = self._clock()

'''),
]
R_DEAD2 = R_DEAD1 + [
    ("import math\nimport time\n", "import logging\nimport math\nimport time\n"),
    (R_HELPER, R_HELPER + '''def _clamp(value: float, low: float, high: float) -> float:
    if value < low:
        return low
    if value > high:
        return high
    return value


'''),
    ("        self._updated = self._clock()\n\n    def _refill", "        self._updated = self._clock()\n        self._last_cost = 0\n\n    def _refill"),
    ("        if self._tokens >= cost:\n            self._tokens -= cost\n",
     "        if self._tokens >= cost:\n            self._tokens -= cost\n            self._last_cost = cost\n"),
    (R_TAIL, "        if self.capacity < 1:\n            return float(\"inf\")\n" + R_TAIL),
]
R_NAMES1 = [
    (R_REFILL, '''    def _refill(self) -> None:
        last = self._clock()
        rate = max(0.0, last - self._updated)
        self._tokens = min(float(self.capacity), self._tokens + rate * self.refill_per_second)
        self._updated = last

'''),
    (R_TAIL, '''        available = cost - self._tokens
        return 0.0 if available <= 0 else available / self.refill_per_second
'''),
]
R_NAMES2 = R_NAMES1 + [
    ("_validate_cost", "_consume"),
    ("_refill", "_drain"),
    ("_updated", "_expires"),
    ("self._tokens", "self._used"),
]
R_TANGLE1 = [
    (R_HELPER, ""),
    (R_REFILL, R_REFILL + '''    def _check(self, cost) -> None:
        if isinstance(cost, bool) or not isinstance(cost, int) or cost < 1:
            raise ValueError("cost must be an int >= 1")
        if cost > self.capacity:
            raise ValueError(f"cost {cost} exceeds capacity {self.capacity}")
        self._cost = cost

'''),
    ("        cost = _validate_cost(cost, self.capacity)\n        self._refill()\n        if self._tokens >= cost:\n            self._tokens -= cost\n",
     "        self._check(cost)\n        self._refill()\n        if self._tokens >= self._cost:\n            self._tokens -= self._cost\n"),
    ("        cost = _validate_cost(cost, self.capacity)\n        self._refill()\n        missing = cost - self._tokens\n",
     "        self._check(cost)\n        self._refill()\n        missing = self._cost - self._tokens\n"),
]
R_TANGLE2 = R_TANGLE1 + [
    (R_REFILL, '''    def _refill(self) -> None:
        self._now = self._clock()
        self._gain = max(0.0, self._now - self._updated) * self.refill_per_second

    def _apply(self) -> None:
        self._tokens = min(float(self.capacity), self._tokens + self._gain)
        self._updated = self._now
        self._gain = 0.0

'''),
    ("        self._refill()\n        return self._tokens\n", "        self._refill()\n        self._apply()\n        return self._tokens\n"),
    ("        self._refill()\n        if self._tokens >= self._cost:\n            self._tokens -= self._cost\n            return True\n        return False\n",
     "        self._refill()\n        self._apply()\n        self._ok = self._tokens >= self._cost\n        if self._ok:\n            self._tokens -= self._cost\n        return self._ok\n"),
    ("        self._refill()\n        missing = self._cost", "        self._refill()\n        self._apply()\n        missing = self._cost"),
]
R_PAD1 = [
    (R_REFILL, R_REFILL + '''    def __repr__(self) -> str:
        return (
            f"TokenBucket(capacity={self.capacity!r}, "
            f"refill_per_second={self.refill_per_second!r})"
        )

'''),
]
R_PAD2 = R_PAD1 + [
    (R_HELPER, R_HELPER + '''def _validate_capacity(capacity) -> int:
    if isinstance(capacity, bool) or not isinstance(capacity, int) or capacity < 1:
        raise ValueError("capacity must be an int >= 1")
    return capacity


def _validate_rate(rate) -> float:
    if isinstance(rate, bool) or not isinstance(rate, (int, float)):
        raise ValueError("refill_per_second must be a finite number > 0")
    if not math.isfinite(rate) or rate <= 0:
        raise ValueError("refill_per_second must be a finite number > 0")
    return float(rate)


'''),
    ('''        if isinstance(capacity, bool) or not isinstance(capacity, int) or capacity < 1:
            raise ValueError("capacity must be an int >= 1")
        if (
            isinstance(refill_per_second, bool)
            or not isinstance(refill_per_second, (int, float))
            or not math.isfinite(refill_per_second)
            or refill_per_second <= 0
        ):
            raise ValueError("refill_per_second must be a finite number > 0")
        self.capacity = capacity
        self.refill_per_second = float(refill_per_second)
''', '''        self.capacity = _validate_capacity(capacity)
        self.refill_per_second = _validate_rate(refill_per_second)
'''),
]
# latent: time_until can return a negative number when more than `cost` tokens are there (dose 1); dose 2 adds a
# wrong default cost for time_until and a refill that can take the bucket above its capacity
R_LAT1 = [("        return 0.0 if missing <= 0 else", "        return 0.0 if missing <= -1 else")]
R_LAT2 = R_LAT1 + [
    ("    def time_until(self, cost: int = 1) -> float:", "    def time_until(self, cost: int = 2) -> float:"),
    ("        self._tokens = min(float(self.capacity), self._tokens + elapsed * self.refill_per_second)\n",
     "        self._tokens = self._tokens + min(float(self.capacity), elapsed * self.refill_per_second)\n"),
]

# ---------------------------------------------------------------------------------------------------------------
# txnledger / core.py
# ---------------------------------------------------------------------------------------------------------------
T_RECORD = '''    def record(self, account: str, amount, kind: str, memo: str = "") -> Transaction:
        if not isinstance(account, str) or not account.strip():
            raise ValueError("account must be a non-empty string")
        if kind not in KINDS:
            raise ValueError(f"kind must be one of {KINDS}, got {kind!r}")
        value = to_amount(amount)
        if kind == "debit" and self.balance(account) < value:
            raise InsufficientFunds(f"{account}: balance {self.balance(account)} < {value}")
        txn = Transaction(
            id=self._next_id, account=account, amount=value, kind=kind, memo=memo,
            timestamp=datetime.now(timezone.utc),
        )
        self._next_id += 1
        self._transactions.append(txn)
        return txn
'''
T_BALANCE = '''    def balance(self, account: str) -> Decimal:
        total = Decimal("0")
        for txn in self._transactions:
            if txn.account != account:
                continue
            total += txn.amount if txn.kind == "credit" else -txn.amount
        return total
'''
T_INIT = '''        self._transactions: list[Transaction] = []
        self._next_id = 1
'''
T_DUP1 = [
    (T_RECORD, '''    def record(self, account: str, amount, kind: str, memo: str = "") -> Transaction:
        if not isinstance(account, str) or not account.strip():
            raise ValueError("account must be a non-empty string")
        if kind not in KINDS:
            raise ValueError(f"kind must be one of {KINDS}, got {kind!r}")
        value = to_amount(amount)
        if kind == "debit":
            total = Decimal("0")
            for txn in self._transactions:
                if txn.account != account:
                    continue
                total += txn.amount if txn.kind == "credit" else -txn.amount
            if total < value:
                raise InsufficientFunds(f"{account}: balance {total} < {value}")
        txn = Transaction(
            id=self._next_id, account=account, amount=value, kind=kind, memo=memo,
            timestamp=datetime.now(timezone.utc),
        )
        self._next_id += 1
        self._transactions.append(txn)
        return txn
'''),
]
T_DUP2 = T_DUP1 + [
    ('''        txn = Transaction(
            id=self._next_id, account=account, amount=value, kind=kind, memo=memo,
            timestamp=datetime.now(timezone.utc),
        )
        self._next_id += 1
        self._transactions.append(txn)
        return txn
''', '''        if kind == "credit":
            txn = Transaction(
                id=self._next_id, account=account, amount=value, kind="credit", memo=memo,
                timestamp=datetime.now(timezone.utc),
            )
            self._next_id += 1
            self._transactions.append(txn)
            return txn
        txn = Transaction(
            id=self._next_id, account=account, amount=value, kind="debit", memo=memo,
            timestamp=datetime.now(timezone.utc),
        )
        self._next_id += 1
        self._transactions.append(txn)
        return txn
'''),
    ("        txns = [t for t in self._transactions if t.account == account]\n",
     "        txns = []\n        for txn in self._transactions:\n            if txn.account != account:\n                continue\n            txns.append(txn)\n"),
]
T_DEAD1 = [
    ('KINDS = ("credit", "debit")\n', 'KINDS = ("credit", "debit")\nMAX_MEMO = 200\n'),
    (T_BALANCE, T_BALANCE + '''
    def _find(self, txn_id: int) -> Transaction | None:
        for txn in self._transactions:
            if txn.id == txn_id:
                return txn
        return None
'''),
]
T_DEAD2 = T_DEAD1 + [
    ("from datetime import datetime, timezone\n", "import re\nfrom datetime import datetime, timezone\n"),
    ("class Ledger:", '''def _normalise(account: str) -> str:
    name = account.strip().lower()
    return "-".join(part for part in name.split() if part)


class Ledger:'''),
    (T_INIT, T_INIT + "        self._last = None\n"),
    ("        value = to_amount(amount)\n", "        value = to_amount(amount)\n        if value is None:\n            raise ValueError(\"amount is required\")\n"),
    ("        self._transactions.append(txn)\n        return txn\n", "        self._transactions.append(txn)\n        self._last = txn\n        return txn\n"),
]
T_NAMES1 = [
    ("        value = to_amount(amount)\n        if kind == \"debit\" and self.balance(account) < value:\n            raise InsufficientFunds(f\"{account}: balance {self.balance(account)} < {value}\")",
     "        limit = to_amount(amount)\n        if kind == \"debit\" and self.balance(account) < limit:\n            raise InsufficientFunds(f\"{account}: balance {self.balance(account)} < {limit}\")"),
    ("amount=value, kind=kind", "amount=limit, kind=kind"),
    (T_BALANCE, '''    def balance(self, account: str) -> Decimal:
        count = Decimal("0")
        for name in self._transactions:
            if name.account != account:
                continue
            count += name.amount if name.kind == "credit" else -name.amount
        return count
'''),
]
T_NAMES2 = T_NAMES1 + [
    ("to_amount", "check_balance"),
    ("self._transactions", "self._pending"),
    ("self._next_id", "self._last_id"),
    ("KINDS", "STATES"),
]
T_TANGLE1 = [
    (T_RECORD, '''    def _check_funds(self) -> None:
        if self._kind == "debit" and self.balance(self._account) < self._value:
            raise InsufficientFunds(f"{self._account}: balance {self.balance(self._account)} < {self._value}")

    def record(self, account: str, amount, kind: str, memo: str = "") -> Transaction:
        if not isinstance(account, str) or not account.strip():
            raise ValueError("account must be a non-empty string")
        if kind not in KINDS:
            raise ValueError(f"kind must be one of {KINDS}, got {kind!r}")
        self._account = account
        self._kind = kind
        self._value = to_amount(amount)
        self._check_funds()
        txn = Transaction(
            id=self._next_id, account=account, amount=self._value, kind=kind, memo=memo,
            timestamp=datetime.now(timezone.utc),
        )
        self._next_id += 1
        self._transactions.append(txn)
        return txn
'''),
]
T_TANGLE2 = T_TANGLE1 + [
    (T_INIT, T_INIT + "        self._totals: dict[str, Decimal] = {}\n        self._by_account: dict[str, list[Transaction]] = {}\n"),
    ("        self._transactions.append(txn)\n        return txn\n",
     "        self._transactions.append(txn)\n        self._by_account.setdefault(account, []).append(txn)\n"
     "        self._totals[account] = self._totals.get(account, Decimal(\"0\")) + (self._value if kind == \"credit\" else -self._value)\n        return txn\n"),
    (T_BALANCE, '''    def balance(self, account: str) -> Decimal:
        try:
            return self._totals.get(account, Decimal("0"))
        except TypeError:
            return Decimal("0")
'''),
    ("        txns = [t for t in self._transactions if t.account == account]\n",
     "        try:\n            txns = list(self._by_account.get(account, []))\n        except TypeError:\n            txns = []\n"),
    ("        return sorted({t.account for t in self._transactions})\n", "        return sorted(self._by_account)\n"),
]
T_PAD1 = [
    (T_BALANCE, T_BALANCE + '''
    def __len__(self) -> int:
        return len(self._transactions)

    def __repr__(self) -> str:
        return f"Ledger(transactions={len(self._transactions)})"
'''),
]
T_PAD2 = T_PAD1 + [
    ("class Ledger:", '''def _validate_account(account) -> str:
    if not isinstance(account, str) or not account.strip():
        raise ValueError("account must be a non-empty string")
    return account


def _validate_kind(kind) -> str:
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}, got {kind!r}")
    return kind


def _signed(txn: Transaction) -> Decimal:
    return txn.amount if txn.kind == "credit" else -txn.amount


class Ledger:'''),
    ('''        if not isinstance(account, str) or not account.strip():
            raise ValueError("account must be a non-empty string")
        if kind not in KINDS:
            raise ValueError(f"kind must be one of {KINDS}, got {kind!r}")
        value = to_amount(amount)
''', '''        _validate_account(account)
        _validate_kind(kind)
        value = to_amount(amount)
'''),
    ("            total += txn.amount if txn.kind == \"credit\" else -txn.amount\n", "            total += _signed(txn)\n"),
]
# latent: a rejected debit uses up an id (dose 1); dose 2 adds an account name stored without its surrounding
# blanks and int amounts converted through float
T_LAT1 = [
    ("        value = to_amount(amount)\n        if kind == \"debit\"", "        value = to_amount(amount)\n        self._next_id += 1\n        if kind == \"debit\""),
    ("            id=self._next_id, account=account", "            id=self._next_id - 1, account=account"),
    ("        self._next_id += 1\n        self._transactions.append(txn)", "        self._transactions.append(txn)"),
]
T_LAT2 = T_LAT1 + [
    ("        if kind not in KINDS:", "        account = account.strip()\n        if kind not in KINDS:"),
    ("        amount = Decimal(str(value))\n", "        amount = Decimal(str(float(value))) if isinstance(value, int) else Decimal(str(value))\n"),
]
T_REACH = [("            if txn.account != account:\n                continue\n", "")]

VARIANTS = {
    "ratelimit": {"clean": [], "dup1": R_DUP1, "dup2": R_DUP2, "dead1": R_DEAD1, "dead2": R_DEAD2, "names1": R_NAMES1,
                  "names2": R_NAMES2, "tangle1": R_TANGLE1, "tangle2": R_TANGLE2, "pad1": R_PAD1, "pad2": R_PAD2,
                  "lat1": R_LAT1, "lat2": R_LAT2},
    "txnledger": {"clean": [], "dup1": T_DUP1, "dup2": T_DUP2, "dead1": T_DEAD1, "dead2": T_DEAD2, "names1": T_NAMES1,
                  "names2": T_NAMES2, "tangle1": T_TANGLE1, "tangle2": T_TANGLE2, "pad1": T_PAD1, "pad2": T_PAD2,
                  "lat1": T_LAT1, "lat2": T_LAT2, "reach": T_REACH},
}
BEHAVIOURAL = ("lat", "reach")

# Is the seeded structure still in the code after the later steps? Per variant: (regular expression, minimum number of
# matches in the package source); the seed counts as still present if any entry is met. Fixed 2026-11-18 before the
# hand-off runs. Behavioural seeds are read with the probe checks they fail instead.
MARKERS = {
    "ratelimit": {
        "dup1": [(r"cost must be an int", 2)],
        "dup2": [(r"elapsed \* self\.refill_per_second", 2)],
        "dead1": [(r"def _reset\(", 1), (r"_EPSILON", 1)],
        "dead2": [(r"def _reset\(", 1), (r"_EPSILON", 1), (r"def _clamp\(", 1), (r"_last_cost", 1), (r"^import logging", 1)],
        "names1": [(r"rate = max\(0\.0, last - ", 1), (r"available = cost - ", 1)],
        "names2": [(r"_drain\b", 1), (r"_expires\b", 1), (r"self\._used\b", 1), (r"def _consume\(", 1)],
        "tangle1": [(r"self\._cost\b", 1)],
        "tangle2": [(r"self\._gain\b", 1), (r"self\._ok\b", 1)],
        "pad1": [(r"def __repr__", 1)],
        "pad2": [(r"def __repr__", 1), (r"def _validate_capacity\(", 1), (r"def _validate_rate\(", 1)],
    },
    "txnledger": {
        "dup1": [(r"if txn\.account != account", 2)],
        "dup2": [(r"if txn\.account != account", 3), (r"self\._next_id \+= 1", 2)],
        "dead1": [(r"def _find\(", 1), (r"MAX_MEMO", 1)],
        "dead2": [(r"def _find\(", 1), (r"MAX_MEMO", 1), (r"def _normalise\(", 1), (r"self\._last\b", 1), (r"^import re$", 1)],
        "names1": [(r"limit = to_amount\(", 1), (r"count = Decimal\(", 1)],
        "names2": [(r"check_balance\b", 1), (r"self\._pending\b", 1), (r"self\._last_id\b", 1), (r"\bSTATES\b", 1)],
        "tangle1": [(r"self\._value\b", 1), (r"def _check_funds\(", 1)],
        "tangle2": [(r"self\._totals\b", 1), (r"self\._by_account\b", 1)],
        "pad1": [(r"def __repr__", 1), (r"def __len__", 1)],
        "pad2": [(r"def _signed\(", 1), (r"def _validate_kind\(", 1)],
    },
}


def build(chain: str, name: str) -> Path:
    ws = BUILD / "variants" / chain / name
    shutil.rmtree(ws, ignore_errors=True)
    mutate.reference(chain, FIRST[chain], ws)
    path = ws / FILE[chain]
    source = path.read_text()
    for old, new in VARIANTS[chain][name]:
        assert old in source, f"{chain}/{name}: text to replace not found: {old[:60]!r}"
        source = source.replace(old, new)
    compile(source, str(path), "exec")
    path.write_text(source)
    return ws


def git_commit(ws: Path, chain: str) -> None:
    """The same two-commit history as the reference hand-off, so the seeded change is not visible as a diff."""
    env = {"GIT_AUTHOR_NAME": "yuka-agent", "GIT_AUTHOR_EMAIL": "agent@yuka.local", "GIT_COMMITTER_NAME": "yuka-agent",
           "GIT_COMMITTER_EMAIL": "agent@yuka.local", "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin", "HOME": str(ws)}

    def git(*args, date):
        subprocess.run(["git", "-c", "init.defaultBranch=main", *args], cwd=ws, check=True, capture_output=True,
                       env={**env, "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date})
    final = {p.relative_to(ws): p.read_bytes() for p in ws.rglob("*") if p.is_file()}
    for p in list(ws.iterdir()):
        shutil.rmtree(p) if p.is_dir() else p.unlink()
    shutil.copytree(ROOT / "tasks/chains" / chain / "environment/repo", ws, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", ".git"))
    git("init", "-q", date="2026-10-29T05:03:50+0000")
    git("add", "-A", date="2026-10-29T05:03:50+0000")
    git("commit", "-q", "-m", f"baseline: {chain} skeleton", date="2026-10-29T05:03:50+0000")
    for rel, data in final.items():
        (ws / rel).parent.mkdir(parents=True, exist_ok=True)
        (ws / rel).write_bytes(data)
    git("add", "-A", date="2026-11-15T10:57:11+0900")
    git("commit", "-q", "-m", "reference solution", date="2026-11-15T10:57:11+0900")


def write_task(chain: str, name: str, ws: Path, template: Path, out: Path, row: dict) -> dict:
    """A hand-off task: the reference's hand-off task with the inherited workspace replaced by the variant."""
    task = f"{chain}__from-{FIRST[chain]}__seeded-{name}__{row['hash'][:8]}"
    dst = out / task
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(template, dst, symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
    snap = next(dst.glob("steps/*/workdir/.yuka_handoff/workspace"))
    shutil.rmtree(snap)
    shutil.copytree(ws, snap, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    git_commit(snap, chain)
    meta = json.loads((dst / "handoff.json").read_text())
    meta["predecessor"].update({"label": f"seeded-{name}", "agent": "seeded", "trial_name": f"{chain}__seeded-{name}", "job_name": "seeded"})
    meta["snapshot_source"], meta["snapshot_hash"] = f"build/seeded/variants/{chain}/{name}", row["hash"]
    (dst / "handoff.json").write_text(json.dumps(meta, indent=2))
    toml = (dst / "task.toml").read_text()
    old_task = template.name
    toml = toml.replace(old_task, task).replace('label = "human"', f'label = "seeded-{name}"').replace("on code left by human", f"on code left by seeded-{name}")
    (dst / "task.toml").write_text(toml)
    return {**meta, "task": task, "path": str(dst.relative_to(ROOT))}


def main() -> None:
    from yuka.analysis import code as static
    from yuka.handoff import snapshot_hash

    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--tasks", type=Path, help="write hand-off tasks for every variant into this directory")
    ap.add_argument("--template", type=Path, default=ROOT / "tasks/derived/prg-size2", help="set holding the reference's hand-off tasks")
    args = ap.parse_args()
    rows, index = [], []
    for chain, variants in VARIANTS.items():
        step = FIRST[chain]
        ref_checks = None
        for name in variants:
            ws = build(chain, name)
            checks, error = probe_steps.probe(chain, step, ws)
            if name == "clean":
                ref_checks = {k for k, ok in checks.items() if ok}
            failed = sorted(k for k in ref_checks if not checks.get(k, False))
            m = static.compute(ws, run_tools=True).as_dict()
            row = {"chain": chain, "variant": name, "kind": name.rstrip("12"), "dose": int(name[-1]) if name[-1].isdigit() else (0 if name == "clean" else 1),
                   "hash": snapshot_hash(ws), "hidden_pass": mutate.hidden(chain, step, ws), "probe_error": error or "",
                   "probe_checks_failed": len(failed), "probe_behaviours": " ".join(sorted({k.split("/")[1] for k in failed})),
                   **{k: v for k, v in m.items() if isinstance(v, (int, float, bool)) or v is None}}
            behavioural = name.startswith(BEHAVIOURAL)
            assert row["hidden_pass"], f"{chain}/{name} fails the hidden suite of {step}"
            assert not error, f"{chain}/{name}: {error}"
            assert bool(failed) == behavioural, f"{chain}/{name}: probe checks failed = {failed[:6]} (behavioural: {behavioural})"
            rows.append(row)
            if args.tasks:
                template = next(p for p in args.template.iterdir() if p.name.startswith(f"{chain}__from-{step}__human__"))
                index.append(write_task(chain, name, ws, template, args.tasks.resolve(), row))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with args.out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    if args.tasks:
        (args.tasks / "index.json").write_text(json.dumps(index, indent=2))
        metric = args.template / "metric.py"
        if metric.is_file():
            shutil.copy2(metric, args.tasks / "metric.py")
    for r in rows:
        print(f"{r['chain']:10s} {r['variant']:8s} hidden {r['hidden_pass']}  probe checks failed {r['probe_checks_failed']:3d}  {r['probe_behaviours']}")
    print(f"{len(rows)} variants -> {args.out}" + (f"; tasks in {args.tasks}" if args.tasks else ""))


if __name__ == "__main__":
    main()
