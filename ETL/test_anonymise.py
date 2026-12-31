"""
Checks that the anonymising works.

It uses three made-up patients and a temporary links file, so it never touches
the real databases.
"""

from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

import anonymise

# Patient 1 has two visits, and patient 3 is over 89
PATIENTS = pd.DataFrame({
    "patient_id": [1, 2, 3],
    "birth_date": pd.to_datetime(["1980-05-10", "2001-12-31", "1930-07-01"]),
})
VISITS = pd.DataFrame({
    "visit_id": [11, 12, 13, 14],
    "patient_id": [1, 1, 2, 3],
    "admitted_on": pd.to_datetime(["2024-03-10", "2024-03-20", "2023-01-05", "2022-06-01"]),
    "discharged_on": pd.to_datetime(["2024-03-12", "2024-03-20", "2023-01-09", "2022-06-08"]),
})
DIAGNOSES = pd.DataFrame({
    "diagnosis_id": [21, 22, 23, 24],
    "patient_id": [1, 1, 2, 3],
    "visit_id": [11, 12, 13, 14],
    "icd10_code": ["E11", "I10", None, "J18"],
    "diagnosed_on": pd.to_datetime(["2024-03-11", "2024-03-20", "2023-01-05", "2022-06-02"]),
})
ORIGINAL = (PATIENTS, VISITS, DIAGNOSES)


def anonymise_twice():
    """Anonymise the same data two times, like running the project again. to compare the results later."""
    real_links_db = anonymise.LINKS_DB
    with TemporaryDirectory() as folder:  # deleted by itself at the end
        anonymise.LINKS_DB = Path(folder) / "test_links.db"
        first_run = anonymise.anonymise_batch(*ORIGINAL)
        second_run = anonymise.anonymise_batch(*ORIGINAL)
    anonymise.LINKS_DB = real_links_db
    return first_run, second_run


FIRST_RUN, SECOND_RUN = anonymise_twice()


def test_no_original_ids_are_left():
    for original, new in zip(ORIGINAL, FIRST_RUN):
        for column in original.columns:
            if column.endswith("_id"):
                assert not new[column].isin(original[column]).any(), f"{column} still has original IDs"


def test_rows_still_belong_to_the_same_patient():
    patients, visits, diagnoses = FIRST_RUN
    new_patient_ids = dict(zip(PATIENTS["patient_id"], patients["patient_id"]))
    new_visit_ids = dict(zip(VISITS["visit_id"], visits["visit_id"]))

    assert visits["patient_id"].tolist() == VISITS["patient_id"].map(new_patient_ids).tolist()
    assert diagnoses["patient_id"].tolist() == DIAGNOSES["patient_id"].map(new_patient_ids).tolist()
    assert diagnoses["visit_id"].tolist() == DIAGNOSES["visit_id"].map(new_visit_ids).tolist()


def test_gaps_between_dates_stay_the_same():
    # If all dates of a patient moved by the same number of days, the gaps cannot change
    patients, visits, diagnoses = FIRST_RUN
    for patient_id in PATIENTS["patient_id"]:
        their_visits = VISITS["patient_id"] == patient_id
        their_diagnoses = DIAGNOSES["patient_id"] == patient_id
        shifts = pd.concat([
            (visits["admitted_on"] - VISITS["admitted_on"])[their_visits],
            (visits["discharged_on"] - VISITS["discharged_on"])[their_visits],
            (diagnoses["diagnosed_on"] - DIAGNOSES["diagnosed_on"])[their_diagnoses],
        ])
        assert shifts.nunique() == 1, "one patient has more than one shift"
        assert shifts.iloc[0].days != 0, "the dates did not move"


def test_shift_is_never_zero_or_over_a_year():
    # The shift is random, so check many of them
    for _ in range(10_000):
        assert 1 <= abs(anonymise.random_shift()) <= 365


def test_over_89_get_the_same_birth_date():
    birth_dates = FIRST_RUN[0]["birth_date"]
    assert birth_dates[2] == pd.Timestamp(date.today().year - 90, 1, 1)


def test_second_run_gives_the_same_result():
    for first, second in zip(FIRST_RUN, SECOND_RUN):
        assert first.equals(second), "running it again changed the IDs or dates"


# This part only runs when you start this file directly
if __name__ == "__main__":
    tests = [
        test_no_original_ids_are_left,
        test_rows_still_belong_to_the_same_patient,
        test_gaps_between_dates_stay_the_same,
        test_shift_is_never_zero_or_over_a_year,
        test_over_89_get_the_same_birth_date,
        test_second_run_gives_the_same_result,
    ]
    for test in tests:
        test()  # stops here with an error if the check fails
        print(f"PASSED  {test.__name__}")
    print(f"All {len(tests)} checks passed")
