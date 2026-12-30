import numpy as np
from tests.utils_for_testbook import wrap_testbook
from testbook.client import TestbookNotebookClient


@wrap_testbook("thc_hamiltonian_factorization", timeout_seconds=600)
def test_notebook(tb: TestbookNotebookClient) -> None:
    # the Jordan-Wigner Hamiltonian reproduces the CASCI energy
    assert np.isclose(tb.ref("e_exact"), tb.ref("space.e_fci"), atol=1e-8)

    # the LCU form equals the THC Hamiltonian
    assert tb.ref("lcu_error") < 1e-10

    # the penalized fit keeps lambda small (unpenalized fits reach ~1e3 Ha)
    assert tb.ref("thc_hamiltonian.lam") < 10
