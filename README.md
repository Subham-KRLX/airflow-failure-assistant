# Airflow Failure Assistant

A tool that will take an Apache Airflow issue or error, find similar bugs that
were already fixed, and predict which files need a fix.

**Status:** early work. The data is collected, labeled and cleaned, and the
answer key and date split are built. Search comes next.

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

## Build the answer key

```bash
python3 scripts/build_answer_key.py
```

This saves to `data/processed/answer_key.jsonl`, for each bug, the source files
its fix changed and the earlier bugs that count as related. Two bugs are related
if their fixes changed the same source files, or if one report links to the
other bug or its fix.

- Only code and config count: not tests, docs, changelogs or generated files.
- Each shared file adds `1 / number of bugs that changed it`, so a file like
  `taskinstance.py`, changed for over 100 bugs, counts for little. A pair needs
  at least 0.1, for example one shared file that 10 or fewer bugs changed.
- Fixes that change more than 20 source files are refactors and are skipped.
- A bug only gets bugs closed before it was opened, because a search at the
  time could not have found later ones.

Sharing any file at all would make about 42,000 pairs. These rules keep about 4,800.

## Split by date

```bash
python3 scripts/split_by_date.py
```

This saves to `data/processed/split.json` which set each bug belongs to, by the
date it was opened: `train` before July 2025, `tune` from July to December 2025,
and `test` from 2026. Tuning and testing both use bugs from after Airflow 3.

## Check the answer key by hand

```bash
python3 scripts/sample_review.py
```

This picks 50 test bugs and writes `data/review/answer_key_check.md`, with up to
three related bugs for each and the reason they matched. Tick the ones that
really are related, then count them:

```bash
python3 scripts/count_review.py
```

The first check, judged from titles and shared files, found 46 of the 118
related bugs right (39%):

| Why they matched | Right |
|---|---|
| One report links to the other | 4 of 4 |
| Shared files, score 0.3 or more | 17 of 34 |
| Shared files, score below 0.3 | 25 of 80 |

So the answer key is noisy: a shared file alone often links bugs that have
little to do with each other. Recall@5 below is measured against this key, so
it is best used to compare methods, not as an exact number. File hits use the
files each fix really changed, so they do not depend on the key.

## Run the tests

```bash
python3 -m unittest discover -s tests -t .
```
