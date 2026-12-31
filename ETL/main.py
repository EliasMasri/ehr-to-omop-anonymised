"""
The main file. It runs every step, from hospital_source.db to omop.db.

If a run stops halfway, run it again: it continues after the last patient it saved.
"""

import logging
import sqlite3
import time

from anonymise import LINKS_DB
from extract import extract_batches
from load import OMOP_DB, load_batch
from log_setup import setup_logging
from transform import transform_batch

# False: only load patients who are not in omop.db yet.
# True:  read everyone again, and update the patients who are already there.
START_OVER = False

logger = logging.getLogger(__name__)

# omop.db has no original IDs, so the private links show which patients are already there
LAST_ID_QUERY = """
    SELECT MAX(links.original_id), COUNT(*)
    FROM patient_links AS links
    JOIN omop.PERSON AS person ON person.person_id = links.new_id
"""


def find_last_id():
    """Return the original ID of the last patient in omop.db, and how many patients are there."""
    if not OMOP_DB.exists():  # first run
        return 0, 0
    if not LINKS_DB.exists():
        raise FileNotFoundError(
            "private_links.db is missing, so everyone would be added to omop.db a second time. "
            "Delete omop.db too, then run main.py again."
        )

    connection = sqlite3.connect(LINKS_DB)
    try:
        # ATTACH lets one query use both databases
        connection.execute("ATTACH DATABASE ? AS omop", (str(OMOP_DB),))
        last_id, already_saved = connection.execute(LAST_ID_QUERY).fetchone()
    finally:
        connection.close()
    return last_id or 0, already_saved


def run_pipeline():
    """Run every step for each batch, and return how many patients were saved."""
    last_id, already_saved = find_last_id()
    if START_OVER:
        last_id = 0
        logger.info(f"Run started: reading everyone again ({already_saved} patients are already in {OMOP_DB.name})")
    else:
        logger.info(f"Run started: {already_saved} patients are already in {OMOP_DB.name}, now loading the rest")

    saved = 0
    for batch in extract_batches(last_id):
        person, visit_occurrence, condition_occurrence = transform_batch(*batch)
        load_batch(person, visit_occurrence, condition_occurrence)
        saved += len(person)
    return saved


if __name__ == "__main__":
    setup_logging()
    start_time = time.perf_counter()

    try:
        saved = run_pipeline()
    except Exception:
        # logger.exception also writes the full error, with the line where it happened
        logger.exception("Run stopped by an error. Batches saved before it are safe. The full error is below:")
        raise SystemExit(1)  # tells the computer that the run failed

    seconds = time.perf_counter() - start_time
    logger.info(f"Run finished: {saved} patients saved in this run (took {seconds:.2f}s in total)")
