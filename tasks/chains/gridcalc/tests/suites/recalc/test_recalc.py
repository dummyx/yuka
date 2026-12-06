import pytest
from gridcalc import CellError, FormulaSyntaxError, InvalidReference, Sheet

CYCLE, DIV0, VALUE = CellError("#CYCLE!"), CellError("#DIV/0!"), CellError("#VALUE!")


def sheet_with(**cells):
    sheet = Sheet()
    for ref, raw in cells.items():
        sheet.set(ref, raw)
    return sheet


def recorded(sheet):
    log = []
    sheet.on_change(log.append)
    return log


def test_get_never_evaluates():
    s = Sheet()
    assert s.evaluations == 0
    s.set("A1", 1)
    s.set("A2", "text")
    assert s.evaluations == 0
    s.set("B1", "=A1+1")
    s.set("C1", "=SUM(A1:B1)")
    assert s.evaluations == 2
    for _ in range(5):
        assert (s.get("B1"), s.get("C1"), s.get("A1"), s.get("Z9")) == (2, 3, 1, None)
    assert s.evaluations == 2 and isinstance(s.evaluations, int)


def test_setting_a_formula_evaluates_it_once_each_time():
    s = sheet_with(A1=4)
    s.set("B1", "=A1*2")
    assert s.evaluations == 1
    s.set("B1", "=A1*2")
    assert s.evaluations == 2
    s.set("C1", "=B1+A1")
    assert s.evaluations == 3 and s.get("C1") == 12
    s.set("C1", 0)
    assert s.evaluations == 3 and s.get("C1") == 0


def test_only_cells_that_depend_on_the_change_are_evaluated():
    s = sheet_with(A1=1, B1="=A1+1", C1="=B1+1", D1=5, E1="=D1+1", F1="=SUM(D1:E1)")
    before = s.evaluations
    s.set("A1", 2)
    assert s.evaluations - before == 2 and (s.get("B1"), s.get("C1"), s.get("E1"), s.get("F1")) == (3, 4, 6, 11)
    s.set("D1", 6)
    assert s.evaluations - before == 4 and (s.get("C1"), s.get("E1"), s.get("F1")) == (4, 7, 13)
    s.set("Z1", 100)
    assert s.evaluations - before == 4


def test_diamond_is_evaluated_once_and_in_dependency_order():
    s = sheet_with(A1=1, B1="=A1+1", C1="=A1*2", D1="=B1+C1", E1="=D1+A1", F1="=E1&D1")
    log = recorded(s)
    before = s.evaluations
    s.set("A1", 5)
    assert s.evaluations - before == 5
    assert log == [{"A1": (1, 5), "B1": (2, 6), "C1": (2, 10), "D1": (4, 16), "E1": (5, 21), "F1": ("54", "2116")}]


def test_unchanged_values_stop_the_recalculation():
    s = sheet_with(A1=5, B1="=A1>0", C1="=IF(B1, 1, 2)", D1="=C1+1")
    log = recorded(s)
    before = s.evaluations
    s.set("A1", 7)
    assert s.evaluations - before == 1 and log == [{"A1": (5, 7)}]
    s.set("A1", -1)
    assert s.evaluations - before == 4
    assert log[1:] == [{"A1": (7, -1), "B1": (True, False), "C1": (1, 2), "D1": (2, 3)}]


def test_unchanged_aggregate_stops_the_recalculation():
    s = sheet_with(A1=3, A2=9, B1="=MAX(A1:A2)", C1="=B1*2", D1="=C1+A1")
    log = recorded(s)
    before = s.evaluations
    s.set("A1", 5)
    assert s.evaluations - before == 2 and log == [{"A1": (3, 5), "D1": (21, 23)}]
    s.set("A2", 1)
    assert s.evaluations - before == 5 and log[1:] == [{"A2": (9, 1), "B1": (9, 5), "C1": (18, 10), "D1": (23, 15)}]


def test_setting_the_same_content_again():
    s = sheet_with(A1=2, B1="=A1+1", C1="=B1+1")
    log = recorded(s)
    before = s.evaluations
    s.set("A1", 2)
    assert s.evaluations == before and log == []
    s.set("B1", "=A1+1")
    assert s.evaluations == before + 1 and log == []
    s.set("B1", "=A1 + 1")
    assert s.evaluations == before + 2 and log == [] and s.raw("B1") == "=A1 + 1"
    s.set("B1", 3)
    assert s.evaluations == before + 2 and log == [] and s.get("C1") == 4


def test_a_change_of_type_is_a_change():
    s = sheet_with(A1=2, B1="=A1+0", C1="=B1&A1")
    log = recorded(s)
    before = s.evaluations
    s.set("A1", 2.0)
    assert s.evaluations - before == 2 and len(log) == 1 and sorted(log[0]) == ["A1", "B1"]
    assert all(type(old) is int and type(new) is float and old == new == 2 for old, new in log[0].values())
    s.set("A1", 2.0)
    assert s.evaluations - before == 2 and len(log) == 1


def test_clearing_and_filling_cells_notifies_with_none():
    s = sheet_with(A1=1, B1="=A1+1", C1="=1/A1")
    log = recorded(s)
    s.set("A1", None)
    assert log == [{"A1": (1, None), "B1": (2, 1), "C1": (1.0, DIV0)}] and s.get("C1") == DIV0
    s.set("A1", "x")
    assert log[1:] == [{"A1": (None, "x"), "B1": (1, VALUE), "C1": (DIV0, VALUE)}]
    s.set("D1", "=B1")
    assert log[2:] == [{"D1": (None, VALUE)}]
    s.set("D1", "")
    assert log[3:] == [{"D1": (VALUE, None)}] and s.cells() == ["A1", "B1", "C1"]


def test_precedents_and_dependents():
    s = sheet_with(A1=1, C5=2, F1="=SUM(A1:B2, c5) + IF(D1, a1, E9) + A1", G1="=A1*2", H1="=G1+1", A2="=MIN(A1:A1)")
    assert s.precedents("F1") == ["A1", "B1", "D1", "A2", "B2", "C5", "E9"]
    assert s.precedents("g1") == ["A1"] and s.precedents("A1") == [] and s.precedents("Q7") == []
    assert s.dependents("A1") == ["F1", "G1", "A2"] and s.dependents("a2") == ["F1"] and s.dependents("G1") == ["H1"]
    assert s.dependents("E9") == ["F1"] and s.dependents("H1") == [] and s.dependents("Q7") == []
    s.set("F1", "=G1")
    assert s.dependents("A1") == ["G1", "A2"] and s.dependents("G1") == ["F1", "H1"] and s.dependents("E9") == []
    s.set("G1", 3)
    assert s.dependents("A1") == ["A2"] and s.precedents("G1") == [] and s.dependents("G1") == ["F1", "H1"]
    s.set("H1", None)
    assert s.dependents("G1") == ["F1"]
    for bad in ("A0", "", None):
        with pytest.raises(InvalidReference):
            s.precedents(bad)
        with pytest.raises(InvalidReference):
            s.dependents(bad)


def test_self_and_mutual_cycles_and_their_dependents():
    s = sheet_with(A1="=A1", B1=1)
    assert s.get("A1") == CYCLE
    s.set("A2", "=B2")
    s.set("B2", "=SUM(A2:A4)+1")
    s.set("C2", "=B2+1")
    s.set("D2", "=IF(B1, 5, C2)")
    s.set("E2", "=B1+1")
    assert [s.get(r) for r in ("A2", "B2", "C2", "D2")] == [CYCLE] * 4 and s.get("E2") == 2
    s.set("A1", "=B1*3")
    assert s.get("A1") == 3 and s.get("B2") == CYCLE
    s.set("A2", 10)
    assert (s.get("A2"), s.get("B2"), s.get("C2"), s.get("D2")) == (10, 11, 12, 5)


def test_cycles_are_judged_by_the_formula_text():
    s = sheet_with(A1="=IF(TRUE, 1, A1)", A2="=IF(FALSE, B2, 1)", B2="=A2*2", C2="=B2")
    assert [s.get(r) for r in ("A1", "A2", "B2", "C2")] == [CYCLE] * 4
    s.set("A1", "=IF(TRUE, 1, A9)")
    s.set("B2", 4)
    assert (s.get("A1"), s.get("A2"), s.get("C2")) == (1, 1, 4)


def test_cycle_changes_are_notified():
    s = sheet_with(A1=5, B1="=A1+1", C1="=B1*2", D1="=A1")
    log = recorded(s)
    s.set("A1", "=C1")
    assert log == [{"A1": (5, CYCLE), "B1": (6, CYCLE), "C1": (12, CYCLE), "D1": (5, CYCLE)}]
    s.set("D1", "=A1+1")
    assert len(log) == 1
    s.set("A1", 1)
    assert log[1:] == [{"A1": (CYCLE, 1), "B1": (CYCLE, 2), "C1": (CYCLE, 4), "D1": (CYCLE, 2)}]


def test_cell_below_two_cycles_recovers_only_when_both_are_broken():
    s = sheet_with(A1="=B1", B1="=A1", A2="=B2", B2="=A2", C1="=A1+A2")
    assert s.get("C1") == CYCLE
    s.set("B1", 1)
    assert (s.get("A1"), s.get("C1"), s.get("A2")) == (1, CYCLE, CYCLE)
    s.set("B2", 2)
    assert (s.get("A2"), s.get("C1")) == (2, 3)


def test_long_dependency_chains():
    s = Sheet()
    n = 3000
    s.set("A1", 1)
    for row in range(2, n + 1):
        s.set(f"A{row}", f"=A{row - 1}+1")
    assert s.get(f"A{n}") == n and s.evaluations == n - 1
    s.set("A1", 10)
    assert s.get(f"A{n}") == n + 9 and s.evaluations == 2 * (n - 1)
    s.set("A1", f"=A{n}")
    assert s.get("A1") == CYCLE and s.get(f"A{n}") == CYCLE and s.get("A1500") == CYCLE
    s.set("A1", 0)
    assert s.get(f"A{n}") == n - 1


def test_callbacks_are_called_in_registration_order():
    s = sheet_with(A1=1, B1="=A1+1")
    calls = []
    s.on_change(lambda changes: calls.append(("first", changes)))
    s.on_change(lambda changes: calls.append(("second", changes)))
    s.set("A1", 2)
    assert calls == [("first", {"A1": (1, 2), "B1": (2, 3)}), ("second", {"A1": (1, 2), "B1": (2, 3)})]
    s.set("A1", 2)
    s.set("C9", None)
    assert len(calls) == 2
