# Airflow Failure Assistant

A tool that will take a failed Apache Airflow task log, find similar solved
issues, and suggest a likely fix with links.

**Status:** early work. The data collector, a quality check and error labels exist so far.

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

## Run the tests

```bash
python3 -m unittest discover -s tests -t .
```
