"""
the cells that injected_cells.py adds at the beginning of each notebook
"""

# 0, like the seeds in the notebooks themselves
RANDOM_SEED = 0

INJECTED_CELLS = [
    # set the random seeds, so that executing the notebook gives reproducible outputs
    #   numpy: https://stackoverflow.com/questions/58544946/how-to-set-the-fixed-random-seed-in-numpy
    #   torch: https://pytorch.org/docs/stable/notes/randomness.html
    f"""
import random

import numpy as np
import torch

random.seed({RANDOM_SEED})
np.random.seed({RANDOM_SEED})
torch.manual_seed({RANDOM_SEED})
""",
    # classiq logs "Submitting job to ..." and "Job: <url>" to stderr, which notebooks render like errors
    # so we redirect those to stdout instead
    # (importing classiq is what creates the logger's handler. before that, there's nothing to redirect)
    """
import logging
import sys

import classiq

for handler in logging.getLogger("classiq.execution.functions.util._logging").handlers:
    handler.setStream(sys.stdout)
""",
]
