#!/bin/bash
# Shared-mode verifier: pytest is available in the yuka-base image.
set -u
mkdir -p /logs/verifier
cd /app
python3 -m pytest -q -p no:cacheprovider --junitxml=/logs/verifier/junit.xml /tests/test_outputs.py > /logs/verifier/pytest.log 2>&1
rc=$?
python3 - "$rc" <<'PY'
import json, sys, xml.etree.ElementTree as ET
rc = int(sys.argv[1])
passed = total = 0
try:
    root = ET.parse("/logs/verifier/junit.xml").getroot()
    for ts in root.iter("testsuite"):
        t = int(ts.get("tests", 0)); f = int(ts.get("failures", 0)); e = int(ts.get("errors", 0)); s = int(ts.get("skipped", 0))
        total += t; passed += t - f - e - s
except Exception:
    pass
reward = {"reward": 1 if rc == 0 and total > 0 else 0,
          "step_pass_frac": (passed / total) if total else 0.0,
          "tests_total": total, "tests_passed": passed}
json.dump(reward, open("/logs/verifier/reward.json", "w"))
print(reward)
PY
