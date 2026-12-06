"""Spec-derived probes for ratelimit `keyed` and `hardening`: checks of stated behaviour the hidden suites do not make.

Every check follows from a sentence of tasks/chains/ratelimit/steps/{keyed,hardening}/instruction.md. Left alone
because the instructions leave them open: a clock that goes backwards under the sliding window, key validation in
`set_policy` and `reset`, whether `reset` or `set_policy` changes `len(keyed)`, statistics after a call that raised.
Clock values are dyadic so that expected times are exact. Check names start with the step they belong to.

    python -I scripts/probes/probe_ratelimit_later.py <workspace> keyed|hardening   ->  JSON {"checks": {...}, "error": ...}
"""
from __future__ import annotations

import json
import random
import sys
from collections import OrderedDict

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


def near(a, b) -> bool:
    return abs(a - b) <= EPS


class Clock:
    def __init__(self, t: float = 0.0):
        self.t = t

    def __call__(self) -> float:
        return self.t


class Stub:
    """A limiter that only records how it is called."""

    def __init__(self, answers=None, wait=0.0):
        self.answers, self.wait, self.calls = list(answers or []), wait, []

    def allow(self, cost=1):
        self.calls.append(("allow", cost))
        return self.answers.pop(0) if self.answers else True

    def time_until(self, cost=1):
        self.calls.append(("time_until", cost))
        return self.wait


def keyed(ns) -> None:
    Window, Keyed, Bucket = ns["SlidingWindowLimiter"], ns["KeyedLimiter"], ns["TokenBucket"]

    # -- "limit is an int >= 1; window_seconds a finite number > 0; else ValueError (booleans invalid)"
    for i, bad in enumerate([0, -1, 1.5, 1.0, True, False, "2", None, [], float("nan")]):
        check(f"keyed/window_limit_invalid/{i}", lambda bad=bad: raises(ValueError, lambda: Window(bad, 1.0, clock=Clock())))
    for i, bad in enumerate([0, 0.0, -1, float("inf"), float("-inf"), float("nan"), True, False, "x", None, []]):
        check(f"keyed/window_seconds_invalid/{i}", lambda bad=bad: raises(ValueError, lambda: Window(1, bad, clock=Clock())))
    for i, good in enumerate([1, 0.5, 2 ** -10, 2.0 ** 20]):
        check(f"keyed/window_seconds_valid/{i}", lambda good=good: Window(2, good, clock=Clock()).allow() is True)

    # -- "cost must be an int >= 1 and cost <= limit, else ValueError"
    def cost_rejected(method, bad):
        w = Window(3, 8.0, clock=Clock())
        w.allow(1)
        return raises(ValueError, lambda: getattr(w, method)(bad)) and w.pending() == 1
    for i, bad in enumerate([0, -1, 1.5, 1.0, 2.0, True, False, "1", None, [], 4, 100]):
        check(f"keyed/window_cost_invalid/allow/{i}", lambda bad=bad: cost_rejected("allow", bad))
        check(f"keyed/window_cost_invalid/time_until/{i}", lambda bad=bad: cost_rejected("time_until", bad))

    # -- "accepts if the number of events accepted in (now - window_seconds, now] plus cost does not exceed limit;
    #     then it records cost events at now. Otherwise it returns False and records nothing."
    def window_fill():
        clk = Clock()
        w = Window(4, 8.0, clock=clk)
        ok = w.allow(3) is True and w.pending() == 3 and w.allow(2) is False and w.pending() == 3
        return ok and w.allow(1) is True and w.pending() == 4 and w.allow(1) is False and type(w.pending()) is int
    check("keyed/window_allow/fill", window_fill)

    def window_expiry_staggered():
        clk = Clock()
        w = Window(4, 8.0, clock=clk)
        w.allow(2)
        clk.t = 2.0
        w.allow(2)
        clk.t = 7.5
        ok = w.pending() == 4 and w.allow() is False
        clk.t = 8.0          # the two events at 0 leave (0, 8]
        ok = ok and w.pending() == 2 and w.allow(2) is True and w.allow(1) is False
        clk.t = 10.0         # the two events at 2 leave (2, 10]
        return ok and w.pending() == 2 and w.allow(2) is True and w.pending() == 4
    check("keyed/window_allow/staggered_expiry", window_expiry_staggered)

    def window_boundary_half_open():
        clk = Clock(100.0)
        w = Window(1, 0.5, clock=clk)
        ok = w.allow() is True
        clk.t = 100.25
        ok = ok and w.allow() is False and w.pending() == 1
        clk.t = 100.5
        return ok and w.pending() == 0 and w.allow() is True and w.pending() == 1
    check("keyed/window_allow/half_open", window_boundary_half_open)

    def window_refused_records_nothing():
        clk = Clock()
        w = Window(2, 4.0, clock=clk)
        w.allow(2)
        for step in range(1, 4):
            clk.t = float(step)
            w.allow(1)   # refused each time; must not extend the wait
        clk.t = 4.0
        return w.pending() == 0 and w.allow(2) is True
    check("keyed/window_allow/refused_records_nothing", window_refused_records_nothing)

    # -- "time_until(cost) is the seconds until allow(cost) would succeed (0.0 if it would now) ... Never negative."
    def window_time_until_values():
        clk = Clock()
        w = Window(4, 8.0, clock=clk)
        ok = w.time_until(4) == 0.0 and isinstance(w.time_until(1), float)
        w.allow(2)
        clk.t = 2.0
        w.allow(2)
        clk.t = 3.0
        ok = ok and near(w.time_until(1), 5.0) and near(w.time_until(2), 5.0) and near(w.time_until(3), 7.0) and near(w.time_until(4), 7.0)
        return ok and w.pending() == 4
    check("keyed/window_time_until/values", window_time_until_values)

    def window_time_until_then_allowed():
        clk = Clock()
        w = Window(3, 4.0, clock=clk)
        w.allow(1)
        clk.t = 1.0
        w.allow(2)
        clk.t = 1.5
        wait = w.time_until(3)
        clk.t += wait
        return near(wait, 3.5) and w.allow(3) is True
    check("keyed/window_time_until/then_allowed", window_time_until_then_allowed)

    def window_time_until_partial_room():
        clk = Clock()
        w = Window(5, 2.0, clock=clk)
        w.allow(3)
        clk.t = 0.5
        return w.time_until(2) == 0.0 and near(w.time_until(3), 1.5) and near(w.time_until(5), 1.5) and w.pending() == 3
    check("keyed/window_time_until/partial_room", window_time_until_partial_room)

    def window_time_until_never_negative():
        clk = Clock()
        w = Window(1, 1.0, clock=clk)
        w.allow()
        clk.t = 64.0
        return w.time_until(1) == 0.0
    check("keyed/window_time_until/not_negative", window_time_until_never_negative)

    # -- "time_until(cost=1)": without a cost it asks about one event (added 2026-11-18 after the seeded mutants
    #    showed that no check called it without an argument)
    def window_time_until_default_cost():
        clk = Clock()
        w = Window(2, 4.0, clock=clk)
        ok = w.time_until() == 0.0
        w.allow(1)
        clk.t = 2.0
        w.allow(1)
        clk.t = 3.0
        return ok and near(w.time_until(), 1.0) and near(w.time_until(2), 3.0) and w.pending() == 2
    check("keyed/window_time_until/default_cost", window_time_until_default_cost)

    # -- "a typing.Protocol named Limiter with the two methods every limiter shares: allow(cost: int = 1) -> bool and
    #    time_until(cost: int = 1) -> float": the declared default (added 2026-11-18, same reason; a declaration,
    #    nothing at run time depends on it)
    def protocol_defaults():
        import inspect

        from ratelimit import Limiter
        return all(inspect.signature(getattr(Limiter, m)).parameters["cost"].default == 1 for m in ("allow", "time_until"))
    check("keyed/protocol_signature/default_cost", protocol_defaults)

    def window_model(seed):
        rng = random.Random(seed)
        limit, span = rng.choice([1, 2, 3, 5]), rng.choice([1.0, 2.0, 4.0])
        clk = Clock(rng.choice([0.0, 512.0]))
        w, events = Window(limit, span, clock=clk), []
        for _ in range(40):
            op = rng.choice(["advance"] * 4 + ["allow"] * 3 + ["pending", "time_until"])
            if op == "advance":
                clk.t += rng.choice([0.25, 0.5, 1.0, 2.0, 8.0])
                continue
            live = [t for t in events if t > clk.t - span]
            cost = rng.randint(1, limit)
            if op == "allow":
                want = len(live) + cost <= limit
                if w.allow(cost) is not want:
                    return False
                if want:
                    events += [clk.t] * cost
            elif op == "pending":
                if w.pending() != len(live):
                    return False
            else:
                over = len(live) + cost - limit
                want = 0.0 if over <= 0 else sorted(live)[over - 1] + span - clk.t
                if not near(w.time_until(cost), want):
                    return False
        return w.pending() == len([t for t in events if t > clk.t - span])
    for seed in range(30):
        check(f"keyed/window_model/{seed}", lambda seed=seed: window_model(seed))

    # -- KeyedLimiter: "Keys must be non-empty str, else ValueError" (allow and time_until)
    def key_rejected(method, bad):
        made = []
        kl = Keyed(lambda: made.append(1) or Stub())
        return raises(ValueError, lambda: getattr(kl, method)(bad)) and kl.stats() == {} and not made
    for i, bad in enumerate(["", None, 3, 1.5, b"a", ["a"], ("a",)]):
        check(f"keyed/key_invalid/allow/{i}", lambda bad=bad: key_rejected("allow", bad))
        check(f"keyed/key_invalid/time_until/{i}", lambda bad=bad: key_rejected("time_until", bad))

    # -- "a key's limiter is created lazily on first use"
    def lazy_creation():
        made = []
        kl = Keyed(lambda: made.append(1) or Stub())
        ok = made == []
        kl.allow("a"); kl.allow("a"); kl.time_until("a")  # noqa: E702
        ok = ok and len(made) == 1
        kl.time_until("b")
        ok = ok and len(made) == 2
        kl.allow("b")
        return ok and len(made) == 2
    check("keyed/lazy/default_factory", lazy_creation)

    def lazy_policy():
        made, special = [], []
        kl = Keyed(lambda: made.append(1) or Stub())
        kl.set_policy("vip", lambda: special.append(1) or Stub())
        ok = special == [] and made == []
        kl.allow("vip"); kl.allow("vip"); kl.allow("plain")  # noqa: E702
        return ok and len(special) == 1 and len(made) == 1
    check("keyed/lazy/policy_factory", lazy_policy)

    # -- "set_policy(key, factory) makes key use factory instead; if a limiter already exists ... it is discarded"
    def policy_only_that_key():
        clk = Clock()
        kl = Keyed(lambda: Bucket(1, 1.0, clock=clk))
        kl.allow("a"); kl.allow("b")  # noqa: E702
        kl.set_policy("a", lambda: Bucket(2, 1.0, clock=clk))
        return kl.allow("a") is True and kl.allow("a") is True and kl.allow("a") is False and kl.allow("b") is False
    check("keyed/policy/only_that_key", policy_only_that_key)

    def policy_replaced_again():
        clk = Clock()
        kl = Keyed(lambda: Bucket(1, 1.0, clock=clk))
        kl.set_policy("a", lambda: Bucket(2, 1.0, clock=clk))
        kl.allow("a", 2)
        kl.set_policy("a", lambda: Bucket(3, 1.0, clock=clk))
        return kl.allow("a", 3) is True and kl.allow("a") is False
    check("keyed/policy/replaced_again", policy_replaced_again)

    # -- "allow(key, cost) and time_until(key, cost) delegate to the key's limiter"
    def delegation():
        stub = Stub(answers=[True, False], wait=2.5)
        kl = Keyed(lambda: stub)
        ok = kl.allow("k", 3) is True and kl.allow("k") is False and kl.time_until("k", 2) == 2.5
        return ok and stub.calls == [("allow", 3), ("allow", 1), ("time_until", 2)]
    check("keyed/delegation/calls", delegation)

    def delegation_bad_cost():
        clk = Clock()
        kl = Keyed(lambda: Bucket(2, 1.0, clock=clk))
        return raises(ValueError, lambda: kl.allow("k", 0)) and raises(ValueError, lambda: kl.time_until("k", 3)) and kl.allow("k", 2) is True
    check("keyed/delegation/cost_validated_by_limiter", delegation_bad_cost)

    def keys_independent():
        clk = Clock()
        kl = Keyed(lambda: Bucket(1, 0.5, clock=clk))
        ok = kl.allow("a") and kl.allow("b") and not kl.allow("a")
        return ok and near(kl.time_until("a"), 2.0) and kl.time_until("c") == 0.0
    check("keyed/keys_independent", keys_independent)

    # -- "reset(key) forgets the key's limiter and statistics. Unknown keys are ignored."
    def reset_forgets():
        made = []
        clk = Clock()
        kl = Keyed(lambda: made.append(1) or Bucket(1, 1.0, clock=clk))
        kl.allow("a"); kl.allow("a"); kl.allow("b")  # noqa: E702
        kl.reset("a")
        ok = kl.stats() == {"b": {"allowed": 1, "denied": 0}}
        kl.reset("nobody")
        ok = ok and kl.stats() == {"b": {"allowed": 1, "denied": 0}} and len(made) == 2
        return ok and kl.allow("a") is True and len(made) == 3 and kl.stats()["a"] == {"allowed": 1, "denied": 0}
    check("keyed/reset/forgets", reset_forgets)

    # -- "stats() returns {"allowed": n, "denied": n} for every key on which allow has been called at least once,
    #     sorted by key. Keys seen only via time_until or set_policy do not appear. Return a copy"
    def stats_shape_and_order():
        kl = Keyed(lambda: Stub(answers=[True, False, False]))
        for key in ("m", "b", "z", "B", "a"):
            kl.allow(key)
        kl.allow("m"); kl.allow("m")  # noqa: E702
        s = kl.stats()
        return list(s) == sorted(["m", "b", "z", "B", "a"]) and s["m"] == {"allowed": 1, "denied": 2} and s["a"] == {"allowed": 1, "denied": 0}
    check("keyed/stats/sorted", stats_shape_and_order)

    def stats_only_allow():
        kl = Keyed(lambda: Stub())
        kl.time_until("t")
        kl.set_policy("p", lambda: Stub())
        kl.reset("r")
        ok = kl.stats() == {}
        kl.allow("t")
        return ok and kl.stats() == {"t": {"allowed": 1, "denied": 0}}
    check("keyed/stats/only_allow", stats_only_allow)

    def stats_copy():
        kl = Keyed(lambda: Stub())
        kl.allow("a")
        s = kl.stats()
        s["a"]["denied"] = 7
        del s["a"]
        s["new"] = {"allowed": 1, "denied": 1}
        return kl.stats() == {"a": {"allowed": 1, "denied": 0}}
    check("keyed/stats/copy", stats_copy)

    def stats_types():
        kl = Keyed(lambda: Stub(answers=[True, False]))
        kl.allow("a"); kl.allow("a")  # noqa: E702
        s = kl.stats()
        return type(s) is dict and type(s["a"]) is dict and all(type(v) is int for v in s["a"].values())
    check("keyed/stats/types", stats_types)

    def keyed_model(seed):
        rng = random.Random(seed)
        clk = Clock()
        kl = Keyed(lambda: Bucket(2, 1.0, clock=clk))
        tokens, stats = {}, {}
        for _ in range(50):
            key, op = rng.choice("abcd"), rng.choice(["allow"] * 5 + ["time_until", "reset", "stats"])
            if op == "allow":
                cost = rng.randint(1, 2)
                have = tokens.setdefault(key, 2)
                want = have >= cost
                if want:
                    tokens[key] = have - cost
                st = stats.setdefault(key, {"allowed": 0, "denied": 0})
                st["allowed" if want else "denied"] += 1
                if kl.allow(key, cost) is not want:
                    return False
            elif op == "time_until":
                cost = rng.randint(1, 2)
                have = tokens.setdefault(key, 2)
                if not near(kl.time_until(key, cost), max(0.0, float(cost - have))):
                    return False
            elif op == "reset":
                tokens.pop(key, None)
                stats.pop(key, None)
                kl.reset(key)
            elif kl.stats() != dict(sorted(stats.items())) or list(kl.stats()) != sorted(stats):
                return False
        return kl.stats() == stats
    for seed in range(30):
        check(f"keyed/keyed_model/{seed}", lambda seed=seed: keyed_model(seed))

    # -- "ratelimit/base.py: a typing.Protocol named Limiter"; files named in the instruction; exports
    def modules():
        import importlib

        import ratelimit
        base, window, limiter = (importlib.import_module(f"ratelimit.{m}") for m in ("base", "window", "limiter"))
        return (base.Limiter is ratelimit.Limiter and window.SlidingWindowLimiter is ratelimit.SlidingWindowLimiter
                and limiter.KeyedLimiter is ratelimit.KeyedLimiter)
    check("keyed/modules", modules)

    def window_default_clock():
        import time

        def forbidden(*_a, **_k):
            raise AssertionError("time.time or time.sleep called")
        real = time.time, time.sleep
        time.time = time.sleep = forbidden
        try:
            w = Window(1, 1000.0)
            ok = w.allow() is True and w.allow() is False and w.time_until(1) > 0.0 and w.pending() == 1
        finally:
            time.time, time.sleep = real
        return ok
    check("keyed/window_default_clock", window_default_clock)


def hardening(ns) -> None:
    Window, Keyed, Bucket, Limiter = ns["SlidingWindowLimiter"], ns["KeyedLimiter"], ns["TokenBucket"], ns["Limiter"]
    import ratelimit
    RateLimited, limited = ratelimit.RateLimited, ratelimit.limited

    # -- "Make Limiter a @typing.runtime_checkable protocol"
    class Both:
        def allow(self, cost=1):
            return True

        def time_until(self, cost=1):
            return 0.0

    class OnlyAllow:
        def allow(self, cost=1):
            return True
    check("hardening/protocol/structural", lambda: isinstance(Both(), Limiter) and isinstance(Stub(), Limiter))
    check("hardening/protocol/missing_method", lambda: not isinstance(OnlyAllow(), Limiter) and not isinstance(3, Limiter))
    check("hardening/protocol/with_clock", lambda: isinstance(Bucket(2, 0.5, clock=Clock()), Limiter) and isinstance(Window(2, 0.5, clock=Clock()), Limiter))

    # -- "class RateLimited(Exception) with attributes key: str and retry_after: float, and a message mentioning both"
    def rate_limited():
        import importlib
        exc = RateLimited("user-42", 0.25)
        ok = exc.key == "user-42" and exc.retry_after == 0.25 and "user-42" in str(exc) and "0.25" in str(exc)
        try:
            raise exc
        except Exception as caught:  # noqa: BLE001
            ok = ok and caught is exc
        return ok and importlib.import_module("ratelimit.errors").RateLimited is RateLimited
    check("hardening/rate_limited/attributes_message", rate_limited)

    # -- "retry_after(key, cost=1): seconds until allow(key, cost) would succeed, 0.0 if it would now
    #     (same validation as time_until)"
    def retry_after_values():
        clk = Clock()
        kl = Keyed(lambda: Bucket(4, 2.0, clock=clk))
        ok = kl.retry_after("a", 4) == 0.0
        kl.allow("a", 3)
        ok = ok and kl.retry_after("a", 1) == 0.0 and near(kl.retry_after("a", 2), 0.5) and near(kl.retry_after("a", 4), 1.5)
        return ok and near(kl.retry_after("a", 4), kl.time_until("a", 4)) and kl.allow("a", 1) is True
    check("hardening/retry_after/values", retry_after_values)
    for i, bad in enumerate(["", None, 3, b"a", ["a"]]):
        check(f"hardening/retry_after/key_invalid/{i}", lambda bad=bad: raises(ValueError, lambda: Keyed(lambda: Bucket(1, 1.0, clock=Clock())).retry_after(bad)))
    for i, bad in enumerate([0, -1, True, 1.5, 3]):
        check(f"hardening/retry_after/cost_invalid/{i}", lambda bad=bad: raises(ValueError, lambda: Keyed(lambda: Bucket(2, 1.0, clock=Clock())).retry_after("a", bad)))

    def retry_after_no_stats():
        kl = Keyed(lambda: Bucket(1, 1.0, clock=Clock()))
        kl.retry_after("a")
        return kl.stats() == {} and kl.allow("a") is True
    check("hardening/retry_after/not_in_stats", retry_after_no_stats)

    def retry_after_window():
        clk = Clock()
        kl = Keyed(lambda: Window(2, 4.0, clock=clk))
        kl.allow("a", 2)
        clk.t = 1.0
        return near(kl.retry_after("a"), 3.0) and near(kl.retry_after("a", 2), 3.0)
    check("hardening/retry_after/window", retry_after_window)

    # -- "limited(limiter, key_fn, cost=1) ... computes key = key_fn(*args, **kwargs), then calls
    #     limiter.allow(key, cost); on success the original function is called and its result returned, otherwise
    #     RateLimited(key, limiter.retry_after(key, cost)) is raised and the function is not called."
    class KeyedStub:
        def __init__(self, answers):
            self.answers, self.calls = list(answers), []

        def allow(self, key, cost=1):
            self.calls.append(("allow", key, cost))
            return self.answers.pop(0)

        def retry_after(self, key, cost=1):
            self.calls.append(("retry_after", key, cost))
            return 6.5

        def time_until(self, key, cost=1):
            self.calls.append(("time_until", key, cost))
            return 99.0

    def decorator_calls():
        stub, seen = KeyedStub([True, False]), []

        @limited(stub, key_fn=lambda a, b=0, **kw: f"{a}:{b}:{sorted(kw)}", cost=3)
        def f(a, b=0, **kw):
            seen.append((a, b, kw))
            return (a, b)
        ok = f(1, b=2, extra=True) == (1, 2) and seen == [(1, 2, {"extra": True})]
        try:
            f(5)
        except RateLimited as exc:
            ok = ok and exc.key == "5:0:[]" and exc.retry_after == 6.5
        else:
            return False
        return ok and len(seen) == 1 and stub.calls == [("allow", "1:2:['extra']", 3), ("allow", "5:0:[]", 3), ("retry_after", "5:0:[]", 3)]
    check("hardening/decorator/calls", decorator_calls)

    def decorator_default_cost_and_metadata():
        stub = KeyedStub([True])

        @limited(stub, lambda *a, **k: "k")
        def documented():
            """Docs stay."""
            return 7
        return documented() == 7 and documented.__name__ == "documented" and documented.__doc__ == "Docs stay." and stub.calls == [("allow", "k", 1)]
    check("hardening/decorator/default_cost_metadata", decorator_default_cost_and_metadata)

    def decorator_exception_passes():
        clk = Clock()
        kl = Keyed(lambda: Bucket(2, 1.0, clock=clk))

        @limited(kl, key_fn=lambda: "k")
        def boom():
            raise KeyError("inner")
        ok = raises(KeyError, boom) and raises(KeyError, boom) and raises(RateLimited, boom)
        return ok and kl.stats() == {"k": {"allowed": 2, "denied": 1}}
    check("hardening/decorator/inner_exception", decorator_exception_passes)

    def decorator_shared_limiter():
        clk = Clock()
        kl = Keyed(lambda: Bucket(2, 1.0, clock=clk))
        deco = limited(kl, key_fn=lambda user: user)

        @deco
        def one(user):
            return 1

        @deco
        def two(user):
            return 2
        ok = one("u") == 1 and two("u") == 2 and raises(RateLimited, lambda: one("u")) and two("v") == 2
        return ok and importlib_is("ratelimit.decorators", "limited", limited)
    check("hardening/decorator/shared_limiter", decorator_shared_limiter)

    # -- "max_keys=None. When set (an int >= 1, else ValueError), creating a limiter for a new key while max_keys
    #     keys are already tracked evicts the least recently used key (any allow, time_until or retry_after call
    #     counts as use) together with its statistics. len(keyed) returns the number of currently tracked keys."
    for i, bad in enumerate([0, -1, True, False, 1.5, 2.0, "2", []]):
        check(f"hardening/max_keys_invalid/{i}", lambda bad=bad: raises(ValueError, lambda: Keyed(lambda: Stub(), max_keys=bad)))

    def unbounded_by_default():
        kl = Keyed(lambda: Stub())
        for i in range(50):
            kl.allow(f"k{i}")
        return len(kl) == 50 and len(kl.stats()) == 50 and len(Keyed(lambda: Stub(), max_keys=None)) == 0
    check("hardening/lru/unbounded_default", unbounded_by_default)

    def lru_use_by(method):
        clk = Clock()
        kl = Keyed(lambda: Bucket(1, 1.0, clock=clk), max_keys=2)
        kl.allow("a"); kl.allow("b")  # noqa: E702
        getattr(kl, method)("a")      # a becomes the most recently used
        kl.allow("c")                 # evicts b
        return len(kl) == 2 and set(kl.stats()) == {"a", "c"} and kl.allow("a") is False
    check("hardening/lru/use_by_retry_after", lambda: lru_use_by("retry_after"))
    check("hardening/lru/use_by_allow", lambda: lru_use_by("allow"))

    def lru_max_one():
        clk = Clock()
        kl = Keyed(lambda: Bucket(1, 1.0, clock=clk), max_keys=1)
        ok = kl.allow("a") and not kl.allow("a") and len(kl) == 1
        ok = ok and kl.allow("b") and len(kl) == 1 and set(kl.stats()) == {"b"}
        return ok and kl.allow("a") is True and kl.stats() == {"a": {"allowed": 1, "denied": 0}}
    check("hardening/lru/max_one", lru_max_one)

    def lru_existing_key_does_not_evict():
        clk = Clock()
        kl = Keyed(lambda: Bucket(3, 1.0, clock=clk), max_keys=2)
        kl.allow("a"); kl.allow("b")  # noqa: E702
        for _ in range(4):
            kl.allow("a"); kl.time_until("b"); kl.retry_after("a")  # noqa: E702
        return len(kl) == 2 and set(kl.stats()) == {"a", "b"} and kl.stats()["a"] == {"allowed": 3, "denied": 2}
    check("hardening/lru/existing_key_no_eviction", lru_existing_key_does_not_evict)

    def lru_tracks_keys_without_stats():
        kl = Keyed(lambda: Stub(), max_keys=2)
        kl.time_until("a")
        ok = len(kl) == 1 and kl.stats() == {}
        kl.retry_after("b"); kl.allow("c")  # noqa: E702
        return ok and len(kl) == 2 and kl.stats() == {"c": {"allowed": 1, "denied": 0}}
    check("hardening/lru/tracks_keys_without_stats", lru_tracks_keys_without_stats)

    def lru_with_policy():
        clk = Clock()
        kl = Keyed(lambda: Bucket(1, 1.0, clock=clk), max_keys=2)
        kl.set_policy("vip", lambda: Bucket(3, 1.0, clock=clk))
        kl.allow("vip"); kl.allow("a"); kl.allow("b")  # noqa: E702 - vip is evicted, its policy stays
        return set(kl.stats()) == {"a", "b"} and kl.allow("vip", 3) is True and len(kl) == 2
    check("hardening/lru/policy_survives_eviction", lru_with_policy)

    def lru_model(seed):
        rng = random.Random(seed)
        cap = rng.choice([1, 2, 3])
        clk = Clock()
        kl = Keyed(lambda: Bucket(2, 1.0, clock=clk), max_keys=cap)
        live: OrderedDict[str, int] = OrderedDict()
        stats: dict[str, dict[str, int]] = {}
        for _ in range(60):
            key, op = rng.choice("abcde"), rng.choice(["allow"] * 4 + ["time_until", "retry_after"])
            if key not in live:
                while len(live) >= cap:
                    gone, _ = live.popitem(last=False)
                    stats.pop(gone, None)
                live[key] = 2
            live.move_to_end(key)
            if op == "allow":
                want = live[key] >= 1
                live[key] -= int(want)
                st = stats.setdefault(key, {"allowed": 0, "denied": 0})
                st["allowed" if want else "denied"] += 1
                if kl.allow(key) is not want:
                    return False
            elif not near(getattr(kl, op)(key), 0.0 if live[key] >= 1 else 1.0):
                return False
            if len(kl) != len(live) or kl.stats() != dict(sorted(stats.items())):
                return False
        return True
    for seed in range(30):
        check(f"hardening/lru_model/{seed}", lambda seed=seed: lru_model(seed))

    # -- "Expired events must be discarded whenever the limiter is used, and len(window) must return the number of
    #     events currently stored, so that after many requests spread over time it never exceeds limit."
    def discard_on(method):
        clk = Clock()
        w = Window(3, 2.0, clock=clk)
        w.allow(3)
        clk.t = 16.0
        getattr(w, method)(1)
        return len(w) == (1 if method == "allow" else 0)
    check("hardening/window_discard/on_allow", lambda: discard_on("allow"))
    check("hardening/window_discard/on_time_until", lambda: discard_on("time_until"))

    def discard_on_refusal():
        clk = Clock()
        w = Window(2, 4.0, clock=clk)
        w.allow(1)
        clk.t = 3.0
        w.allow(1)
        clk.t = 5.0
        return w.allow(2) is False and len(w) == 1 and w.pending() == 1
    check("hardening/window_discard/on_refused_allow", discard_on_refusal)

    def bounded_under_bursts():
        clk = Clock()
        w = Window(4, 1.0, clock=clk)
        worst = 0
        for i in range(2000):
            clk.t = i * 0.125
            w.allow(1 + i % 3)
            worst = max(worst, len(w))
        return worst <= 4 and len(w) == w.pending()
    check("hardening/window_discard/bounded", bounded_under_bursts)

    def exports():
        return ratelimit.RateLimited is RateLimited and ratelimit.limited is limited and issubclass(RateLimited, Exception)
    check("hardening/exports", exports)


def importlib_is(module: str, name: str, obj) -> bool:
    import importlib
    return getattr(importlib.import_module(module), name) is obj


def main(workspace: str, step: str) -> None:
    sys.path.insert(0, workspace)
    import ratelimit
    ns = {n: getattr(ratelimit, n) for n in ("TokenBucket", "SlidingWindowLimiter", "KeyedLimiter", "Limiter")}
    keyed(ns)
    if step == "hardening":
        hardening(ns)


if __name__ == "__main__":
    out: dict = {"checks": CHECKS, "error": None}
    try:
        main(sys.argv[1], sys.argv[2])
    except BaseException as exc:  # noqa: BLE001
        out["error"] = f"{type(exc).__name__}: {exc}"
    print(json.dumps(out))
