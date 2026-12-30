from tests.utils_for_testbook import (
    validate_quantum_program_size,
    wrap_testbook,
)
from testbook.client import TestbookNotebookClient


@wrap_testbook("tensor_hypercontraction", timeout_seconds=1801)
def test_notebook(tb: TestbookNotebookClient) -> None:
    # test quantum programs
    validate_quantum_program_size(
        tb.ref_pydantic("qprog_prepare_part1"),
        expected_width=140,  # actual is 117
    )

    validate_quantum_program_size(
        tb.ref_pydantic("qprog_prepare_part2"),
        expected_width=170,  # actual is 142
    )

    validate_quantum_program_size(
        tb.ref_pydantic("qprog_select"),
        expected_width=900,  # actual is 766
    )

    validate_quantum_program_size(
        tb.ref_pydantic("qprog"),
        expected_width=900,  # actual is 778
    )

    # test notebook content
    pass  # Todo
