"""
Step 1: make a small fake hospital database.
Nothing in here is real. Every patient, ID and date is made up in Python.
"""

import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

DB_FILE = Path(__file__).parent / "hospital_source.db"
NUMBER_OF_PATIENTS = 1000

MALE_FIRST_NAMES = ["Adam", "Omar", "James", "Noah", "Leo"]
FEMALE_FIRST_NAMES = ["Sara", "Lina", "Maya", "Hana", "Nora"]
LAST_NAMES = ["Smith", "Haddad", "Jones", "Khoury", "Evans", "Nasser", "Brown", "Saleh"]

# Each sex code is stored with its matching OMOP concept ID
SEX_CODES = [("M", "Male", 8507), ("F", "Female", 8532)]

# ICD-10 is the international list of diagnosis codes
ICD10_CODES = [
    "I10",    # high blood pressure
    "E11",    # type 2 diabetes
    "J45",    # asthma
    "E78.5",  # high blood fats, such as cholesterol
    "D50",    # iron deficiency anaemia
    "J18",    # pneumonia
    "K21",    # acid reflux
    "N39.0",  # urinary tract infection
]

CREATE_TABLES = """
    DROP TABLE IF EXISTS sex_codes;
    DROP TABLE IF EXISTS patient_registry;
    DROP TABLE IF EXISTS hospital_visits;
    DROP TABLE IF EXISTS patient_diagnoses;

    CREATE TABLE sex_codes (
        sex_code        TEXT PRIMARY KEY,
        label           TEXT,
        omop_concept_id INTEGER
    );

    -- patient_id is not a primary key here, because I will add duplicates on purpose
    CREATE TABLE patient_registry (
        patient_id  INTEGER,
        full_name   TEXT,
        national_id TEXT,
        phone       TEXT,
        sex_code    TEXT,
        birth_date  TEXT
    );

    CREATE TABLE hospital_visits (
        visit_id      INTEGER PRIMARY KEY,
        patient_id    INTEGER,
        admitted_on   TEXT,
        discharged_on TEXT
    );

    CREATE TABLE patient_diagnoses (
        diagnosis_id INTEGER PRIMARY KEY,
        patient_id   INTEGER,
        visit_id     INTEGER,
        icd10_code   TEXT,
        diagnosed_on TEXT
    );
"""


def random_date(start, end):
    """Pick a random day between two dates."""
    days_between = (end - start).days
    return start + timedelta(days=random.randint(0, days_between))


def make_patients():
    patients = []
    for patient_id in range(1, NUMBER_OF_PATIENTS + 1):
        birth_date = random_date(date(1930, 1, 1), date(2020, 12, 31)).isoformat()

        # Real data has gaps, so about 3% of patients get no birth date
        if random.random() < 0.03:
            birth_date = None

        # Pick the sex first, so the first name matches it
        sex_code = random.choice(["M", "F"])
        first_names = MALE_FIRST_NAMES if sex_code == "M" else FEMALE_FIRST_NAMES

        patients.append((
            patient_id,
            f"{random.choice(first_names)} {random.choice(LAST_NAMES)}",
            f"FAKE-{random.randint(0, 99999999):08d}",
            f"000-{random.randint(0, 9999999):07d}",
            sex_code,
            birth_date,
        ))

    # Real data has repeats too, so copy about 2% of the patients
    duplicates = random.sample(patients, k=NUMBER_OF_PATIENTS // 50)
    return patients + duplicates


def make_visits_and_diagnoses():
    visits = []
    diagnoses = []

    for patient_id in range(1, NUMBER_OF_PATIENTS + 1):
        for _ in range(random.randint(1, 5)):
            visit_id = len(visits) + 1
            admitted_on = random_date(date(2021, 1, 1), date(2024, 12, 1))
            discharged_on = admitted_on + timedelta(days=random.randint(0, 10))
            visits.append((visit_id, patient_id, admitted_on.isoformat(), discharged_on.isoformat()))

            # Each visit gets 1 or 2 diagnoses, dated during the visit.
            # random.sample never picks the same code twice, so they are always different.
            for icd10_code in random.sample(ICD10_CODES, k=random.randint(1, 2)):
                diagnosed_on = random_date(admitted_on, discharged_on).isoformat()

                # About 2% of diagnoses will be missing their code
                if random.random() < 0.02:
                    icd10_code = None

                diagnoses.append((len(diagnoses) + 1, patient_id, visit_id, icd10_code, diagnosed_on))

    return visits, diagnoses


def main():
    random.seed(42)

    patients = make_patients()
    visits, diagnoses = make_visits_and_diagnoses()

    connection = sqlite3.connect(DB_FILE)
    connection.executescript(CREATE_TABLES)
    connection.executemany("INSERT INTO sex_codes VALUES (?, ?, ?)", SEX_CODES)
    connection.executemany("INSERT INTO patient_registry VALUES (?, ?, ?, ?, ?, ?)", patients)
    connection.executemany("INSERT INTO hospital_visits VALUES (?, ?, ?, ?)", visits)
    connection.executemany("INSERT INTO patient_diagnoses VALUES (?, ?, ?, ?, ?)", diagnoses)
    connection.commit()
    connection.close()

    print(f"Created {DB_FILE.name}")
    print(f"  patient_registry:  {len(patients)} rows")
    print(f"  hospital_visits:   {len(visits)} rows")
    print(f"  patient_diagnoses: {len(diagnoses)} rows")


if __name__ == "__main__":
    main()
