# Airflow Failure Assistant

[![Tests](https://github.com/Subham-KRLX/airflow-failure-assistant/actions/workflows/tests.yml/badge.svg)](https://github.com/Subham-KRLX/airflow-failure-assistant/actions/workflows/tests.yml)
[![Live demo](https://img.shields.io/badge/demo-live-ff4f14)](https://huggingface.co/spaces/Subham-KRLX/airflow-failure-assistant)
[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-93c4ec)](LICENSE)

Paste an Apache Airflow error and get similar bugs that were already fixed, plus
the files to check first.

**[Open the live demo](https://huggingface.co/spaces/Subham-KRLX/airflow-failure-assistant)**

[![The demo after a search: thousands of needles, one for each past bug, point to the closest match](docs/demo.jpg)](https://huggingface.co/spaces/Subham-KRLX/airflow-failure-assistant)

- **Searches by meaning.** A small language model, fine-tuned on Airflow bugs,
  compares your error with 3,352 fixed ones.
- **Shows the fix.** Each similar bug comes with the pull request that solved it.
- **Points to code.** It lists up to 10 files, from your traceback and from what
  past fixes changed.
- **Says how sure it is.** Every answer is marked good match, possible match,
  not sure or no match.
- **Spots your own mistakes.** If the error was raised in your DAG file, it shows
  that line instead of blaming Airflow.
- **Private.** The search runs in your browser, so the text you paste is not sent
  anywhere. The first visit downloads about 31 MB.

## How to use it

There is nothing to install.

1. **Open the [live demo](https://huggingface.co/spaces/Subham-KRLX/airflow-failure-assistant)**
   and wait until it says "Ready". The first visit takes longer, because it
   downloads the model.
2. **Copy your Airflow error**, from `Traceback (most recent call last)` down to the
   last error line. Where to find it:

   | What went wrong | Where the error is |
   |---|---|
   | A task failed | In the Airflow UI, open the Dag, click the red task, then its **Logs** tab. Look near the end. |
   | The Dag does not load | Airflow 3: **Dag Import Errors** on the Home page, then **Copy stack trace**. Airflow 2: the red **Broken DAG** message above the list of DAGs. |
   | The UI shows nothing | The logs of the scheduler or worker, for example `docker compose logs airflow-scheduler`. |

   No error at hand? Click one of the real bugs below the box.
3. **Paste it in the box** and add a line about what you were doing. More detail
   gives better answers.
4. **Click "Find the fix".** The needles turn to the closest past bug, then the
   page moves down to the answer.
5. **Read how sure it is.** With "Not sure", treat the answer as a guess. With
   "Your own code", check the line it names first.
6. **Look at the similar bugs.** Each one links to its GitHub issue and to the pull
   request that fixed it, so you can see how it was solved.
7. **Open the files from the top of the list.** "Copy the list" copies all of them.

For example, the "Celery traceback" bug gives a good match, with
`celery_executor.py` first. The real fix did change that file.

If it says "No match", paste more of the error, with the last lines of the
traceback included.

## Results

On 651 Airflow bugs from 2026, a file the real fix changed was among the 10
suggested **59% of the time**, against 45% for keyword search.

| Method | File hit@10 | Recall@5 |
|---|---|---|
| BM25 keyword search | 0.450 (0.412 to 0.488) | 0.201 (0.174 to 0.231) |
| Pretrained embeddings (all-MiniLM-L6-v2) | 0.475 (0.438 to 0.515) | 0.237 (0.207 to 0.267) |
| Fine-tuned embeddings | 0.524 (0.485 to 0.564) | 0.301 (0.265 to 0.335) |
| **Fine-tuned embeddings + files named in the error** | **0.593** (0.556 to 0.631) | **0.301** (0.265 to 0.335) |

- **File hit@10:** how often a file the real fix changed is among the 10 files
  suggested (651 bugs whose fix changed source files).
- **Recall@5:** share of a bug's related past bugs found in the top 5 results
  (425 bugs that have related ones).
- Numbers in brackets are 95% confidence ranges.

The test is kept close to real use. The 2026 bugs were not used for training or
for choosing settings, and each one searches only bugs that were closed before it
was opened.

The level shown with each answer says how far to trust it:

| Level | File hit@10 | Share of test bugs |
|---|---|---|
| Good match | 0.788 (0.743 to 0.833) | 44% |
| Possible match | 0.480 (0.418 to 0.539) | 39% |
| Not sure | 0.330 (0.245 to 0.425) | 16% |

[All experiments](docs/experiments.md), including the ones that did not help.

## Limits

- **It is often wrong.** For 41% of the test bugs, no right file was in the 10
  suggested, and about 1 in 5 "good match" answers had none. Use it to decide
  where to look first, not as the answer.
- **A full report works better than only the error.** On the 63 test bugs with a
  traceback, File hit@10 was 0.810 with the full report and 0.651 with only the
  traceback. One-line errors are weaker still.
- **It does not update by itself.** It knows only Airflow bugs fixed by a merged
  pull request, up to 8 December 2026.
- **It reads only the start of a long report** (256 word pieces), so put the error
  near the top. Files named in the error are found anywhere in the text.
- **The related-bug answer key is noisy.** In a check of 118 pairs by title and
  shared files, 39% looked right, so use Recall@5 only to compare methods. File
  hits use the real fixes and do not depend on it.

## How it works

```mermaid
flowchart LR
  A[Pasted error] --> B[Clean the text]
  B --> C[Fine-tuned MiniLM]
  C --> D[10 closest fixed bugs]
  D --> E[Files their fixes changed]
  A --> F[Files named in the error]
  F --> G[Up to 10 files to check]
  E --> G
```

1. **Data:** 3,352 closed Airflow bugs fixed by a merged pull request, collected
   from GitHub, cleaned, and split by date into train, tune and test.
2. **Answer key:** two bugs count as related if their fixes changed the same
   source files (rarely changed files count more), or if one report links to
   the other.
3. **Fine-tuning:** all-MiniLM-L6-v2 trained further in PyTorch on 2,186 pairs of
   related train bugs, with in-batch negatives.
4. **Files named in the error:** Airflow files in a traceback (the last one first,
   up to 5) come before the files guessed from past fixes.
5. **Demo:** a plain HTML and JavaScript page runs an 8-bit copy of the model
   (23 MB instead of 90 MB) with transformers.js, so there is no server.

More detail: [how the data and the testing work](docs/method.md).

## Run it yourself

You need Python 3.12 or newer, and Node for the tests that check the demo page.

### Run the tests

They need no data or model.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -t .
```

### Build the data and the model

These are not in the repository. Log in to the GitHub CLI or set `GITHUB_TOKEN`,
then run these in order:

```bash
.venv/bin/python scripts/collect_issues.py --limit 10000
.venv/bin/python scripts/label_errors.py
.venv/bin/python scripts/collect_files.py
.venv/bin/python scripts/clean_text.py
.venv/bin/python scripts/build_answer_key.py
.venv/bin/python scripts/split_by_date.py
.venv/bin/python scripts/fine_tune.py --out data/models/minilm-airflow --batch-size 16
```

New bugs are closed every day, so freshly collected data gives slightly
different numbers.

### Measure it and open the demo

```bash
.venv/bin/python scripts/evaluate.py --method embed --model data/models/minilm-airflow --part test --report-files
.venv/bin/python scripts/export_demo.py --model data/models/minilm-airflow
python3 -m http.server 8765 --directory demo
```

The demo is then at http://localhost:8765.

## Project layout

| Folder | What it has |
|---|---|
| `scripts/` | collecting, cleaning, search, training and scoring |
| `demo/` | the demo page |
| `tests/` | unit tests, including that the page and Python give the same answers |
| `docs/` | [how the data and testing work](docs/method.md), [every experiment](docs/experiments.md) |

## License and credits

[Apache 2.0](LICENSE). The demo model is fine-tuned from
[all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2),
which is also Apache 2.0. The bug reports come from the public
[Apache Airflow](https://github.com/apache/airflow) issue tracker.

Built by [Subham Sangwan](https://github.com/Subham-KRLX). This is a personal
project. It is not part of Apache Airflow or endorsed by the Apache Software
Foundation.
