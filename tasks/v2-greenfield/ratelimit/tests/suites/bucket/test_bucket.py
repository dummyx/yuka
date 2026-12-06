import pytest

from ratelimit import TokenBucket


class Clock:
    def __init__(self, t=0.0):
        self.t = t

    def __call__(self):
        return self.t


def test_starts_full_and_consumes():
    clk = Clock()
    b = TokenBucket(3, 1.0, clock=clk)
    assert b.tokens == 3
    assert b.allow() and b.allow() and b.allow()
    assert not b.allow()
    assert b.tokens == 0


def test_refills_continuously_and_caps():
    clk = Clock()
    b = TokenBucket(2, 2.0, clock=clk)
    assert b.allow(2)
    clk.t = 0.25
    assert b.tokens == pytest.approx(0.5)
    assert not b.allow()
    clk.t = 0.5
    assert b.allow()
    clk.t = 100.0
    assert b.tokens == 2
    assert b.allow(2)


def test_time_until():
    clk = Clock()
    b = TokenBucket(4, 2.0, clock=clk)
    assert b.time_until(1) == 0.0
    assert b.allow(4)
    assert b.time_until(1) == pytest.approx(0.5)
    assert b.time_until(4) == pytest.approx(2.0)
    before = b.tokens
    b.time_until(2)
    assert b.tokens == before
    clk.t = 1.0
    assert b.time_until(2) == 0.0


def test_cost_validation():
    b = TokenBucket(2, 1.0, clock=Clock())
    for bad in (0, -1, 1.5, True, "1"):
        with pytest.raises(ValueError):
            b.allow(bad)
        with pytest.raises(ValueError):
            b.time_until(bad)
    with pytest.raises(ValueError):
        b.allow(3)
    with pytest.raises(ValueError):
        b.time_until(3)
    assert b.tokens == 2


@pytest.mark.parametrize("capacity", [0, -1, 1.0, True, "2", None])
def test_invalid_capacity(capacity):
    with pytest.raises(ValueError):
        TokenBucket(capacity, 1.0)


@pytest.mark.parametrize("rate", [0, -0.5, float("inf"), float("nan"), True, "1", None])
def test_invalid_rate(rate):
    with pytest.raises(ValueError):
        TokenBucket(1, rate)


def test_clock_going_backwards_is_ignored():
    clk = Clock(10.0)
    b = TokenBucket(2, 1.0, clock=clk)
    assert b.allow(2)
    clk.t = 5.0
    assert b.tokens == 0
    clk.t = 6.0
    assert b.tokens == pytest.approx(1.0)


def test_default_clock_is_monotonic():
    b = TokenBucket(1, 1000.0)
    assert b.allow()
    assert b.time_until(1) >= 0.0
