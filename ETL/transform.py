"""
Step 3: get one batch ready for the final database.

Each batch is cleaned, anonymised (in anonymise.py), then changed to the OMOP layout.
Cleaning runs before the anonymise step, because that step stops with an error
if the same patient is in the batch twice.
"""

import logging
import time

import pandas as pd

from anonymise import anonymise_batch
from extract import extract_batches
from log_setup import setup_logging

logger = logging.getLogger(__name__)

# OMOP uses its own number, called a concept ID, for everything it describes
NO_CONCEPT = 0              # unknown, or no match
INPATIENT_VISIT = 9201      # the patient was admitted to hospital
FROM_HEALTH_RECORD = 32817  # the data came from an electronic health record

# Each ICD-10 code in the source data and its matching OMOP concept ID
CONDITION_CONCEPTS = {
    "I10": 320128,    # high blood pressure
    "E11": 201826,    # type 2 diabetes
    "J45": 317009,    # asthma
    "E78.5": 432867,  # high blood fats, such as cholesterol
    "D50": 436659,    # iron deficiency anaemia
    "J18": 255848,    # pneumonia
    "K21": 318800,    # acid reflux
    "N39.0": 81902,   # urinary tract infection
}


def clean_batch(patients, visits, diagnoses):
    """Remove the unusable rows and return the three tables again."""
    start_time = time.perf_counter()
    rows_before = len(patients)

    # OMOP needs a year of birth, so patients without a birth date are dropped.
    # This goes first: if one copy of a patient has a birth date, that copy is kept.
    patients = patients.dropna(subset=["birth_date"])
    no_birth_date = rows_before - len(patients)

    # Keep one row per patient
    patients = patients.drop_duplicates(subset=["patient_id"])
    repeated = rows_before - no_birth_date - len(patients)

    # Drop the visits and diagnoses of patients removed above
    visits = visits[visits["patient_id"].isin(patients["patient_id"])]
    diagnoses = diagnoses[diagnoses["patient_id"].isin(patients["patient_id"])]

    # Diagnoses with no code are kept, because the visit and date are still useful
    no_code = diagnoses["icd10_code"].isna().sum()

    seconds = time.perf_counter() - start_time
    logger.info(
        f"Cleaning: kept {len(patients)} of {rows_before} patient rows, "
        f"removed {no_birth_date} with no birth date and {repeated} repeated (took {seconds:.3f}s)"
    )
    if no_code > 0:
        logger.warning(f"Cleaning: {no_code} diagnoses have no ICD-10 code, so they are kept with concept ID 0")

    return patients, visits, diagnoses


def rename_to_omop(patients, visits, diagnoses):
    """Build the three OMOP tables from the anonymised data."""
    start_time = time.perf_counter()

    person = pd.DataFrame({
        "person_id": patients["patient_id"],
        "gender_concept_id": patients["gender_concept_id"].fillna(NO_CONCEPT).astype(int),
        "year_of_birth": patients["birth_date"].dt.year,
        "month_of_birth": patients["birth_date"].dt.month,
        "day_of_birth": patients["birth_date"].dt.day,
        "birth_datetime": patients["birth_date"],
        # OMOP needs these two columns, but our source does not have this information
        "race_concept_id": NO_CONCEPT,
        "ethnicity_concept_id": NO_CONCEPT,
    })

    visit_occurrence = pd.DataFrame({
        "visit_occurrence_id": visits["visit_id"],
        "person_id": visits["patient_id"],
        "visit_concept_id": INPATIENT_VISIT,
        "visit_start_date": visits["admitted_on"],
        "visit_end_date": visits["discharged_on"],
        "visit_type_concept_id": FROM_HEALTH_RECORD,
    })

    condition_occurrence = pd.DataFrame({
        "condition_occurrence_id": diagnoses["diagnosis_id"],
        "person_id": diagnoses["patient_id"],
        "condition_concept_id": diagnoses["icd10_code"].map(CONDITION_CONCEPTS).fillna(NO_CONCEPT).astype(int),
        "condition_start_date": diagnoses["diagnosed_on"],
        "condition_type_concept_id": FROM_HEALTH_RECORD,
        "visit_occurrence_id": diagnoses["visit_id"],
        "condition_source_value": diagnoses["icd10_code"],  # the ICD-10 code, so the match can be checked
    })

    # A code that is not in our list also gets 0, so warn about it instead of hiding it
    has_code = diagnoses["icd10_code"].notna()
    not_in_list = (has_code & ~diagnoses["icd10_code"].isin(CONDITION_CONCEPTS)).sum()
    if not_in_list > 0:
        logger.warning(
            f"Renaming to OMOP: {not_in_list} diagnoses have an ICD-10 code that is not in CONDITION_CONCEPTS, "
            f"so they are kept with concept ID 0"
        )

    seconds = time.perf_counter() - start_time
    logger.info(
        f"Renaming to OMOP: {len(person)} persons, {len(visit_occurrence)} visits "
        f"and {len(condition_occurrence)} conditions are ready to load (took {seconds:.3f}s)"
    )
    return person, visit_occurrence, condition_occurrence


def transform_batch(patients, visits, diagnoses):
    """Clean one batch, anonymise it, then change it to the OMOP layout."""
    cleaned = clean_batch(patients, visits, diagnoses)
    anonymised = anonymise_batch(*cleaned)
    return rename_to_omop(*anonymised)


# This part only runs when you start this file directly, so I can check it alone
if __name__ == "__main__":
    setup_logging()

    total_persons = 0
    for batch in extract_batches():
        person, visit_occurrence, condition_occurrence = transform_batch(*batch)
        total_persons += len(person)

    logger.info(f"Finished: {total_persons} persons ready to load (nothing is saved in omop.db yet)")
