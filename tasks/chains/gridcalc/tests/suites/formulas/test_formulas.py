import pytest
from gridcalc import CellError, FormulaSyntaxError, InvalidReference, Sheet

DIV0, VALUE, NAME = CellError("#DIV/0!"), CellError("#VALUE!"), CellError("#NAME?")


def calc(formula, **cells):
    sheet = Sheet()
    for ref, raw in cells.items():
        sheet.set(ref, raw)
    sheet.set("Z9", formula)
    return sheet.get("Z9")


def test_plain_values_raw_and_clearing():
    s = Sheet()
    s.set("A1", 3)
    s.set("b2", 2.5)
    s.set("C3", "hello")
    assert (s.get("A1"), s.get("B2"), s.get("c3")) == (3, 2.5, "hello")
    assert (s.raw("a1"), s.raw("B2"), s.raw("C3")) == (3, 2.5, "hello")
    assert s.get("D4") is None and s.raw("D4") is None
    s.set("A1", None)
    s.set("B2", "")
    assert s.get("A1") is None and s.raw("B2") is None and s.cells() == ["C3"]


def test_cells_are_listed_by_row_then_column():
    s = Sheet()
    for ref in ("b2", "A2", "AA1", "B1", "A10", "Z1"):
        s.set(ref, 1)
    s.set("C1", "=1+1")
    assert s.cells() == ["B1", "C1", "Z1", "AA1", "A2", "B2", "A10"]


@pytest.mark.parametrize("bad", ["A0", "A01", "AAA1", "A10000", "1A", " A1", "A1 ", "", "A", "7", "A-1", None, 11])
def test_invalid_references(bad):
    s = Sheet()
    for call in (lambda: s.get(bad), lambda: s.raw(bad), lambda: s.set(bad, 1)):
        with pytest.raises(InvalidReference):
            call()


def test_reference_limits_and_set_types():
    s = Sheet()
    s.set("zz9999", 1)
    assert s.get("ZZ9999") == 1 and s.cells() == ["ZZ9999"]
    for bad in (True, False, [1], {"a": 1}, (1,), 1j):
        with pytest.raises(TypeError):
            s.set("A1", bad)
    assert s.get("A1") is None


def test_arithmetic_precedence_and_number_semantics():
    assert calc("=1+2*3") == 7 and calc("=(1+2)*3") == 9 and calc("=10-4-3") == 3
    assert calc("=7/2") == 3.5 and calc("=2*3.5") == 7.0 and calc("=8/2/2") == 2
    assert calc("=-2*3") == -6 and calc("=--2") == 2 and calc("=+3-+1") == 2 and calc("=2--3") == 5
    assert calc("= 1 +\t2 ") == 3
    assert calc("=A1*B1+C1", A1=4, B1=2.5, C1=1) == 11.0
    assert calc("=a1+A2") == 0 and calc("=A1") is None


def test_booleans_text_literals_and_concatenation():
    assert calc("=TRUE") is True and calc("=false") is False and calc("=TRUE+TRUE") == 2
    assert calc('="say ""hi"""') == 'say "hi"' and calc('=""') == ""
    assert calc('="a" & "b" & 1') == "ab1" and calc('=10/4 & "x"') == "2.5x" and calc('=6/3 & "x"') == "2x"
    assert calc('=A1 & "|" & TRUE & "|" & B1', B1=-3) == "|TRUE|-3"
    assert calc('="n=" & 1+2*3') == "n=7"


def test_comparisons():
    assert calc("=1<2") is True and calc("=2<=1") is False and calc("=3>=3") is True and calc("=3<>3") is False
    assert calc("=1+1=2") is True and calc('="a"&"b"="AB"') is True
    assert calc('="apple"<"Banana"') is True and calc('="b">"A"') is True and calc('="x"<>"X"') is False
    assert calc("=A1=0") is True and calc('=A1=""') is True and calc("=A1=B1") is True and calc("=A1<1") is True
    assert calc('=1="1"') is False and calc('=1<>"1"') is True and calc('=1<"1"') == VALUE and calc('="a">=2') == VALUE
    assert calc("=TRUE=1") is True and calc("=A1>B1", A1=2, B1=1.5) is True


def test_error_values_and_propagation():
    assert calc("=1/0") == DIV0 and calc("=A1/B1", A1=1) == DIV0 and calc('="a"+1') == VALUE and calc('=-"a"') == VALUE
    assert calc("=A1*2", A1="text") == VALUE and calc("=NOPE(1)") == NAME and calc("=nope()") == NAME
    assert calc("=1/0+1") == DIV0 and calc("=2*(1/0)") == DIV0 and calc('=(1/0)&"x"') == DIV0 and calc("=1/0=1/0") == DIV0
    assert calc("=NOPE(1)+1/0") == NAME and calc("=1/0+NOPE(1)") == DIV0
    assert calc("=A1+1", A1="=1/0") == DIV0 and calc("=A1", A1="=B1", B1='="x"*1') == VALUE
    assert isinstance(calc("=1/0"), CellError) and calc("=1/0").code == "#DIV/0!"


def test_aggregates_over_ranges_and_expressions():
    cells = dict(A1=1, A2=2.5, A3="text", B1="=TRUE", B2=4, B3="=A1+1")
    assert calc("=SUM(A1:B3)", **cells) == 9.5 and calc("=COUNT(A1:B3)", **cells) == 4
    assert calc("=MIN(A1:B3)", **cells) == 1 and calc("=max(a1:b3, 10, 3)", **cells) == 10
    assert calc("=AVERAGE(A1:A2, 5.5)", **cells) == 3
    assert calc("=SUM(A1, B2, 5, TRUE)", **cells) == 11 and calc("=SUM(C1, 1)", **cells) == 1
    assert calc("=SUM(A1:A1)", **cells) == 1 and calc("=COUNT(A1:B3, 7, A1)", **cells) == 6
    assert calc("=SUM(A1:A2)*2+1", **cells) == 8.0


def test_aggregates_empty_text_and_errors():
    assert calc("=SUM()") == 0 and calc("=MIN(C1:D5)") == 0 and calc("=MAX()") == 0 and calc("=COUNT(C1:C3)") == 0
    assert calc("=AVERAGE(C1:D5)") == DIV0 and calc("=AVERAGE()") == DIV0
    assert calc('=SUM(1, "a")') == VALUE and calc("=SUM(A1, 1)", A1="text") == VALUE and calc("=MAX(A1)", A1="x") == VALUE
    assert calc("=SUM(A1:A2, 1)", A1="text", A2=2) == 3
    assert calc("=SUM(A1:A3)", A1=1, A2="=1/0", A3="=NOPE()") == DIV0
    assert calc("=MAX(1, NOPE(), 1/0)") == NAME and calc("=MIN(A1:A2)", A2="=B9/0") == DIV0


def test_if_is_lazy_and_checks_its_arguments():
    assert calc('=IF(A1>1, "big", "small")', A1=2) == "big" and calc('=if(A1>1, "big", "small")', A1=1) == "small"
    assert calc("=IF(1, 1/0, 2)") == DIV0 and calc("=IF(0, 1/0, 2)") == 2 and calc("=IF(TRUE, 5, NOPE())") == 5
    assert calc("=IF(A1, 1, 2)") == 2 and calc("=IF(A1, 1, 2)", A1=-0.5) == 1
    assert calc('=IF("yes", 1, 2)') == VALUE and calc("=IF(1/0, 1, 2)") == DIV0
    assert calc("=IF(1, 2)") == VALUE and calc("=IF()") == VALUE and calc("=IF(1, 2, 3, 4)") == VALUE
    assert calc("=IF(A1:A2, 1, 2)") == VALUE and calc("=IF(1, A1:A2, 2)") == VALUE
    assert calc("=IF(A1>=10, SUM(A1:A3), 0) + 1", A1=10, A2=5) == 16


def test_formulas_follow_their_inputs():
    s = Sheet()
    s.set("A1", 2)
    s.set("B1", "=A1*10")
    s.set("C1", "=B1+A1")
    assert s.get("C1") == 22 and s.raw("C1") == "=B1+A1"
    s.set("A1", 3)
    assert s.get("B1") == 30 and s.get("C1") == 33
    s.set("B1", "plain")
    assert s.get("C1") == CellError("#VALUE!")
    s.set("B1", None)
    assert s.get("C1") == 3


@pytest.mark.parametrize("bad", ["=", "=1+", "=(1", "=1)", "=1 2", "=A1:A2", "=SUM(A1:)", "=SUM(A1:2)", "=SUM(1,)", "=SUM(,1)",
                                 "=1.", "=.5", "='a'", '="abc', "=AAA1", "=A0", "=A01", "=1+*2", "=SUM", "=TRUE()1", "=1e3", "=A1 B1",
                                 "=SUM(A1:B2:C3)", "=#", "=1,2", "=SUM(A1:B2)(1)", "=(A1:B2)"])
def test_syntax_errors_leave_the_cell_unchanged(bad):
    s = Sheet()
    s.set("A1", 7)
    with pytest.raises(FormulaSyntaxError):
        s.set("A1", bad)
    assert s.get("A1") == 7 and s.raw("A1") == 7 and s.cells() == ["A1"]
    assert issubclass(FormulaSyntaxError, ValueError)


def test_text_that_only_looks_like_a_formula_or_number():
    s = Sheet()
    s.set("A1", "12")
    s.set("A2", " =1+1")
    s.set("A3", "TRUE")
    assert s.get("A1") == "12" and s.get("A2") == " =1+1" and s.get("A3") == "TRUE"
    s.set("B1", "=A1+1")
    s.set("B2", "=SUM(A1:A3)")
    s.set("B3", '=A3="true"')
    assert s.get("B1") == CellError("#VALUE!") and s.get("B2") == 0 and s.get("B3") is True
