from tests.utils_for_testbook import (
    validate_quantum_program_size,
    wrap_testbook,
)
from testbook.client import TestbookNotebookClient


@wrap_testbook("thc_block_encoding", timeout_seconds=1800)
def test_notebook(tb: TestbookNotebookClient) -> None:
    # test quantum programs
    validate_quantum_program_size(
        tb.ref_pydantic("qprog_rotation"),
        expected_width=8,  # actual is 4
    )
    validate_quantum_program_size(
        tb.ref_pydantic("qprog_block_encoding"),
        expected_width=24,  # actual is 19
    )
    validate_quantum_program_size(
        tb.ref_pydantic("qprog_qpe"),
        expected_width=24,  # actual is 20
    )

    # test notebook content
    assert tb.ref("block_encoding_error") < 1e-6
    assert abs(tb.ref("e_qpe") - tb.ref("e_thc_qpe")) < tb.ref("phase_resolution")
