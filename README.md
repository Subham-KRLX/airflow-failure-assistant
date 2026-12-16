# Airflow Failure Assistant

[![Tests](https://github.com/Subham-KRLX/airflow-failure-assistant/actions/workflows/tests.yml/badge.svg)](https://github.com/Subham-KRLX/airflow-failure-assistant/actions/workflows/tests.yml)

Paste an Apache Airflow bug report or error, and get similar bugs that were
already fixed, plus the files to check first.

**[Try the live demo](https://huggingface.co/spaces/Subham-KRLX/airflow-failure-assistant)**.
It runs in your browser, so the text you paste is not sent anywhere. The first
visit downloads about 26 MB.

[![The demo showing files to check and similar fixed bugs for a Kubernetes bug](docs/demo.jpg)](https://huggingface.co/spaces/Subham-KRLX/airflow-failure-assistant)

## Why

Airflow has thousands of closed bugs, and a new error often looks like one that
was already fixed. Finding it by hand is slow, because two people rarely
describe the same problem in the same words. This project searches by meaning
and points to the code that past fixes changed.

## Results

Measured on Airflow bugs opened in 2026, which were not used for training or
for choosing settings. Each bug searches only bugs that were closed before it
was opened, as a real search would. Numbers in brackets are 95% confidence
ranges.

| Method | Recall@5 | File hit@10 |
|---|---|---|
| BM25 keyword search | 0.201 (0.174 to 0.231) | 0.406 (0.367 to 0.445) |
| Pretrained embeddings (all-MiniLM-L6-v2) | 0.237 (0.207 to 0.267) | 0.421 (0.382 to 0.459) |
| Fine-tuned embeddings | 0.301 (0.265 to 0.335) | 0.482 (0.444 to 0.519) |
| **Fine-tuned embeddings + files named in the error** | **0.301** (0.265 to 0.335) | **0.559** (0.521 to 0.596) |

- **Recall@5:** share of a bug's related past bugs found in the top 5 results
  (425 bugs that have related ones).
- **File hit@10:** how often a file the real fix changed is among the 10 files
  suggested (651 bugs whose fix changed source files).

When it answers only the 25% of test bugs it is most sure about, a right file
is in its top 10 for 0.798 of them (0.559 for all bugs). See
[answering only when sure](docs/experiments.md#answering-only-when-sure).

The demo shows one of these levels with every answer. Their limits were picked
on 2025 bugs, then measured once on the test bugs:

| Level | File hit@10 | Share of test bugs |
|---|---|---|
| Good match | 0.729 (0.681 to 0.777) | 51% |
| Possible match | 0.421 (0.360 to 0.487) | 35% |
| Not sure | 0.286 (0.198 to 0.374) | 14% |

The fine-tuned model was picked by its score on separate bugs, from July to
December 2025. The related-bug answer key is noisy (a
check of 118 pairs by title and shared files found 39% right), so Recall@5 is best used to compare
methods. File hits use the real fixes and do not depend on it.

## How it works

1. **Data:** 3,352 closed Airflow bugs fixed by a merged pull request, collected
   from GitHub, cleaned, and split by date into train, tune and test.
2. **Answer key:** two bugs count as related if their fixes changed the same
   source files (rarely changed files count more), or if one report links to
   the other.
3. **Search:** BM25, embeddings, and a mix of both with reciprocal rank fusion.
4. **Fine-tuning:** all-MiniLM-L6-v2 trained further in PyTorch on 2,186 pairs of
   related train bugs, with in-batch negatives.
5. **Files named in the error:** Airflow files a traceback names (the last one
   first, up to 5) are suggested before the files guessed from past fixes.
6. **Demo:** a plain HTML and JavaScript page runs an 8-bit copy of the model
   (23 MB instead of 90 MB) with transformers.js, so there is no server. It says
   how sure it is: good match, possible match, not sure or no match.

Details: [method](docs/method.md) and [all experiments](docs/experiments.md).

## Limits

- It is wrong often: for 44% of the test bugs, no right file was in the 10
  suggested. Use it to decide where to look first, not as the answer.
- It knows only Airflow bugs fixed by a merged pull request, up to 8 December
  2026. It does not update by itself.
- The model reads only about the first 200 words of a report.
- "Good match" is not a promise: about 1 in 4 of those answers had no right file.

## Run it

Needs Python 3.12+. The tests run without any data, and Node is needed for the
ones that check the demo page.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -t .
```

GitHub Actions runs the same tests on every push to main and every pull request.

The data and the model are not in this repository. To build them, log in to the
GitHub CLI or set `GITHUB_TOKEN`, then run these in order:

```bash
.venv/bin/python scripts/collect_issues.py --limit 10000
.venv/bin/python scripts/label_errors.py
.venv/bin/python scripts/collect_files.py
.venv/bin/python scripts/clean_text.py
.venv/bin/python scripts/build_answer_key.py
.venv/bin/python scripts/split_by_date.py
.venv/bin/python scripts/fine_tune.py --out data/models/minilm-airflow --batch-size 16
```

Measure the model, then open the demo at http://localhost:8765:

```bash
.venv/bin/python scripts/evaluate.py --method embed --model data/models/minilm-airflow --part test --report-files
.venv/bin/python scripts/export_demo.py --model data/models/minilm-airflow
python3 -m http.server 8765 --directory demo
```

New bugs are closed every day, so freshly collected data gives slightly
different numbers.

## What is where

| Folder | What it has |
|---|---|
| `scripts/` | collecting, cleaning, search, training and scoring |
| `demo/` | the demo page |
| `tests/` | unit tests, including that the page and Python give the same answers |
| `docs/` | [how the data and testing work](docs/method.md), [every experiment](docs/experiments.md) |

## License

[Apache 2.0](LICENSE). The demo model is fine-tuned from
[all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2),
which is also Apache 2.0. The bug reports come from the public
[Apache Airflow](https://github.com/apache/airflow) issue tracker.

This is a personal project. It is not part of Apache Airflow or endorsed by the
Apache Software Foundation.
