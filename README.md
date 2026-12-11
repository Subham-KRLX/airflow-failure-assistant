# Airflow Failure Assistant

A tool that will take an Apache Airflow issue or error, find similar bugs that
were already fixed, and predict which files need a fix.

**Status:** early work. The data is collected, labeled and cleaned. Search comes next.

## Collect the data

Needs Python 3.11+ and either `GITHUB_TOKEN` or a logged-in GitHub CLI.

```bash
python3 scripts/collect_issues.py --limit 500
```

This checks the newest closed Airflow bugs and keeps those fixed by a merged pull
request. Results go to `data/raw/issues.jsonl`, which is not committed.

Airflow has over 8,600 closed bugs. Use `--limit 10000` to check them all. If the
run stops early, use the same command again and it continues where it left off.

## Check the data

```bash
python3 scripts/check_quality.py
```

This counts duplicates, empty reports, bugs with a full traceback, and fixes that
mention the number of their issue.

## Label the errors

```bash
python3 scripts/label_errors.py
```

This saves every bug to `data/processed/bugs.jsonl` with the kind of error its
report shows: a full `traceback`, a one-line Python `exception`, an Airflow `log`
error line, or none. Bugs with an error are used as test questions, because the
error is what a user would paste. All bugs stay searchable.

## Complete the file lists

```bash
python3 scripts/collect_files.py
```

The collector saves at most 50 changed files per fix. This downloads the full
list for the few fixes that changed more.

## Clean the text

```bash
python3 scripts/clean_text.py
```

This saves every bug to `data/processed/clean_bugs.jsonl`, with:

- form text removed, and times, IDs and machine paths replaced
- the Airflow version, if the report gives one
- issue numbers removed from fixes, so they cannot give away the answer
- the same path for a file before and after Airflow moved its code in 2024 and 2025

## Run the tests

```bash
python3 -m unittest discover -s tests -t .
```
