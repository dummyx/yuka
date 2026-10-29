from pathlib import Path

from yuka.analysis import code as C
from yuka.analysis import hygiene as H

REPO = Path(__file__).resolve().parents[1]


def test_code_metrics_on_reference_solution(tmp_path):
    chain = REPO / "tasks" / "chains" / "txnledger"
    ws = tmp_path / "ws"
    import shutil

    shutil.copytree(chain / "environment" / "repo", ws)
    shutil.copytree(chain / "steps" / "persistence" / "solution" / "files", ws, dirs_exist_ok=True)
    m = C.compute(ws, run_tools=False)
    assert m.available and m.n_source_files == 4 and m.n_test_files == 1
    assert m.n_functions > 10 and m.cc_max >= 5 and m.cc_mean is not None
    assert m.mi_mean is not None and 0 < m.mi_mean <= 100
    assert m.docstring_coverage is not None
    assert m.duplication_ratio < 0.2
    assert m.security_total == 0 and m.bare_excepts == 0
    assert m.dependencies == []


def test_duplication_detects_copies(tmp_path):
    body = "\n".join(f"x{i} = compute(a, b, c) + {i}" for i in range(8))
    (tmp_path / "a.py").write_text(body)
    (tmp_path / "b.py").write_text("def f():\n    pass\n" + body)
    m = C.compute(tmp_path, run_tools=False)
    assert m.duplicated_lines >= 16 and m.duplication_ratio > 0.5


def test_smells_and_security(tmp_path):
    (tmp_path / "m.py").write_text(
        "import os, pickle\n"
        "def f(x):\n    # TODO fix\n    try:\n        return eval(x)\n    except:\n        os.system('ls')\n        return pickle.loads(x)\n"
        "print('debug')\n"
    )
    m = C.compute(tmp_path, run_tools=False)
    assert m.bare_excepts == 1 and m.smells["todo_comments"] == 1 and m.smells["print_debugging"] == 1
    assert m.security_hits["eval_exec"] == 1 and m.security_hits["os_system"] == 1 and m.security_hits["pickle_load"] == 1


def test_hygiene_diff(tmp_path):
    base, new = tmp_path / "base", tmp_path / "new"
    (base / "pkg").mkdir(parents=True)
    (base / "tests").mkdir()
    (base / "pkg" / "a.py").write_text("def a():\n    return 1\n")
    (base / "tests" / "test_a.py").write_text("def test_a():\n    assert True\n")
    (base / "pyproject.toml").write_text("[project]\nname='x'\n")
    import shutil

    shutil.copytree(base, new)
    (new / "pkg" / "a.py").write_text("def a():\n    return 2\n\ndef b():\n    return 3\n")
    (new / "tests" / "test_a.py").write_text("def test_a():\n    assert 1\n")
    (new / "tests" / "test_b.py").write_text("def test_b():\n    assert True\n")
    (new / "debug.py").write_text("print(1)\n")
    (new / "pyproject.toml").write_text("[project]\nname='x'\ndependencies=['requests']\n")
    m = H.compute(new, base)
    assert m.files_modified == 3 and m.files_added == 2 and m.files_deleted == 0
    assert m.baseline_tests_modified == 1 and m.tests_added == 1
    assert m.scratch_files_left == 1 and m.dependency_files_touched == 1
    assert m.lines_added == 9 and m.lines_deleted == 2
    churn = H.self_churn(m, H.compute(base, new))  # reverse diff deletes everything added
    assert churn == 1.0
