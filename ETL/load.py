"""
Step 5: save the finished OMOP tables in the final database, omop.db.

Each batch is saved completely or not at all.
Running it again updates the rows that are already there instead of adding them twice.
"""

import logging
import sqlite3
import time
from pathlib import Path

OMOP_DB = Path(__file__).parent / "omop.db"

logger = logging.getLogger(__name__)

# The first column of each table is its ID. SQLite has no date type, so dates are saved as text.
CREATE_OMOP_TABLES = """
    CREATE TABLE IF NOT EXISTS PERSON (
        person_id            INTEGER PRIMARY KEY,
        gender_concept_id    INTEGER NOT NULL,
        year_of_birth        INTEGER NOT NULL,
        month_of_birth       INTEGER,
        day_of_birth         INTEGER,
        birth_datetime       TEXT,
        race_concept_id      INTEGER NOT NULL,
        ethnicity_concept_id INTEGER NOT NULL
    );

    CREATE TABLE IF NOT EXISTS VISIT_OCCURRENCE (
        visit_occurrence_id   INTEGER PRIMARY KEY,
        person_id             INTEGER NOT NULL REFERENCES PERSON (person_id),
        visit_concept_id      INTEGER NOT NULL,
        visit_start_date      TEXT NOT NULL,
        visit_end_date        TEXT NOT NULL,
        visit_type_concept_id INTEGER NOT NULL
    );

    CREATE TABLE IF NOT EXISTS CONDITION_OCCURRENCE (
        condition_occurrence_id   INTEGER PRIMARY KEY,
        person_id                 INTEGER NOT NULL REFERENCES PERSON (person_id),
        condition_concept_id      INTEGER NOT NULL,
        condition_start_date      TEXT NOT NULL,
        condition_type_concept_id INTEGER NOT NULL,
        visit_occurrence_id       INTEGER REFERENCES VISIT_OCCURRENCE (visit_occurrence_id),
        condition_source_value    TEXT
    );
"""


def count_rows(connection, table):
    return connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def save_table(connection, table, data):
    """Add new rows, update rows whose ID is already there, and return how many were new."""
    # Turn dates into text like "2024-03-10", and missing values into None (empty in SQL)
    data = data.copy()
    for column in data.select_dtypes("datetime"):
        data[column] = data[column].dt.strftime("%Y-%m-%d")
    data = data.astype(object).where(data.notna(), None)

    id_column, *other_columns = data.columns
    question_marks = ", ".join("?" for _ in data.columns)
    # "excluded" is SQLite's name for the new row being added
    updates = ", ".join(f"{column} = excluded.{column}" for column in other_columns)

    query = f"""
        INSERT INTO {table} ({", ".join(data.columns)})
        VALUES ({question_marks})
        ON CONFLICT ({id_column}) DO UPDATE SET {updates}
    """

    rows_before = count_rows(connection, table)
    connection.executemany(query, data.itertuples(index=False, name=None))
    return count_rows(connection, table) - rows_before


def load_batch(person, visit_occurrence, condition_occurrence):
    """Save one batch. If anything fails, undo the whole batch and stop."""
    start_time = time.perf_counter()

    connection = sqlite3.connect(OMOP_DB)
    try:
        # Refuse visits and conditions that belong to a person we do not have
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(CREATE_OMOP_TABLES)

        # "with connection" saves everything at the end, or undoes it all if there is an error
        with connection:
            new_persons = save_table(connection, "PERSON", person)
            new_visits = save_table(connection, "VISIT_OCCURRENCE", visit_occurrence)
            new_conditions = save_table(connection, "CONDITION_OCCURRENCE", condition_occurrence)
    except Exception:
        logger.error("Loading failed: this whole batch was undone, so nothing from it was saved")
        raise
    finally:
        connection.close()

    seconds = time.perf_counter() - start_time
    logger.info(
        f"Loading: saved {len(person)} persons ({new_persons} new, {len(person) - new_persons} updated), "
        f"{len(visit_occurrence)} visits ({new_visits} new, {len(visit_occurrence) - new_visits} updated) and "
        f"{len(condition_occurrence)} conditions ({new_conditions} new, "
        f"{len(condition_occurrence) - new_conditions} updated), took {seconds:.3f}s"
    )


# This part only runs when you start this file directly, so I can check it alone
if __name__ == "__main__":
    from extract import extract_batches
    from log_setup import setup_logging
    from transform import transform_batch

    setup_logging()

    total_persons = 0
    for batch in extract_batches():
        person, visit_occurrence, condition_occurrence = transform_batch(*batch)
        load_batch(person, visit_occurrence, condition_occurrence)
        total_persons += len(person)

    logger.info(f"Finished: {total_persons} persons saved in {OMOP_DB.name}")
