# ehr-to-omop-anonymised

This is a small Python project that takes hospital records, anonymises them, and moves them into the OMOP Common Data Model, which is a standard layout for health data used in research.

I worked on a similar pipeline when I was a data analyst working with electronic health records (EHR). I rebuilt the idea from scratch here, so I have a version I can share. There is no code or data from that job in this project. All the patients are fake and made by a Python script.

## The problem

Health records are useful for research, but they can't be shared with names, IDs and real dates in them. Removing the dates completely causes another problem, because researchers often need to know how much time passed between two visits.

So in this project the dates are moved, but the time between them stays the same.

## How it works

The data is processed in batches. Each batch goes through these steps:

1. **Extract** (`extract.py`): reads the patients, visits and diagnoses from the hospital database. The original database is never changed.
2. **Clean** (`transform.py`): removes patients with no birth date and patients that are repeated.
3. **Anonymise** (`anonymise.py`): replaces the IDs and moves the dates.
4. **Rename to OMOP** (`transform.py`): changes the columns to the OMOP layout, and matches each ICD-10 diagnosis code to its OMOP concept ID.
5. **Load** (`load.py`): saves the result in the final database. If something fails, the whole batch is undone.

`main.py` runs all the steps. If a run stops halfway, the next run continues after the last patient that was saved. Each step writes what it did and how long it took in a log file, without any patient details.

## How the anonymising works

- Names, national IDs and phone numbers are never read from the source.
- Each patient, visit and diagnosis gets a new random ID.
- Each patient gets one random shift, from 1 to 365 days, forwards or backwards. It is also applied to all of their dates.
- Very old patients are rare, so their age could identify them. Everyone over 89 gets the same birth date.
- The original IDs, new IDs and shifts are kept in a separate private database, so running the project again gives the same result. With real data, that file would have to stay private, because it can undo the anonymising.

This is one of the fake patients before and after. The shift was 143 days backwards.

| | Before | After |
|---|---|---|
| Name | Leo Evans | removed |
| Patient ID | 14 | 810165926 |
| Birth date | 1955-08-21 | 1955-03-31 |
| First visit | 2021-03-01 | 2020-10-09 |
| Second visit | 2021-03-31 | 2020-11-08 |
| Days between visits | 30 | 30 |

## How to run it

I used Python 3.13. The only library you need to install is pandas, and the databases are SQLite files, so there is no server to set up. 
A SQLite viewer or editor can be used to view the .db files.

```bash
git clone https://github.com/EliasMasri/ehr-to-omop-anonymised.git
cd ehr-to-omop-anonymised/ETL
pip install -r requirements.txt
python make_fake_data.py
python main.py
```

The result is saved in `omop.db`. The fake data has 1,020 patient rows, with some repeated patients and missing values added on purpose. After cleaning, the final tables have:

| OMOP table | Rows |
|---|---|
| PERSON | 969 |
| VISIT_OCCURRENCE | 2,878 |
| CONDITION_OCCURRENCE | 4,314 |

To check that the anonymising works:

```bash
python test_anonymise.py
```

It checks that no original IDs are left, that the time between dates did not change, and that a second run gives the same result.

## Limits

- The rules are based on HIPAA, the US health privacy law, but I am not claiming that the project is HIPAA compliant. The Safe Harbor method in HIPAA only allows the year of a date to be kept. Shifted dates would need an expert to assess the risk first.
- Moving the dates also changes the season and the day of the week, so the result is not suitable for studying things like season related infections.
- It only fills three OMOP tables, and I matched the eight diagnosis codes in the fake data by hand. A real project would use the full OMOP vocabulary.
- By default, a new run only loads new patients. To update patients that were already saved, set `START_OVER = True` in `main.py`.