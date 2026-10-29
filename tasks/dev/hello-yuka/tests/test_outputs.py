import importlib.util
import subprocess
import sys

EXPECTED = ["1", "2", "Fizz", "4", "Buzz", "Fizz", "7", "8", "Fizz", "Buzz", "11", "Fizz", "13", "14", "FizzBuzz"]


def _load():
    spec = importlib.util.spec_from_file_location("fizz", "/app/fizz.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_script_output():
    out = subprocess.run([sys.executable, "/app/fizz.py"], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0
    assert out.stdout.strip().splitlines() == EXPECTED


def test_function():
    mod = _load()
    assert mod.fizzbuzz(15) == EXPECTED
    assert mod.fizzbuzz(0) == []
