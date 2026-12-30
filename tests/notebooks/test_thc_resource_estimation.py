from tests.utils_for_testbook import (
    validate_quantum_program_size,
    wrap_testbook,
)
from testbook.client import TestbookNotebookClient


@wrap_testbook("thc_resource_estimation", timeout_seconds=3600)
def test_notebook(tb: TestbookNotebookClient) -> None:
    # test quantum programs
    validate_quantum_program_size(
        tb.ref_pydantic("qprog_superposition"),
        expected_width=16,  # actual is 11
    )
    validate_quantum_program_size(
        tb.ref_pydantic("qprog_alias"),
        expected_width=28,  # actual is 24
    )
    validate_quantum_program_size(
        tb.ref_pydantic("qprog_rotations"),
        expected_width=28,  # actual is 25
    )
    validate_quantum_program_size(
        tb.ref_pydantic("qprog_select"),
        expected_width=30,  # actual is 27
    )
    validate_quantum_program_size(
        tb.ref_pydantic("qprog_walk"),
        expected_width=250,  # actual is 225
    )

    # test notebook content
    assert tb.ref("superposition_error") < 1e-6
    assert tb.ref("alias_sampling_error") < 1e-6
    assert tb.ref("rotation_error") < 1e-6
    assert tb.ref("select_error") < 1e-6
    # the rotations use the phase gradient: only its preparation and the amplitude
    # amplification of PREPARE contain arbitrary rotations
    assert tb.ref("int(walk_counts['arbitrary'])") <= 30
    assert sum(tb.ref("mid_bounds")) <= tb.ref("DELTA_E")
    assert sum(tb.ref("large_bounds")) <= tb.ref("DELTA_E")
