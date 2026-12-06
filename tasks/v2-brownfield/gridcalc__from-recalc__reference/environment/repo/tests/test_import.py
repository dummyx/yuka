import gridcalc
from gridcalc import CellError, FormulaSyntaxError, InvalidReference, Sheet


def test_package_layout():
    assert issubclass(InvalidReference, ValueError) and issubclass(FormulaSyntaxError, ValueError)
    assert CellError("#DIV/0!") == CellError("#DIV/0!") != CellError("#VALUE!")
    assert str(CellError("#NAME?")) == "#NAME?" and CellError("#NAME?").code == "#NAME?"
    assert callable(Sheet)
    assert {"CellError", "FormulaSyntaxError", "InvalidReference", "Sheet"} <= set(gridcalc.__all__)
