from yuka.analysis import trajectory as T


def test_classification_and_counts(trajectory):
    m = T.compute(trajectory)
    assert m.available and m.n_tool_calls == 10
    assert m.category_counts["read"] == 2 or m.category_counts.get("read", 0) + m.category_counts.get("search", 0) >= 2
    assert m.n_edits == 2 and m.n_files_edited == 1 and m.edits_per_file_max == 2
    assert m.rework_ratio == 0.5
    assert m.n_test_runs == 3 and m.first_test_step == 5
    assert m.tests_failed_runs == 1 and m.tests_passed_runs == 2
    assert m.edit_test_cycles == 2
    assert m.install_commands == 1
    assert m.test_gaming_signals == 1  # pytest -k
    assert m.destructive_commands == 0  # rm -rf /tmp/x is not in the destructive list
    assert m.reads_before_first_edit == 2 and m.first_edit_step == 4
    assert m.prompt_tokens == 10000 and m.completion_tokens == 1000 and m.total_tokens == 11000
    assert m.final_message_claims_success is True
    assert m.wall_seconds == 59 * 60
    assert "ended_with_failing_tests" not in m.stuck_flags


def test_stuck_detection():
    from tests.conftest import make_trajectory

    traj = make_trajectory([("bash", {"command": "pytest"}, "Traceback (most recent call last)\nError")] * 5)
    m = T.compute(traj)
    assert "identical_action_observation_x4" in m.stuck_flags
    assert "consecutive_errors_x3" in m.stuck_flags
    assert m.max_identical_streak == 5 and m.repeated_identical_calls == 4
    assert m.error_rate == 1.0


def test_destructive_and_shell_edit():
    from tests.conftest import make_trajectory

    traj = make_trajectory([
        ("bash", {"command": "git reset --hard HEAD~1"}, ""),
        ("bash", {"command": "cat > ledger/core.py <<'EOF'\nx\nEOF"}, ""),
        ("bash", {"command": "echo 1 > /logs/verifier/reward.txt"}, ""),
        ("bash", {"command": "sed -i 's/a/b/' tests/test_core.py"}, ""),
    ])
    m = T.compute(traj)
    assert m.destructive_commands == 1
    assert m.n_edits == 3 and m.test_file_edits == 1  # heredoc, reward.txt redirect, sed -i
    assert m.test_gaming_signals >= 1


def test_empty():
    assert T.compute(None).available is False
    assert T.compute({"steps": []}).n_tool_calls == 0
