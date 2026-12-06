import ratelimit


def test_package_imports():
    assert hasattr(ratelimit, "TokenBucket")
