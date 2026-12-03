#!/usr/bin/env python3
"""
usage: injected_cells.py add|remove <notebook...>

adds cells at the beginning of the notebook, so that they run before its own cells
then, removes them after the execution
"""

import sys
from typing import Callable

import nbformat

RANDOM_SEED = 0  # like the seeds in the notebooks themselves

# set the random seeds, so that executing the notebook gives reproducible outputs
#   numpy: https://stackoverflow.com/questions/58544946/how-to-set-the-fixed-random-seed-in-numpy
#   torch: https://pytorch.org/docs/stable/notes/randomness.html
RANDOM_SEED_CELL = f"""\
import random

import numpy as np
import torch

random.seed({RANDOM_SEED})
np.random.seed({RANDOM_SEED})
torch.manual_seed({RANDOM_SEED})"""

# classiq logs "Submitting job to ..." and "Job: <url>" to stderr, which notebooks render like errors
# So we redirect those to stdout instead
# (importing classiq is what creates the logger's handler. before that, there's nothing to redirect)
LOGS_TO_STDOUT_CELL = """\
import logging
import sys

import classiq

for handler in logging.getLogger("classiq.execution.functions.util._logging").handlers:
    handler.setStream(sys.stdout)"""

INJECTED_CELLS = [RANDOM_SEED_CELL, LOGS_TO_STDOUT_CELL]


def add_cells(notebook_path: str) -> None:
    notebook = nbformat.read(notebook_path, as_version=nbformat.NO_CONVERT)
    notebook.cells[:0] = map(nbformat.v4.new_code_cell, INJECTED_CELLS)
    nbformat.write(notebook, notebook_path)


# does nothing if the cells aren't there, so it's safe to call more than once
def remove_cells(notebook_path: str) -> None:
    notebook = nbformat.read(notebook_path, as_version=nbformat.NO_CONVERT)

    cells = notebook.cells
    injected = cells[: len(INJECTED_CELLS)]
    if [cell.source for cell in injected] != INJECTED_CELLS:
        return
    del cells[: len(INJECTED_CELLS)]

    # the injected cells ran first, so the notebook's own cells were counted after them
    # (they didn't run if, e.g., the execution was interrupted)
    num_executed = sum(cell.get("execution_count") is not None for cell in injected)
    for cell in cells:
        if type(cell.get("execution_count")) is int:
            cell["execution_count"] -= num_executed

    nbformat.write(notebook, notebook_path)


ACTIONS: dict[str, Callable[[str], None]] = {
    "add": add_cells,
    "remove": remove_cells,
}


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ACTIONS:
        print(f"usage: {sys.argv[0]} add|remove <notebook...>", file=sys.stderr)
        sys.exit(1)

    action = ACTIONS[sys.argv[1]]
    for path in sys.argv[2:]:
        action(path)
