from tests.utils_for_testbook import (
    validate_quantum_program_size,
    wrap_testbook,
)
from testbook.client import TestbookNotebookClient


@wrap_testbook("encode_program_adder", timeout_seconds=120)
def test_notebook(tb: TestbookNotebookClient) -> None:
    # test quantum programs
    validate_quantum_program_size(
        tb.ref_pydantic("qprog"),
        expected_width=7,
        expected_depth=None,
        expected_cx_count=None,
    )

    # test notebook content
    cpp = tb.ref("cpp")
    assert "__qpu__ std::vector<bool> qfunc_main()" in cpp
    assert "cudaq::qvector data(49);" in cpp
