from pathlib import Path

from yuka.analysis.loader import StepRecord, parse_junit_failures

XML = """<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite name="pytest" tests="3" failures="1" errors="1">
<testcase classname="tests.suites.core.test_core" name="test_ok" time="0.001"/>
<testcase classname="tests.suites.core.test_core" name="test_invalid_account_rejected[   ]" time="0.001">
<failure message="DID NOT RAISE">Failed</failure></testcase>
<testcase classname="test_core" name="test_boom" time="0.001"><error message="x">E</error></testcase>
</testsuite></testsuites>
"""


def test_parse_junit_failures(tmp_path: Path):
    xml = tmp_path / "junit-core.xml"
    xml.write_text(XML)
    assert parse_junit_failures(xml) == ["test_core::test_invalid_account_rejected[ ]", "test_core::test_boom"]
    step = StepRecord(name="core", index=0, verifier_dir=tmp_path)
    assert step.failed_tests() == ["test_core::test_boom", "test_core::test_invalid_account_rejected[ ]"]
    assert parse_junit_failures(tmp_path / "missing.xml") == []
    assert StepRecord(name="x", index=0).failed_tests() == []
