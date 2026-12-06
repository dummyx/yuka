import pytest

from ratelimit import KeyedLimiter, Limiter, RateLimited, SlidingWindowLimiter, TokenBucket, limited


class Clock:
    def __init__(self, t=0.0):
        self.t = t

    def __call__(self):
        return self.t


def test_protocol_runtime_checkable():
    assert isinstance(TokenBucket(1, 1.0), Limiter)
    assert isinstance(SlidingWindowLimiter(1, 1.0), Limiter)
    assert not isinstance(object(), Limiter)


def test_rate_limited_exception():
    exc = RateLimited("k", 1.5)
    assert exc.key == "k" and exc.retry_after == 1.5
    assert "k" in str(exc) and "1.5" in str(exc)
    assert issubclass(RateLimited, Exception)


def test_retry_after():
    clk = Clock()
    kl = KeyedLimiter(lambda: TokenBucket(1, 2.0, clock=clk))
    assert kl.retry_after("a") == 0.0
    kl.allow("a")
    assert kl.retry_after("a") == pytest.approx(0.5)
    with pytest.raises(ValueError):
        kl.retry_after("")


def test_limited_decorator():
    clk = Clock()
    kl = KeyedLimiter(lambda: TokenBucket(2, 1.0, clock=clk))
    calls = []

    @limited(kl, key_fn=lambda user, *a, **k: user)
    def handler(user, payload=None):
        """Handle a request."""
        calls.append((user, payload))
        return f"ok:{user}"

    assert handler.__name__ == "handler" and handler.__doc__ == "Handle a request."
    assert handler("u1", payload=1) == "ok:u1"
    assert handler("u1") == "ok:u1"
    with pytest.raises(RateLimited) as info:
        handler("u1")
    assert info.value.key == "u1" and info.value.retry_after == pytest.approx(1.0)
    assert len(calls) == 2
    assert handler("u2") == "ok:u2"
    clk.t = 1.0
    assert handler("u1") == "ok:u1"


def test_limited_with_cost():
    clk = Clock()
    kl = KeyedLimiter(lambda: TokenBucket(3, 1.0, clock=clk))

    @limited(kl, key_fn=lambda k: k, cost=2)
    def f(k):
        return True

    assert f("x")
    with pytest.raises(RateLimited):
        f("x")
    assert kl.stats()["x"] == {"allowed": 1, "denied": 1}


def test_lru_eviction():
    clk = Clock()
    kl = KeyedLimiter(lambda: TokenBucket(1, 1.0, clock=clk), max_keys=2)
    kl.allow("a"); kl.allow("b")
    assert len(kl) == 2
    kl.time_until("a")  # a is now most recently used
    kl.allow("c")       # evicts b
    assert len(kl) == 2
    assert set(kl.stats()) == {"a", "c"}
    assert not kl.allow("a")  # a's exhausted limiter survived
    assert kl.allow("b")      # b was recreated fresh
    for bad in (0, -1, True, 1.5):
        with pytest.raises(ValueError):
            KeyedLimiter(lambda: TokenBucket(1, 1.0), max_keys=bad)
    assert len(KeyedLimiter(lambda: TokenBucket(1, 1.0))) == 0


def test_window_discards_expired_events():
    clk = Clock()
    w = SlidingWindowLimiter(5, 1.0, clock=clk)
    for i in range(10_000):
        clk.t = i * 0.5
        w.allow()
    assert len(w) <= 5
    assert w.pending() <= 5
    clk.t += 10.0
    w.pending()
    assert len(w) == 0


def test_window_len_tracks_stored_events():
    clk = Clock()
    w = SlidingWindowLimiter(3, 2.0, clock=clk)
    assert len(w) == 0
    w.allow(2)
    assert len(w) == 2
    clk.t = 2.5
    assert w.pending() == 0 and len(w) == 0
