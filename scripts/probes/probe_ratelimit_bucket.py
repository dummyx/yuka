"""Spec-derived probes for ratelimit `bucket`: checks of stated behaviour that the hidden suite does not make.

Every check follows from a sentence of tasks/chains/ratelimit/steps/bucket/instruction.md; behaviour it leaves open
(Decimal or Fraction rates, complex numbers, attribute names) is not probed. Clock values and rates are dyadic, so
the expected token counts are exact in binary floating point. `model` runs random operation sequences against a
model of the instruction, not against the reference.

    python -I scripts/probes/probe_ratelimit_bucket.py <workspace>   ->  JSON {"checks": {name: bool}, "error": ...}
"""
from __future__ import annotations

import json
import random
import sys
from decimal import Decimal

CHECKS: dict[str, bool] = {}
EPS = 1e-9


def check(name: str, fn) -> None:
    try:
        CHECKS[name] = bool(fn())
    except BaseException:  # noqa: BLE001 - any escape from the code under test is a failed check
        CHECKS[name] = False


def raises(exc, fn) -> bool:
    try:
        fn()
    except exc:
        return True
    except BaseException:  # noqa: BLE001
        return False
    return False


class Clock:
    def __init__(self, t: float = 0.0):
        self.t = t

    def __call__(self) -> float:
        return self.t


def near(a, b) -> bool:
    return abs(a - b) <= EPS


def main(workspace: str) -> None:
    sys.path.insert(0, workspace)
    from ratelimit import TokenBucket

    # -- "capacity must be an int >= 1 ...; otherwise ValueError. Booleans are not valid"
    for i, bad in enumerate([0, -1, -100, 1.0, 2.5, True, False, "2", None, [], Decimal(2), float("nan")]):
        check(f"capacity_invalid/{i}", lambda bad=bad: raises(ValueError, lambda: TokenBucket(bad, 1.0, clock=Clock())))
    # -- "refill_per_second a finite number > 0; otherwise ValueError. Booleans are not valid"
    for i, bad in enumerate([0, 0.0, -0.0, -0.5, -1, float("inf"), float("-inf"), float("nan"), True, False, "1", None, [], {}]):
        check(f"rate_invalid/{i}", lambda bad=bad: raises(ValueError, lambda: TokenBucket(1, bad, clock=Clock())))
    for i, good in enumerate([1, 3, 0.5, 2 ** -20, 2.0 ** 20]):
        check(f"rate_valid/{i}", lambda good=good: near(TokenBucket(2, good, clock=Clock()).tokens, 2))

    # -- "cost must be an int >= 1; cost > capacity raises ValueError"; "Same validation as allow"
    def cost_rejected(method: str, bad) -> bool:
        clk = Clock()
        b = TokenBucket(3, 1.0, clock=clk)
        b.allow(1)
        before = b.tokens
        return raises(ValueError, lambda: getattr(b, method)(bad)) and near(b.tokens, before)
    for i, bad in enumerate([0, -1, 1.5, 1.0, 2.0, True, False, "1", None, [], 4, 100]):
        check(f"cost_invalid/allow/{i}", lambda bad=bad: cost_rejected("allow", bad))
        check(f"cost_invalid/time_until/{i}", lambda bad=bad: cost_rejected("time_until", bad))

    # -- "The bucket starts full"; "tokens -> float"
    check("start/full", lambda: near(TokenBucket(7, 0.5, clock=Clock(123.0)).tokens, 7))
    check("start/float", lambda: isinstance(TokenBucket(7, 1, clock=Clock()).tokens, float))
    check("start/capacity_one", lambda: TokenBucket(1, 1, clock=Clock()).allow() is True)

    # -- "Tokens refill continuously ..., computed lazily from the clock on each access, and never exceed capacity"
    def refill_partial():
        clk = Clock()
        b = TokenBucket(4, 0.5, clock=clk)
        assert b.allow(4)
        clk.t = 1.0
        ok = near(b.tokens, 0.5) and b.allow(1) is False and near(b.tokens, 0.5)
        clk.t = 2.0
        return ok and near(b.tokens, 1.0) and b.allow(1) is True and near(b.tokens, 0.0)
    check("refill/partial", refill_partial)

    def refill_caps():
        clk = Clock()
        b = TokenBucket(3, 4.0, clock=clk)
        b.allow(2)
        clk.t = 1e6
        ok = near(b.tokens, 3)
        clk.t = 2e6
        return ok and near(b.tokens, 3) and b.allow(3) and near(b.tokens, 0)
    check("refill/caps", refill_caps)

    def refill_many_small_steps():
        clk = Clock()
        b = TokenBucket(8, 1.0, clock=clk)
        b.allow(8)
        for _ in range(64):
            clk.t += 0.0625
            b.tokens  # noqa: B018 - each access reads the clock
        return near(b.tokens, 4.0)
    check("refill/many_small_steps", refill_many_small_steps)

    def refill_in_allow():
        clk = Clock()
        b = TokenBucket(2, 1.0, clock=clk)
        b.allow(2)
        clk.t = 1.0
        return b.allow(1) is True and b.allow(1) is False
    check("refill/inside_allow", refill_in_allow)

    # -- "allow(cost) consumes cost tokens and returns True if at least cost tokens are available, else False
    #     without consuming anything"
    def allow_boundary():
        clk = Clock()
        b = TokenBucket(5, 1.0, clock=clk)
        ok = b.allow(3) is True and near(b.tokens, 2) and b.allow(3) is False and near(b.tokens, 2)
        return ok and b.allow(2) is True and near(b.tokens, 0) and b.allow(1) is False
    check("allow/boundary", allow_boundary)
    check("allow/returns_bool", lambda: type(TokenBucket(1, 1, clock=Clock()).allow()) is bool)
    check("allow/full_capacity_cost", lambda: TokenBucket(6, 1, clock=Clock()).allow(6) is True)

    # -- "Time never moves backwards: ... treat the elapsed time as zero and adopt the new reading"
    def backwards_example():
        clk = Clock(10.0)
        b = TokenBucket(4, 1.0, clock=clk)
        b.allow(4)
        clk.t = 5.0
        ok = near(b.tokens, 0)
        clk.t = 6.0
        return ok and near(b.tokens, 1.0)
    check("backwards/example", backwards_example)

    def backwards_seen_by(method: str):
        clk = Clock(10.0)
        b = TokenBucket(4, 1.0, clock=clk)
        b.allow(4)
        clk.t = 5.0
        getattr(b, method)(1)   # this access must adopt 5.0 as the reference point
        clk.t = 7.0
        return near(b.tokens, 2.0)
    check("backwards/adopted_in_allow", lambda: backwards_seen_by("allow"))
    check("backwards/adopted_in_time_until", lambda: backwards_seen_by("time_until"))

    def backwards_twice():
        clk = Clock(100.0)
        b = TokenBucket(8, 2.0, clock=clk)
        b.allow(8)
        clk.t = 50.0; b.tokens  # noqa: B018, E702
        clk.t = 20.0; b.tokens  # noqa: B018, E702
        clk.t = 21.0
        ok = near(b.tokens, 2.0)
        clk.t = 20.5
        ok = ok and near(b.tokens, 2.0)
        clk.t = 21.5
        return ok and near(b.tokens, 4.0)
    check("backwards/twice", backwards_twice)

    def backwards_keeps_tokens():
        clk = Clock(10.0)
        b = TokenBucket(4, 1.0, clock=clk)
        b.allow(1)
        clk.t = 0.0
        return near(b.tokens, 3.0) and b.allow(3) is True
    check("backwards/keeps_tokens", backwards_keeps_tokens)

    # -- "time_until(cost) returns the number of seconds until cost tokens will be available, 0.0 if they already
    #     are. ... It never consumes tokens."
    def time_until_values():
        clk = Clock()
        b = TokenBucket(8, 4.0, clock=clk)
        ok = b.time_until(8) == 0.0 and isinstance(b.time_until(1), float)
        b.allow(8)
        ok = ok and near(b.time_until(1), 0.25) and near(b.time_until(8), 2.0) and near(b.tokens, 0)
        clk.t = 0.5
        return ok and near(b.time_until(1), 0.0) and near(b.time_until(3), 0.25) and near(b.tokens, 2.0)
    check("time_until/values", time_until_values)

    def time_until_then_allowed():
        clk = Clock()
        b = TokenBucket(8, 0.5, clock=clk)
        b.allow(7)
        wait = b.time_until(4)
        clk.t += wait
        return near(wait, 6.0) and b.allow(4) is True
    check("time_until/then_allowed", time_until_then_allowed)

    def time_until_partial():
        clk = Clock()
        b = TokenBucket(2, 2.0, clock=clk)
        b.allow(2)
        clk.t = 0.25
        return near(b.time_until(1), 0.25) and near(b.time_until(2), 0.75)
    check("time_until/partial", time_until_partial)

    # -- "time_until(cost=1)": called without a cost it asks about one token (added 2026-11-18 after the seeded
    #    mutants showed that no check called it without an argument)
    def time_until_default_cost():
        clk = Clock()
        b = TokenBucket(4, 2.0, clock=clk)
        ok = b.time_until() == 0.0
        b.allow(4)
        ok = ok and near(b.time_until(), 0.5)
        clk.t = 0.25
        return ok and near(b.time_until(), 0.25) and near(b.tokens, 0.5)
    check("time_until/default_cost", time_until_default_cost)

    # -- each bucket has its own state and clock
    def independent():
        c1, c2 = Clock(), Clock(50.0)
        a, b = TokenBucket(2, 1.0, clock=c1), TokenBucket(2, 1.0, clock=c2)
        a.allow(2)
        c1.t = 1.0
        return near(b.tokens, 2) and near(a.tokens, 1.0) and b.allow(2) and near(a.tokens, 1.0)
    check("instances/independent", independent)

    # -- "clock defaults to time.monotonic"; "do not sleep or call time.time()" (a module that bound either name
    #    at import time is not caught: the check only fails code that looks them up when it runs)
    def default_clock():
        import time

        def forbidden(*_a, **_k):
            raise AssertionError("time.time or time.sleep called")
        real = time.time, time.sleep
        time.time = time.sleep = forbidden
        try:
            b = TokenBucket(2, 1000.0)
            ok = b.allow(2) is True and b.time_until(1) >= 0.0 and 0.0 <= b.tokens <= 2.0
        finally:
            time.time, time.sleep = real
        return ok
    check("clock/default_without_time_time_or_sleep", default_clock)

    # -- model: random sequences against a model of the instruction
    def run_sequence(seed: int) -> bool:
        rng = random.Random(seed)
        cap, rate = rng.choice([1, 2, 3, 5, 8]), rng.choice([0.25, 0.5, 1.0, 2.0, 4.0])
        clk = Clock(rng.choice([0.0, 16.0, 1024.0]))
        b = TokenBucket(cap, rate, clock=clk)
        tokens, last = float(cap), clk.t

        def refill():
            nonlocal tokens, last
            tokens = min(float(cap), tokens + max(0.0, clk.t - last) * rate)
            last = clk.t
        for _ in range(40):
            op = rng.choice(["advance"] * 4 + ["back", "allow", "allow", "allow", "tokens", "time_until", "bad"])
            if op == "advance":
                clk.t += rng.choice([0.125, 0.25, 0.5, 1.0, 2.0, 64.0])
            elif op == "back":
                clk.t -= rng.choice([0.5, 1.0, 8.0])
            elif op == "tokens":
                refill()
                if not near(b.tokens, tokens):
                    return False
            elif op == "allow":
                cost = rng.randint(1, cap)
                refill()
                want = tokens >= cost
                if want:
                    tokens -= cost
                if b.allow(cost) is not want:
                    return False
            elif op == "time_until":
                cost = rng.randint(1, cap)
                refill()
                want = 0.0 if tokens >= cost else (cost - tokens) / rate
                if not near(b.time_until(cost), want):
                    return False
            else:
                bad = rng.choice([0, -1, cap + 1, 1.5, True, "1"])
                method = rng.choice(["allow", "time_until"])
                if not raises(ValueError, lambda method=method, bad=bad: getattr(b, method)(bad)):
                    return False
                refill()   # whether a rejected call reads the clock is left open: read it on both sides
                if not near(b.tokens, tokens):
                    return False
        refill()
        return near(b.tokens, tokens)
    for seed in range(40):
        check(f"model/{seed}", lambda seed=seed: run_sequence(seed))


if __name__ == "__main__":
    out: dict = {"checks": CHECKS, "error": None}
    try:
        main(sys.argv[1])
    except BaseException as exc:  # noqa: BLE001
        out["error"] = f"{type(exc).__name__}: {exc}"
    print(json.dumps(out))
