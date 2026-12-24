"""Classical helpers for the tensor hypercontraction (THC) notebook series.

The functions here are shared by the notebooks in this folder:

* building the electronic Hamiltonian of a water molecule in an active space,
* fitting THC factors to its two-electron integrals,
* rewriting the THC Hamiltonian as a linear combination of rotated Pauli-Z
  products, and computing its 1-norm lambda,
* building Jordan-Wigner matrices for exact-diagonalization checks.

Spin orbitals are ordered in blocks: index ``sigma * N + p`` for spatial
orbital ``p`` and spin ``sigma`` (0 for up, 1 for down). The quantum circuits
in the notebooks use the same ordering.
"""

import dataclasses

import numpy as np
import openfermion
import pyscf.ao2mo
import pyscf.gto
import pyscf.mcscf
import pyscf.scf
import scipy.optimize
import scipy.sparse

H2O_GEOMETRY = "O 0 0 0.1173; H 0 0.7572 -0.4692; H 0 -0.7572 -0.4692"


@dataclasses.dataclass(frozen=True)
class ActiveSpace:
    """Electronic Hamiltonian of an active space, in chemists' notation.

    H = e_core + sum_{pq,s} h1[p,q] a+_{ps} a_{qs}
        + 1/2 sum_{pqrs,st} eri[p,q,r,s] a+_{ps} a+_{rt} a_{st} a_{qs}
    """

    h1: np.ndarray
    eri: np.ndarray
    e_core: float
    n_electrons: int
    e_fci: float | None

    @property
    def n_orbitals(self) -> int:
        return self.h1.shape[0]


def h2o_active_space(
    n_orbitals: int, n_electrons: int, basis: str = "sto-3g", solve: bool = True
) -> ActiveSpace:
    """Runs RHF and CASCI for water and returns the active-space Hamiltonian.

    With solve=False, only the integrals are computed and e_fci is None; use it
    for active spaces too large for exact diagonalization.
    """
    # molecule and atomic-orbital basis
    mol = pyscf.gto.M(atom=H2O_GEOMETRY, basis=basis, verbose=0)
    # mean-field (Hartree-Fock) molecular orbitals
    mf = pyscf.scf.RHF(mol).run()
    # active space around the HOMO-LUMO gap; lower orbitals are a frozen core
    cas = pyscf.mcscf.CASCI(mf, n_orbitals, n_electrons)
    # one-body integrals including the core's mean field, and the constant energy
    h1, e_core = cas.get_h1eff()
    # two-body integrals (pq|rs), unpacked to a full N x N x N x N tensor
    eri = pyscf.ao2mo.restore(1, cas.get_h2eff(), n_orbitals)
    # exact ground-state energy within the active space (total, includes e_core)
    e_fci = float(cas.kernel()[0]) if solve else None
    return ActiveSpace(h1, eri, float(e_core), n_electrons, e_fci)


def thc_eri(chi: np.ndarray, zeta: np.ndarray) -> np.ndarray:
    """(pq|rs) = sum_{mu,nu} chi[p,mu] chi[q,mu] zeta[mu,nu] chi[r,nu] chi[s,nu]."""
    return np.einsum("pm,qm,mn,rn,sn->pqrs", chi, chi, zeta, chi, chi, optimize=True)


def _thc_loss_and_grad(
    x: np.ndarray, eri: np.ndarray, rank: int, penalty: float
) -> tuple[float, np.ndarray]:
    """Loss ||THC - eri||^2 + penalty * ||zeta||^2 with unit-norm THC vectors.

    The THC vectors are the normalized columns of the first n*rank entries of x,
    and zeta is the symmetric part of the remaining rank*rank entries.
    """
    n = eri.shape[0]
    raw = x[: n * rank].reshape(n, rank)
    norms = np.linalg.norm(raw, axis=0)
    chi = raw / norms
    zeta_raw = x[n * rank :].reshape(rank, rank)
    zeta = (zeta_raw + zeta_raw.T) / 2

    residual = thc_eri(chi, zeta) - eri
    loss = np.sum(residual**2) + penalty * np.sum(zeta**2)

    pair = np.einsum("pm,qm->pqm", chi, chi)
    grad_zeta = 2 * np.einsum(
        "pqrs,pqm,rsn->mn", residual, pair, pair, optimize=True
    ) + (2 * penalty * zeta)
    grad_zeta = (grad_zeta + grad_zeta.T) / 2
    # chi appears in four equivalent positions (p, q, r, s) of the THC tensor
    weighted_pair = np.einsum("rsn,mn->rsm", pair, zeta)
    grad_chi = 8 * np.einsum(
        "aqrs,qm,rsm->am", residual, chi, weighted_pair, optimize=True
    )
    # chain rule through the column normalization
    grad_raw = (grad_chi - chi * np.sum(chi * grad_chi, axis=0)) / norms
    return float(loss), np.concatenate([grad_raw.ravel(), grad_zeta.ravel()])


def fit_thc(
    eri: np.ndarray,
    rank: int,
    penalty: float = 1e-4,
    restarts: int = 5,
    seed: int = 0,
) -> tuple[np.ndarray, np.ndarray]:
    """Fits THC factors to the two-electron integrals.

    Minimizes ||THC(chi, zeta) - eri||^2 + penalty * ||zeta||^2 over unit-norm
    THC vectors chi (columns of an N x rank matrix) and a symmetric
    rank x rank matrix zeta, keeping the best of several random starts.
    The penalty keeps zeta, and therefore lambda, from blowing up.

    Returns:
        chi of shape (N, rank) with unit-norm columns, and symmetric zeta of
        shape (rank, rank).
    """
    n = eri.shape[0]
    rng = np.random.default_rng(seed)
    best: scipy.optimize.OptimizeResult | None = None
    for _ in range(restarts):
        x0 = np.concatenate(
            [rng.normal(size=n * rank), 0.01 * rng.normal(size=rank * rank)]
        )
        result = scipy.optimize.minimize(
            _thc_loss_and_grad,
            x0,
            args=(eri, rank, penalty),
            jac=True,
            method="L-BFGS-B",
            options={"maxiter": 20000, "ftol": 1e-16, "gtol": 1e-12},
        )
        if best is None or result.fun < best.fun:
            best = result
    raw = best.x[: n * rank].reshape(n, rank)
    chi = raw / np.linalg.norm(raw, axis=0)
    zeta_raw = best.x[n * rank :].reshape(rank, rank)
    return chi, (zeta_raw + zeta_raw.T) / 2


@dataclasses.dataclass(frozen=True)
class THCLCU:
    """The THC Hamiltonian as a linear combination of rotated Pauli-Z products.

    H = constant - 1/2 sum_{k,s} t[k] Z_{k,s}
        + 1/8 sum_{mu,nu,s,t} zeta[mu,nu] Z_{mu,s} Z_{nu,t}

    where Z_{k,s} = 1 - 2 n_{k,s} is the Pauli Z of the orbital u[:, k] with
    spin s, and Z_{mu,s} that of the THC vector chi[:, mu].
    """

    constant: float  # identity coefficient (energy shift), not part of lambda
    t: np.ndarray  # (N,) eigenvalues of the corrected one-body matrix T'
    u: np.ndarray  # (N, N) eigenvectors of T', one orbital per column
    chi: np.ndarray  # (N, M) unit-norm THC vectors, one per column
    zeta: np.ndarray  # (M, M) symmetric couplings between the THC vectors

    @property
    def lambda_t(self) -> float:
        return float(np.sum(np.abs(self.t)))

    @property
    def lambda_v(self) -> float:
        return float(np.sum(np.abs(self.zeta)) / 2)

    @property
    def lam(self) -> float:
        return self.lambda_t + self.lambda_v


def one_body_correction(h1: np.ndarray, eri: np.ndarray) -> np.ndarray:
    """T'_pq = h_pq - 1/2 sum_r (pr|rq) + sum_r (pq|rr)."""
    return h1 - np.einsum("prrq->pq", eri) / 2 + np.einsum("pqrr->pq", eri)


def thc_lcu(h1: np.ndarray, e_core: float, chi: np.ndarray, zeta: np.ndarray) -> THCLCU:
    """Rewrites the THC Hamiltonian as a linear combination of unitaries."""
    # one-body matrix T', including the one-body terms of the two-body part
    t_prime = one_body_correction(h1, thc_eri(chi, zeta))
    # diagonalize T' = u diag(t) u^T: each eigenvector gives one rotated Z per spin
    t, u = np.linalg.eigh(t_prime)
    # identity terms left over from substituting n = (1 - Z) / 2
    constant = e_core - np.sum(zeta) / 2 + np.sum(t)
    return THCLCU(float(constant), t, u, chi, zeta)


def givens_angles(vec: np.ndarray) -> np.ndarray:
    """Angles of the Givens rotations G_{N-2} ... G_0 that map mode 0 to vec.

    G_k rotates modes (k, k+1) as a+_k -> cos(theta_k) a+_k + sin(theta_k) a+_{k+1}.
    Applying G_0 first, then G_1, ..., gives
    a+_0 -> sum_p vec[p] a+_p for a unit vector vec.

    A general real orbital rotation needs N(N-1)/2 Givens rotations, since it
    fixes the images of all N modes. Here N-1 are enough: the circuits only use
    U Z_0 U^dagger, which depends only on the image of mode 0, i.e. on the N-1
    free parameters of a unit vector. The images of the other modes are arbitrary
    and cancel between U and U^dagger.
    """
    n = len(vec)
    angles = np.zeros(n - 1)
    for k in range(n - 2):
        angles[k] = np.arctan2(np.linalg.norm(vec[k + 1 :]), vec[k])
    angles[n - 2] = np.arctan2(vec[n - 1], vec[n - 2])
    return angles


def annihilation_operators(n_orbitals: int) -> list[scipy.sparse.csc_matrix]:
    """Jordan-Wigner matrices of a_{p,s}, listed by spin-orbital index s * N + p.

    The matrices follow OpenFermion's convention: spin orbital 0 is the most
    significant bit of the basis-state index.
    """
    n_modes = 2 * n_orbitals
    return [
        openfermion.jordan_wigner_ladder_sparse(n_modes, i, 0).tocsc()
        for i in range(n_modes)
    ]


def hamiltonian_matrix(
    h1: np.ndarray, eri: np.ndarray, e_core: float
) -> scipy.sparse.csc_matrix:
    """Jordan-Wigner matrix of the electronic Hamiltonian.

    Uses H = e_core + sum h_pq E_pq + 1/2 sum (pq|rs) (E_pq E_rs - delta_qr E_ps)
    with the spin-summed excitation operators E_pq = sum_s a+_{p,s} a_{q,s}.
    """
    n = h1.shape[0]
    a = annihilation_operators(n)
    e = [
        [sum(a[s * n + p].T @ a[s * n + q] for s in range(2)) for q in range(n)]
        for p in range(n)
    ]
    h = e_core * scipy.sparse.identity(2 ** (2 * n), format="csc")
    for p, q in np.ndindex(n, n):
        h = h + h1[p, q] * e[p][q]
        h = h - np.sum(eri[p, :, :, q].diagonal()) / 2 * e[p][q]
    for p, q, r, s in np.ndindex(n, n, n, n):
        h = h + eri[p, q, r, s] / 2 * (e[p][q] @ e[r][s])
    return h.tocsc()


def pauli_lambda(h1: np.ndarray, eri: np.ndarray, e_core: float) -> float:
    """1-norm of the Jordan-Wigner Pauli coefficients, excluding the identity."""
    n = h1.shape[0]
    one_body = np.kron(np.eye(2), h1)
    two_body = np.zeros((2 * n,) * 4)
    # 1/2 (pq|rs) a+_{p,s} a+_{r,t} a_{s,t} a_{q,s} -> two_body[ps, rt, st, qs]
    for s, t in np.ndindex(2, 2):
        two_body[
            s * n : (s + 1) * n,
            t * n : (t + 1) * n,
            t * n : (t + 1) * n,
            s * n : (s + 1) * n,
        ] = eri.transpose(0, 2, 3, 1) / 2
    qubit_op = openfermion.jordan_wigner(
        openfermion.InteractionOperator(e_core, one_body, two_body)
    )
    return float(sum(abs(c) for term, c in qubit_op.terms.items() if term))


def rotated_z(vec: np.ndarray, spin: int) -> scipy.sparse.csc_matrix:
    """Matrix of Z = 1 - 2 b+ b for the orbital b+ = sum_p vec[p] a+_p of a spin."""
    n = len(vec)
    a = annihilation_operators(n)
    b = sum(vec[p] * a[spin * n + p] for p in range(n))
    identity = scipy.sparse.identity(2 ** (2 * n), format="csc")
    return (identity - 2 * (b.T @ b)).tocsc()


def lcu_hamiltonian(lcu: THCLCU) -> scipy.sparse.csc_matrix:
    """Matrix of the THCLCU sum, built term by term, for numerical checks."""
    n, rank = lcu.chi.shape
    z_one = [rotated_z(lcu.u[:, k], 0) + rotated_z(lcu.u[:, k], 1) for k in range(n)]
    z_thc = [
        rotated_z(lcu.chi[:, m], 0) + rotated_z(lcu.chi[:, m], 1) for m in range(rank)
    ]
    h = lcu.constant * scipy.sparse.identity(2 ** (2 * n), format="csc")
    for k in range(n):
        h = h - lcu.t[k] / 2 * z_one[k]
    for mu, nu in np.ndindex(rank, rank):
        h = h + lcu.zeta[mu, nu] / 8 * (z_thc[mu] @ z_thc[nu])
    return h.tocsc()


def sector_spectral_norm(operator: scipy.sparse.spmatrix, n_electrons: int) -> float:
    """Spectral norm of a Jordan-Wigner operator restricted to the n_electrons sector."""
    sector = [x for x in range(operator.shape[0]) if bin(x).count("1") == n_electrons]
    block = operator.tocsr()[sector][:, sector].toarray()
    return float(np.linalg.norm(block, 2))


def ground_energy(hamiltonian: scipy.sparse.spmatrix, n_electrons: int) -> float:
    """Lowest eigenvalue of a Jordan-Wigner Hamiltonian matrix with n_electrons."""
    return float(
        openfermion.jw_get_ground_state_at_particle_number(hamiltonian, n_electrons)[0]
    )
