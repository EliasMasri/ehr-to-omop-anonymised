"""
Step 2: read the needed data from the hospital database, one batch at a time.

This file only reads. It does not change anything in the source.
"""

import logging
import sqlite3
import time
from pathlib import Path

import pandas as pd

from log_setup import setup_logging

SOURCE_DB = Path(__file__).parent / "hospital_source.db"

# How many patients to read at a time. Raise this for bigger databases.
BATCH_SIZE = 250

logger = logging.getLogger(__name__)

# Finds the last patient ID in the next batch.
# DISTINCT counts a repeated patient once, so a full batch has BATCH_SIZE different patients.
BATCH_END_QUERY = """
    SELECT MAX(patient_id)
    FROM (
        SELECT DISTINCT patient_id
        FROM patient_registry
        WHERE patient_id > ?
        ORDER BY patient_id
        LIMIT ?
    )
"""

# Names, national IDs and phone numbers are left out on purpose.
# If they are never read, they can never end up in the final data.
# LEFT JOIN keeps patients even if their sex code has no match.
PATIENTS_QUERY = """
    SELECT
        p.patient_id,
        s.omop_concept_id AS gender_concept_id,
        p.birth_date
    FROM patient_registry AS p
    LEFT JOIN sex_codes AS s ON s.sex_code = p.sex_code
    WHERE p.patient_id > ? AND p.patient_id <= ?
"""

VISITS_QUERY = """
    SELECT visit_id, patient_id, admitted_on, discharged_on
    FROM hospital_visits
    WHERE patient_id > ? AND patient_id <= ?
"""

DIAGNOSES_QUERY = """
    SELECT diagnosis_id, patient_id, visit_id, icd10_code, diagnosed_on
    FROM patient_diagnoses
    WHERE patient_id > ? AND patient_id <= ?
"""


def extract_batches(last_id=0, batch_size=BATCH_SIZE):
    """
    Give back one batch at a time: patients, with all their visits and diagnoses.

    last_id is the last patient already done, so a stopped run can continue from there.
    """
    # Without this check, SQLite would create a new empty database and carry on
    if not SOURCE_DB.exists():
        raise FileNotFoundError("hospital_source.db is missing. Run make_fake_data.py first.")

    connection = sqlite3.connect(SOURCE_DB)
    batch_number = 0

    try:
        while True:
            start_time = time.perf_counter()

            batch_end = connection.execute(BATCH_END_QUERY, (last_id, batch_size)).fetchone()[0]
            if batch_end is None:  # no patients left
                break

            # parse_dates turns text like "2024-03-10" into real dates that can be added and subtracted.
            id_range = (last_id, batch_end)
            patients = pd.read_sql(PATIENTS_QUERY, connection, params=id_range, parse_dates=["birth_date"])
            visits = pd.read_sql(VISITS_QUERY, connection, params=id_range, parse_dates=["admitted_on", "discharged_on"])
            diagnoses = pd.read_sql(DIAGNOSES_QUERY, connection, params=id_range, parse_dates=["diagnosed_on"])

            batch_number += 1
            seconds = time.perf_counter() - start_time
            logger.info(
                f"Batch {batch_number}: read {len(patients)} patient rows, {len(visits)} visits "
                f"and {len(diagnoses)} diagnoses from {SOURCE_DB.name} (took {seconds:.2f}s)"
            )

            # yield hands over this batch, then waits here until the next one is needed
            yield patients, visits, diagnoses
            last_id = batch_end
    finally:
        connection.close()  # runs even if something fails


# This part only runs when you start this file directly, so I can check it alone
if __name__ == "__main__":
    setup_logging()

    total_rows = 0
    for patients, visits, diagnoses in extract_batches():
        total_rows += len(patients)

    logger.info(f"Finished: {total_rows} patient rows read from {SOURCE_DB.name}")
