import pytest

from ratelimit import KeyedLimiter, Limiter, SlidingWindowLimiter, TokenBucket


class Clock:
    def __init__(self, t=0.0):
        self.t = t

    def __call__(self):
        return self.t


def test_limiter_is_protocol():
    import typing
    assert typing.Protocol in getattr(Limiter, "__mro__", ()) or hasattr(Limiter, "_is_protocol")
    assert callable(getattr(Limiter, "allow")) and callable(getattr(Limiter, "time_until"))


def test_window_basic_and_half_open_interval():
    clk = Clock()
    w = SlidingWindowLimiter(2, 10.0, clock=clk)
    assert w.allow() and w.allow()
    assert not w.allow()
    assert w.pending() == 2
    clk.t = 9.999
    assert w.pending() == 2  # events at t=0 are inside (now-10, now] while now < 10
    assert not w.allow()
    clk.t = 10.0
    assert w.pending() == 0  # (0, 10] excludes t=0 exactly
    assert w.allow()


def test_window_cost_and_time_until():
    clk = Clock()
    w = SlidingWindowLimiter(3, 5.0, clock=clk)
    assert w.time_until(3) == 0.0
    assert w.allow(2)
    clk.t = 1.0
    assert w.allow(1)
    assert not w.allow(1)
    assert w.time_until(1) == pytest.approx(4.0)
    assert w.time_until(3) == pytest.approx(5.0)
    assert w.pending() == 3
    for bad in (0, 4, 1.0, True):
        with pytest.raises(ValueError):
            w.allow(bad)
        with pytest.raises(ValueError):
            w.time_until(bad)


@pytest.mark.parametrize("args", [(0, 1.0), (1, 0), (1, float("inf")), (True, 1.0), (1, True), (1.5, 1.0), (1, "x")])
def test_window_validation(args):
    with pytest.raises(ValueError):
        SlidingWindowLimiter(*args)


def test_keyed_lazy_default_and_policy():
    clk = Clock()
    kl = KeyedLimiter(lambda: TokenBucket(1, 1.0, clock=clk))
    assert kl.allow("a")
    assert not kl.allow("a")
    assert kl.allow("b")
    kl.set_policy("vip", lambda: TokenBucket(3, 1.0, clock=clk))
    assert all(kl.allow("vip") for _ in range(3))
    assert not kl.allow("vip")
    assert kl.time_until("vip") == pytest.approx(1.0)
    assert kl.time_until("fresh") == 0.0
    kl.set_policy("a", lambda: TokenBucket(5, 1.0, clock=clk))
    assert kl.allow("a")  # old exhausted limiter discarded


def test_keyed_stats_reset_and_validation():
    clk = Clock()
    kl = KeyedLimiter(lambda: TokenBucket(1, 1.0, clock=clk))
    kl.allow("x"); kl.allow("x"); kl.allow("y")
    kl.time_until("z")
    s = kl.stats()
    assert s == {"x": {"allowed": 1, "denied": 1}, "y": {"allowed": 1, "denied": 0}}
    s["x"]["allowed"] = 99
    assert kl.stats()["x"]["allowed"] == 1
    kl.reset("x")
    assert "x" not in kl.stats()
    assert kl.allow("x")
    kl.reset("never-seen")
    for bad in ("", None, 3):
        with pytest.raises(ValueError):
            kl.allow(bad)


def test_keyed_works_with_sliding_window():
    clk = Clock()
    kl = KeyedLimiter(lambda: SlidingWindowLimiter(2, 1.0, clock=clk))
    assert kl.allow("k", 2)
    assert not kl.allow("k")
    clk.t = 1.5
    assert kl.allow("k")
