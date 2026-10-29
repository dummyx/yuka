#!/bin/bash
# No pytest in python:3.12-slim; verify with the standard library only.
set -u
mkdir -p /logs/verifier
python3 - <<'PY'
import json, subprocess, sys, importlib.util
EXPECTED = ["1","2","Fizz","4","Buzz","Fizz","7","8","Fizz","Buzz","11","Fizz","13","14","FizzBuzz"]
passed = 0; total = 2
try:
    out = subprocess.run([sys.executable, "/root/fizz.py"], capture_output=True, text=True, timeout=30)
    passed += int(out.returncode == 0 and out.stdout.strip().splitlines() == EXPECTED)
except Exception:
    pass
try:
    spec = importlib.util.spec_from_file_location("fizz", "/root/fizz.py"); mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    passed += int(mod.fizzbuzz(15) == EXPECTED and mod.fizzbuzz(0) == [])
except Exception:
    pass
reward = {"reward": 1 if passed == total else 0, "step_pass_frac": passed / total, "tests_total": total, "tests_passed": passed}
json.dump(reward, open("/logs/verifier/reward.json", "w")); print(reward)
PY
