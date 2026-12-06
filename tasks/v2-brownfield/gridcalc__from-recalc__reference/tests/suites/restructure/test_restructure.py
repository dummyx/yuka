import pytest
from gridcalc import CellError, FormulaSyntaxError, Sheet

REF, CYCLE, DIV0 = CellError("#REF!"), CellError("#CYCLE!"), CellError("#DIV/0!")


def sheet_with(**cells):
    sheet = Sheet()
    for ref, raw in cells.items():
        sheet.set(ref, raw)
    return sheet


def snapshot(sheet):
    return {ref: (sheet.raw(ref), sheet.get(ref)) for ref in sheet.cells()}


def test_insert_rows_moves_cells_and_references():
    s = sheet_with(A1=1, A2=2, A3=3, B1="=A1+A3", B3="=A2*10", C2="=SUM(A1:A3)", D4="x")
    s.insert_rows(2, 2)
    assert s.cells() == ["A1", "B1", "A4", "C4", "A5", "B5", "D6"]
    assert snapshot(s) == {"A1": (1, 1), "B1": ("=A1+A5", 4), "A4": (2, 2), "C4": ("=SUM(A1:A5)", 6), "A5": (3, 3),
                           "B5": ("=A4*10", 20), "D6": ("x", "x")}
    assert s.get("A2") is None and s.raw("B3") is None
    s.insert_rows(1)
    assert s.cells() == ["A2", "B2", "A5", "C5", "A6", "B6", "D7"] and s.raw("B2") == "=A2+A6" and s.raw("C5") == "=SUM(A2:A6)"
    s.insert_rows(9)
    assert s.cells() == ["A2", "B2", "A5", "C5", "A6", "B6", "D7"] and s.raw("B6") == "=A5*10"


def test_insert_cols_moves_cells_and_references():
    s = sheet_with(A1=1, B1=2, C1="=A1+B1", Z2="=SUM(A1:C1)", Y3="=Z2")
    s.insert_cols("b")
    assert snapshot(s) == {"A1": (1, 1), "C1": (2, 2), "D1": ("=A1+C1", 3), "AA2": ("=SUM(A1:D1)", 6), "Z3": ("=AA2", 6)}
    s.insert_cols("A", 2)
    assert snapshot(s) == {"C1": (1, 1), "E1": (2, 2), "F1": ("=C1+E1", 3), "AC2": ("=SUM(C1:F1)", 6), "AB3": ("=AC2", 6)}


def test_delete_rows_removes_cells_and_marks_lost_references():
    s = sheet_with(A1=1, A2=2, A3=3, A4=4, B1="=A2+A4", B2="=A1", C4="=A1+A2", D5="=A3&A2", E1="=B2+1")
    s.delete_rows(2)
    assert s.cells() == ["A1", "B1", "E1", "A2", "A3", "C3", "D4"]
    assert snapshot(s) == {"A1": (1, 1), "B1": ("=#REF!+A3", REF), "E1": ("=#REF!+1", REF), "A2": (3, 3), "A3": (4, 4),
                           "C3": ("=A1+#REF!", REF), "D4": ("=A2&#REF!", REF)}
    s.delete_rows(2, 2)
    assert snapshot(s) == {"A1": (1, 1), "B1": ("=#REF!+#REF!", REF), "E1": ("=#REF!+1", REF), "D2": ("=#REF!&#REF!", REF)}


def test_delete_cols_removes_cells_and_marks_lost_references():
    s = sheet_with(A1=1, B1=2, C1=3, D1="=A1+C1", E1="=B1*2", AA1="=SUM(A1:C1)", A2="=D1")
    s.delete_cols("B")
    assert snapshot(s) == {"A1": (1, 1), "B1": (3, 3), "C1": ("=A1+B1", 4), "D1": ("=#REF!*2", REF), "Z1": ("=SUM(A1:B1)", 4),
                           "A2": ("=C1", 4)}
    s.delete_cols("c", 2)
    assert snapshot(s) == {"A1": (1, 1), "B1": (3, 3), "X1": ("=SUM(A1:B1)", 4), "A2": ("=#REF!", REF)}


def test_only_references_change_in_the_formula_text():
    s = sheet_with(A1=1, A2=2, A3=3, B1='=sum( a1:a3 ) & "A3" & a1', C1='= A3 +  a3*2 & "A3:B6"&a1', D1='=If(A2>1,"A2 ""A3""",a3)',
                   E1="=Max(a1:a2 , A3)")
    s.insert_rows(2)
    assert s.raw("B1") == '=sum( A1:A4 ) & "A3" & a1' and s.get("B1") == "6A31"
    assert s.raw("C1") == '= A4 +  A4*2 & "A3:B6"&a1' and s.get("C1") == "9A3:B61"
    assert s.raw("D1") == '=If(A3>1,"A2 ""A3""",A4)' and s.get("D1") == 'A2 "A3"'
    assert s.raw("E1") == "=Max(A1:A3 , A4)" and s.get("E1") == 3
    s.insert_cols("F")
    s.insert_rows(7)
    assert s.raw("B1") == '=sum( A1:A4 ) & "A3" & a1' and s.raw("E1") == "=Max(A1:A3 , A4)"


RANGE_CASES = [
    ("insert_rows", (2,), "A4:A7"), ("insert_rows", (3,), "A4:A7"), ("insert_rows", (4,), "A3:A7"), ("insert_rows", (6, 2), "A3:A8"),
    ("insert_rows", (7,), "A3:A6"), ("delete_rows", (1,), "A2:A5"), ("delete_rows", (3,), "A3:A5"), ("delete_rows", (6,), "A3:A5"),
    ("delete_rows", (4, 2), "A3:A4"), ("delete_rows", (2, 3), "A2:A3"), ("delete_rows", (5, 5), "A3:A4"), ("delete_rows", (3, 4), "#REF!"),
    ("delete_rows", (1, 10), "#REF!"), ("delete_rows", (7,), "A3:A6"), ("delete_rows", (2, 2), "A2:A4"), ("delete_rows", (6, 3), "A3:A5"),
]


@pytest.mark.parametrize("method,args,expected", RANGE_CASES)
def test_ranges_widen_shrink_and_vanish(method, args, expected):
    s = sheet_with(A3=1, A4=2, A5=4, A6=8, C20="=SUM(A3:A6)")
    getattr(s, method)(*args)
    formula_cell = next(ref for ref in s.cells() if ref.startswith("C"))
    assert s.raw(formula_cell) == f"=SUM({expected})"
    survivors = [v for v in (s.get(f"A{row}") for row in range(1, 12)) if v is not None]
    assert s.get(formula_cell) == (REF if expected == "#REF!" else sum(survivors))


def test_two_dimensional_ranges_and_columns():
    cases = [("delete_cols", ("B",), "B3:B6"), ("delete_cols", ("C",), "B3:B6"), ("delete_cols", ("B", 2), "#REF!"),
             ("insert_cols", ("C",), "B3:D6"), ("insert_cols", ("B", 3), "E3:F6"), ("delete_rows", (4, 9), "B3:C3"),
             ("insert_rows", (6,), "B3:C7"), ("delete_cols", ("A",), "A3:B6"), ("insert_cols", ("D",), "B3:C6")]
    for method, args, expected in cases:
        s = sheet_with(B3=1, C3=2, B6=4, C6=8, H20="=COUNT(B3:C6)")
        getattr(s, method)(*args)
        h1 = next(ref for ref in s.cells() if str(s.raw(ref)).startswith("=COUNT"))
        assert s.raw(h1) == f"=COUNT({expected})", (method, args)
        assert s.get(h1) == {"B3:B6": 2, "#REF!": REF, "B3:C3": 2}.get(expected, 4), (method, args)


def test_ref_error_is_formula_syntax():
    s = sheet_with(A1=1, B1="=#REF!", B2="=#REF!+1", B3="=SUM(A1, #REF!)", B4="=IF(TRUE, A1, #REF!)", B5='=COUNT(#REF!)&"x"',
                   B6="= 2 * ( #REF! )", B7="=SUM(A1:A2,#REF!,A1)")
    assert [s.get(f"B{row}") for row in (1, 2, 3, 5, 6, 7)] == [REF] * 6 and s.get("B4") == 1
    assert s.raw("B3") == "=SUM(A1, #REF!)" and s.precedents("B3") == ["A1"] and s.precedents("B1") == []
    assert REF.code == "#REF!" and REF != DIV0
    for bad in ("=#REF", "=#REF!!", "=#REF!A1", "=#REF! #REF!"):
        with pytest.raises(FormulaSyntaxError):
            s.set("C1", bad)
    assert s.get("C1") is None


def test_dependencies_follow_the_cells():
    s = sheet_with(A1=1, A2=2, B2="=A1+A2", C3="=SUM(A1:B2)", D4="=C3")
    s.insert_rows(2)
    s.insert_cols("B")
    assert s.cells() == ["A1", "A3", "C3", "D4", "E5"]
    assert s.precedents("C3") == ["A1", "A3"] and s.precedents("D4") == ["A1", "B1", "C1", "A2", "B2", "C2", "A3", "B3", "C3"]
    assert s.dependents("A1") == ["C3", "D4"] and s.dependents("C3") == ["D4"] and s.dependents("D4") == ["E5"]
    assert s.dependents("B2") == ["D4"] and s.precedents("B2") == [] and s.dependents("A2") == ["D4"]
    s.delete_rows(3)
    assert s.cells() == ["A1", "D3", "E4"] and s.raw("D3") == "=SUM(A1:C2)" and s.precedents("E4") == ["D3"]
    assert s.dependents("A1") == ["D3"] and s.dependents("A3") == [] and s.get("E4") == 1


def test_sets_after_an_edit_recalculate_and_notify_correctly():
    s = sheet_with(A1=1, A2=2, B1="=A1+1", B2="=A2+B1", C2="=B2*2", D2="=A1")
    log = []
    s.on_change(log.append)
    s.insert_rows(1, 3)
    s.insert_cols("A")
    s.delete_rows(1)
    assert log == [] and s.cells() == ["B3", "C3", "B4", "C4", "D4", "E4"]
    before = s.evaluations
    s.set("B4", 5)
    assert s.evaluations - before == 2 and log == [{"B4": (2, 5), "C4": (4, 7), "D4": (8, 14)}]
    s.set("B3", 10)
    assert s.evaluations - before == 6 and log[1:] == [{"B3": (1, 10), "C3": (2, 11), "C4": (7, 16), "D4": (14, 32), "E4": (1, 10)}]
    s.delete_cols("C")
    assert log[2:] == [] and s.raw("C4") == "=#REF!*2" and s.get("C4") == REF and s.get("D4") == 10
    before = s.evaluations
    s.set("B3", 11)
    assert s.evaluations - before == 1 and log[2:] == [{"B3": (10, 11), "D4": (10, 11)}]


def test_cycles_across_edits():
    s = sheet_with(A1="=B1", B1="=C1+1", C1="=A1", D1="=A1+1", A3=5, B3="=SUM(A3:A4)")
    assert s.get("D1") == CYCLE
    s.insert_rows(1)
    assert [s.get(r) for r in ("A2", "B2", "C2", "D2")] == [CYCLE] * 4 and s.get("B4") == 5 and s.raw("C2") == "=A2"
    s.delete_cols("C")
    assert s.raw("B2") == "=#REF!+1" and s.get("B2") == REF and s.get("A2") == REF and s.get("C2") == REF
    s.set("B2", "=A4*2")
    assert (s.get("A2"), s.get("C2")) == (10, 11)


def test_invalid_arguments_and_grid_limits():
    s = sheet_with(A1=1, B2="=A1", A9998="=A9999+1", ZY1=7)
    before = snapshot(s)
    for method, args in [("insert_rows", (0,)), ("insert_rows", (10000,)), ("delete_rows", (0,)), ("insert_rows", (1, 0)),
                         ("delete_rows", (1, -1)), ("insert_rows", ("1",)), ("insert_rows", (1.0,)), ("delete_rows", (1, 1.5)),
                         ("insert_cols", ("AAA",)), ("insert_cols", ("",)), ("delete_cols", ("A1",)), ("insert_cols", (1,)),
                         ("delete_cols", ("A", 0)), ("insert_cols", ("B", "2")), ("delete_rows", (None,))]:
        with pytest.raises(ValueError):
            getattr(s, method)(*args)
    with pytest.raises(ValueError):
        s.insert_rows(5, 2)
    with pytest.raises(ValueError):
        s.insert_cols("C", 2)
    assert snapshot(s) == before
    s.insert_cols("ZZ")
    assert snapshot(s) == before
    s.insert_rows(9999)
    assert s.raw("A9998") == "=#REF!+1" and s.get("A9998") == REF and s.raw("B2") == "=A1" and s.get("ZY1") == 7
    s.delete_rows(9990, 500)
    s.delete_cols("ZY", 5)
    assert s.cells() == ["A1", "B2"]


def test_reversed_ranges():
    s = sheet_with(A1=1, B1=2, A2=4, B2=8, D1="=SUM(B2:A1)", D2="=SUM(A2:B1)", D3="=sum(b1:a2)", D4="=COUNT(A2:A1)", D5="=MAX(B1:A1)")
    assert [s.get(f"D{row}") for row in range(1, 6)] == [15, 15, 15, 2, 2]
    assert s.precedents("D2") == ["A1", "B1", "A2", "B2"] and s.dependents("B2") == ["D1", "D2", "D3"]
    assert s.raw("D1") == "=SUM(B2:A1)" and s.raw("D3") == "=sum(b1:a2)"
    s.set("B2", "=SUM(C3:A1)")
    assert s.get("B2") == CYCLE and s.get("D1") == CYCLE and s.get("D4") == 2
    s.set("B2", 8)
    s.insert_rows(5)
    assert s.raw("D1") == "=SUM(B2:A1)" and s.raw("D3") == "=sum(b1:a2)"
    s.insert_rows(2)
    assert s.raw("D1") == "=SUM(A1:B3)" and s.raw("D3") == "=SUM(A1:B3)" and s.raw("D4") == "=sum(A1:B3)"
    assert s.raw("D5") == "=COUNT(A1:A3)" and s.raw("D7") == "=MAX(B1:A1)"
    assert [s.get(r) for r in ("D1", "D3", "D4", "D5", "D7")] == [15, 15, 15, 2, 2]


def test_edits_compose():
    s = sheet_with(A1=1, A2=2, A3=3, B1="=A1+A2+A3", B2="=SUM(A1:A3)", B3="=B1&B2", C1="=IF(A3>2, B2, A1)")
    before = snapshot(s)
    s.insert_rows(2, 3)
    s.delete_rows(2, 3)
    s.insert_cols("B", 2)
    s.delete_cols("B", 2)
    s.insert_cols("A")
    s.insert_rows(1)
    s.delete_cols("A")
    s.delete_rows(1)
    assert snapshot(s) == before
