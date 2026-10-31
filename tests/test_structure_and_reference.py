import ast
import shutil
from pathlib import Path

from yuka.analysis import code as C
from yuka.analysis import reference as R
from yuka.analysis import structure as S

REPO = Path(__file__).resolve().parents[1]


def _fn(src: str):
    return next(n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.FunctionDef))


def test_cognitive_complexity_counts_nesting_and_elif():
    flat = _fn("def f(a, b):\n    if a:\n        return 1\n    elif b:\n        return 2\n    else:\n        return 3\n")
    assert S.cognitive_complexity(flat) == 3  # if +1, elif +1, else +1
    nested = _fn("def g(xs):\n    for x in xs:\n        if x and x > 1:\n            while x:\n                x -= 1\n")
    # for +1, if +2 (nested), `and` +1, while +3 (nesting 2)
    assert S.cognitive_complexity(nested) == 7
    recursive = _fn("def fact(n):\n    return 1 if n < 2 else n * fact(n - 1)\n")
    assert S.cognitive_complexity(recursive) == 2  # ternary +1, recursion +1
    assert S.cognitive_complexity(_fn("def h(x):\n    return x + 1\n")) == 0


def test_lcom4_separates_unrelated_method_groups():
    cls = ast.parse(
        "class Two:\n"
        "    def __init__(self):\n        self.a = 1\n        self.b = 2\n"
        "    def get_a(self):\n        return self.a\n"
        "    def inc_a(self):\n        self.a += 1\n"
        "    def get_b(self):\n        return self.b\n"
    ).body[0]
    # __init__ touches both a and b, so everything is connected through it: 1 component
    assert S.lcom4(cls) == (1, 4)
    split = ast.parse(
        "class Split:\n"
        "    def x1(self):\n        return self.x\n"
        "    def x2(self):\n        return self.x1() + 1\n"
        "    def y1(self):\n        return self.y\n"
    ).body[0]
    assert S.lcom4(split) == (2, 3)


def test_defensive_naming_magic_numbers_and_swallowed_exceptions(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text("")
    (tmp_path / "pkg" / "a.py").write_text(
        '"""Module a."""\n'
        "from . import b\n"
        "import requests\n"
        "LIMIT = 42\n"
        "def parse_amount(raw_value, scale=7):\n"
        "    if not isinstance(raw_value, str):\n        raise TypeError('x')\n"
        "    try:\n        v = int(raw_value)\n    except ValueError:\n        pass\n"
        "    q = v * 3600 + 17\n"
        "    return q\n"
    )
    (tmp_path / "pkg" / "b.py").write_text("from . import a\nclass badName:\n    pass\n")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_a.py").write_text(
        "import pytest\nfrom pkg.a import parse_amount\n"
        "def test_ok():\n    assert parse_amount('1') == 3617\n    assert True\n"
        "def test_raises():\n    with pytest.raises(TypeError):\n        parse_amount(1)\n"
        "def test_nothing():\n    parse_amount('2')\n"
    )
    m = C.compute(tmp_path, run_tools=False).as_dict()
    assert m["defensive_statements"] == 3  # isinstance, raise, except
    assert m["swallowed_exceptions"] == 1
    assert m["magic_numbers"] == 2  # 3600 and 17; LIMIT = 42 and the default scale=7 are not magic
    assert m["import_cycles"] == 1 and m["n_modules"] == 3 and m["fan_out_max"] == 1
    assert m["third_party_imports"] == ["requests"] and m["n_third_party_imports"] == 1
    assert m["naming_pep8_ratio"] < 1.0  # badName
    assert m["identifier_length_mean"] > 1 and m["single_letter_ratio"] > 0  # v, q
    assert m["test_assertions"] == 3 and m["tests_without_assert"] == 1 and m["test_assert_density"] == 1.0
    assert m["module_docstring_coverage"] == 0.5  # a has one, b has none, empty __init__ ignored
    assert m["cognitive_mean"] is not None and m["cognitive_max"] >= 2


def test_dictionary_word_ratio_when_dictionary_present(tmp_path):
    (tmp_path / "m.py").write_text("def compute_total(values):\n    running_sum = 0\n    return running_sum\n\ndef xqz_fbr(a):\n    return a\n")
    m = C.compute(tmp_path, run_tools=False).as_dict()
    if S._load_dictionary() is None:
        assert m["dictionary_word_ratio"] is None
    else:
        assert 0.5 < m["dictionary_word_ratio"] < 1.0


def test_reference_distance_on_txnledger(tmp_path):
    chain = REPO / "tasks" / "chains" / "txnledger"
    ws = tmp_path / "ws"
    shutil.copytree(chain / "environment" / "repo", ws)
    shutil.copytree(chain / "steps" / "persistence" / "solution" / "files", ws, dirs_exist_ok=True)
    same = R.compute(ws, chain, "persistence")
    assert same.available and same.similarity == 1.0 and same.diff_lines == 0 and same.sloc_ratio == 1.0
    assert same.api_recall == 1.0 and same.api_precision == 1.0 and same.api_signature_mismatch == 0 and not same.api_missing
    # the untouched initial repo is far from the final reference and lacks most of its API
    start = R.compute(chain / "environment" / "repo", chain, "persistence")
    assert start.available and start.similarity < 0.5 and start.sloc_ratio < 0.5
    assert start.api_recall is not None and start.api_recall < 0.5 and len(start.api_missing) > 5 and start.api_precision == 1.0
    # an earlier step's reference is closer to the final one than the empty repo
    mid = tmp_path / "mid"
    shutil.copytree(chain / "environment" / "repo", mid)
    shutil.copytree(chain / "steps" / "core" / "solution" / "files", mid, dirs_exist_ok=True)
    between = R.compute(mid, chain, "persistence")
    assert start.similarity < between.similarity < 1.0
    assert R.find_chain_dir(None, "txnledger", [REPO / "tasks" / "chains"], "core") == chain
    assert R.find_chain_dir(None, "nope", [REPO / "tasks" / "chains"], "core") is None
    assert not R.compute(ws, None, "persistence").available


def test_public_api_signatures_and_drift():
    ref = {"pkg/core.py": "class Ledger:\n    def __init__(self, name):\n        pass\n    def post(self, amount, memo=None):\n        pass\n    def _internal(self):\n        pass\ndef helper(x):\n    pass\n"}
    ws = {"pkg/core.py": "class Ledger:\n    def __init__(self, name, currency):\n        pass\n    def post(self, amount, memo=None):\n        pass\ndef extra(y):\n    pass\n"}
    api = R.public_api(ref)
    assert set(api) == {"pkg.core.Ledger", "pkg.core.Ledger.__init__", "pkg.core.Ledger.post", "pkg.core.helper"}
    assert api["pkg.core.Ledger.post"] == ("amount", "memo")
    m = R.compare(ws, ref)
    assert m.api_missing == ["pkg.core.helper"] and m.api_extra == ["pkg.core.extra"]
    assert m.api_signature_mismatch == 1  # __init__ gained a parameter
    assert m.api_recall == 0.75 and m.files_missing == 0 and m.files_extra == 0
