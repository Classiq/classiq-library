# Quantum State Preparation

State preparation algorithms are essential building blocks in quantum simulation and optimization.
The present folder explores advanced quantum state preparation techniques, such as
Givens-rotation-based preparation of fermionic Gaussian states and block-encoding–based Gibbs state generation.
Algorithms that search for the eigenvalues or eigenstates of a given Hamiltonian,
such as variational eigensolvers, are in [`phase_estimation_and_eigensolvers`](../phase_estimation_and_eigensolvers).

- **Fermionic Gaussian state preparation** - Fermionic Gaussian states are the ground states of quadratic fermionic Hamiltonians,
  including Slater determinants (such as Hartree–Fock states and filled Fermi seas) and BCS superconducting states.
  They are widely used as initial states for simulations of electronic systems and as mean-field ansatz states.
  Following Jiang et al., the quadratic Hamiltonian is diagonalized classically, and the resulting basis transformation
  is decomposed into $O(M^2)$ Givens rotations for $M$ fermionic modes, which are then implemented as a quantum circuit
  using the Jordan–Wigner encoding.

- **Gibbs state preparation** - An important quantum primitive employed as a subroutine in higher-level algorithms,
  including quantum methods for solving semidefinite programs, Boltzmann sampling, and Metropolis-type algorithms.
  The procedure prepares a quantum thermal (Gibbs)
  state by implementing a block-encoding of the Lindbladian superoperator, which generates the open-system
  dynamics of a quantum system coupled to a thermal bath. Applying this block-encoding effectively drives
  the initial state toward thermal equilibrium, thereby producing the corresponding Gibbs state.
  The implementation relies on an operator Fourier transform combined with mid-circuit weak measurements,
  leveraging the quantum Zeno effect to enhance runtime performance and improve overall algorithmic efficiency.
