"""
Step 4: replace the original IDs and move the dates.

Each patient gets one random shift, used for all their dates, so the time
between their visits stays the same.

The original IDs, new IDs and shifts are saved in private_links.db. That file
can undo the anonymisation, so it must never be shared or uploaded.
"""

import logging
import secrets
import sqlite3
import time
from datetime import date
from pathlib import Path

import pandas as pd

LINKS_DB = Path(__file__).parent / "private_links.db"
MAX_ID = 999_999_999

logger = logging.getLogger(__name__)

# Only patients have a shift, because their visits and diagnoses use the same one
CREATE_LINK_TABLES = """
    CREATE TABLE IF NOT EXISTS patient_links (
        original_id INTEGER PRIMARY KEY,
        new_id      INTEGER NOT NULL UNIQUE,
        shift_days  INTEGER NOT NULL
    );

    CREATE TABLE IF NOT EXISTS visit_links (
        original_id INTEGER PRIMARY KEY,
        new_id      INTEGER NOT NULL UNIQUE
    );

    CREATE TABLE IF NOT EXISTS diagnosis_links (
        original_id INTEGER PRIMARY KEY,
        new_id      INTEGER NOT NULL UNIQUE
    );
"""


def random_shift():
    """Pick 1 to 365 days, then pick forwards or backwards."""
    # secrets is like random, but made for privacy: its picks cannot be predicted
    days = secrets.randbelow(365) + 1
    direction = secrets.choice([1, -1])
    return days * direction


def random_id(used_ids):
    """ 
    Pick a random ID that is not used yet.

    It is random, not calculated from the original ID, so the two can only be
    matched by using private_links.db. """
    new_id = secrets.randbelow(MAX_ID) + 1
    while new_id in used_ids:
        new_id = secrets.randbelow(MAX_ID) + 1
    used_ids.add(new_id)
    return new_id


def read_links(connection, table):
    return pd.read_sql(f"SELECT * FROM {table}", connection, index_col="original_id")


def get_links(connection, table, original_ids):
    """Reuse the saved links, and make new ones for IDs that do not have one yet."""
    links = read_links(connection, table)
    used_ids = set(links["new_id"])
    has_shift = table == "patient_links"

    new_links = []
    for original_id in original_ids[~original_ids.isin(links.index)].tolist():
        link = [original_id, random_id(used_ids)]
        if has_shift:
            link.append(random_shift())
        new_links.append(link)

    # One question mark for each column in the table
    values = "?, ?, ?" if has_shift else "?, ?"
    connection.executemany(f"INSERT INTO {table} VALUES ({values})", new_links)
    return read_links(connection, table), len(new_links)


def group_over_89(birth_dates, shifted_birth_dates):
    """
      Give everyone over 89 the same birth date, so very old patients do not stand out.

      The age limit comes from the HIPAA Safe Harbor rules (US health privacy law).
    """
    # For example in 2026, a birth date of 1936-01-01 means "born in 1936 or earlier"
    oldest_year = date.today().year - 90
    over_89 = birth_dates.dt.year <= oldest_year
    return shifted_birth_dates.mask(over_89, pd.Timestamp(oldest_year, 1, 1)), over_89.sum()


def anonymise_batch(patients, visits, diagnoses):
    """Return the three tables with new IDs and shifted dates."""
    start_time = time.perf_counter()

    connection = sqlite3.connect(LINKS_DB)
    try:
        connection.executescript(CREATE_LINK_TABLES)
        patient_links, new_patients = get_links(connection, "patient_links", patients["patient_id"])
        visit_links, _ = get_links(connection, "visit_links", visits["visit_id"])
        diagnosis_links, _ = get_links(connection, "diagnosis_links", diagnoses["diagnosis_id"])
        connection.commit()  # save all the links of this batch together
    finally:
        connection.close()

    def shift_for(table):
        """Find each row's shift, using its original patient ID."""
        return pd.to_timedelta(table["patient_id"].map(patient_links["shift_days"]), unit="D")

    birth_dates, grouped = group_over_89(patients["birth_date"], patients["birth_date"] + shift_for(patients))

    patients = patients.assign(
        birth_date=birth_dates,
        patient_id=patients["patient_id"].map(patient_links["new_id"]),
    )
    visits = visits.assign(
        admitted_on=visits["admitted_on"] + shift_for(visits),
        discharged_on=visits["discharged_on"] + shift_for(visits),
        visit_id=visits["visit_id"].map(visit_links["new_id"]),
        patient_id=visits["patient_id"].map(patient_links["new_id"]),
    )
    diagnoses = diagnoses.assign(
        diagnosed_on=diagnoses["diagnosed_on"] + shift_for(diagnoses),
        diagnosis_id=diagnoses["diagnosis_id"].map(diagnosis_links["new_id"]),
        visit_id=diagnoses["visit_id"].map(visit_links["new_id"]),
        patient_id=diagnoses["patient_id"].map(patient_links["new_id"]),
    )

    seconds = time.perf_counter() - start_time
    logger.info(
        f"Anonymising: {len(patients)} patients, {new_patients} got a new ID and date shift, "
        f"{len(patients) - new_patients} reused their saved ones, {grouped} grouped as over 89 (took {seconds:.3f}s)"
    )
    return patients, visits, diagnoses


# This part only runs when you start this file directly, so I can check it alone
if __name__ == "__main__":
    from extract import extract_batches
    from log_setup import setup_logging
    from transform import clean_batch

    setup_logging()

    total_patients = 0
    for batch in extract_batches():
        patients, visits, diagnoses = anonymise_batch(*clean_batch(*batch))
        total_patients += len(patients)

    logger.info(f"Finished: {total_patients} patients anonymised (nothing is saved in omop.db yet)")
