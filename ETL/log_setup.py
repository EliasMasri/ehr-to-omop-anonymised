"""
Logging settings, shared by every step.

Every message is shown in the terminal and saved in etl.log, so we can check a run later.
An example line, from left to right:

    2026-12-28 00:01:43 | INFO | transform | Cleaning: kept 245 of 256 patient rows ...

    2026-12-28 00:01:43   when it happened
    INFO                  how serious it is:
                              INFO     everything is normal
                              WARNING  something to check, but the run continues
                              ERROR    something failed, and the run stops
    transform             which file wrote the message (here, transform.py)
    Cleaning: ...         what happened

Never log names, IDs or dates of patients. Only log counts and how long things took.
"""

import logging
from pathlib import Path

LOG_FILE = Path(__file__).parent / "etl.log"


def setup_logging():
    """Call this once, at the start of a run."""
    logging.basicConfig(
        level=logging.INFO,
        # The four parts explained at the top of this file
        format="%(asctime)s | %(levelname)s | %(module)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[
            logging.FileHandler(LOG_FILE, encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )
