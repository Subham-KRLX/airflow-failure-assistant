# Airflow Failure Assistant

A tool that will take an Apache Airflow issue or error, find similar bugs that
were already fixed, and predict which files need a fix.

**Status:** early work. The data, answer key and date split are built. BM25
keyword search, embedding search, a mix of both and a fine-tuned embedding
model are measured.

## Set up

The data scripts and BM25 need only Python 3.11+. Embedding search needs a few
libraries:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Collect the data

Needs either `GITHUB_TOKEN` or a logged-in GitHub CLI.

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

## Measure a search method

```bash
python3 scripts/evaluate.py --method bm25 --part test
```

Each bug in the chosen part searches only bugs closed before it was opened, as
a search at that time would have. The search sees past reports with their fix
titles and descriptions. Two scores are printed with a 95% bootstrap range:

- **Recall@5:** the share of a bug's related bugs found in the top 5 results.
- **File hit@10:** how often a file the fix really changed is among the 10 files
  most changed by the fixes of the top 5 results. Fixes with more than 20 source
  files are left out, as in the answer key.

Choices are made on `tune`, and `test` is run once at the end of each step.
Results on `test` (2026 bugs):

| Method | Recall@5 | File hit@10 |
|---|---|---|
| Newest bugs (ignores the text) | 0.011 (0.004 to 0.019) | 0.022 (0.011 to 0.034) |
| BM25 keyword search | 0.201 (0.174 to 0.231) | 0.406 (0.367 to 0.445) |
| Embedding search | 0.237 (0.207 to 0.267) | 0.421 (0.382 to 0.459) |
| BM25 and embeddings mixed | 0.269 (0.237 to 0.304) | 0.482 (0.444 to 0.524) |
| Fine-tuned embeddings | 0.301 (0.265 to 0.335) | 0.482 (0.444 to 0.519) |
| Fine-tuned embeddings mixed with BM25 | 0.297 (0.265 to 0.333) | 0.498 (0.458 to 0.535) |

Splitting code names such as `KubernetesPodOperator` into words was tried on
`tune` and changed the scores by less than their ranges (Recall@5 0.167 to
0.170), so BM25 keeps whole words.

## Embedding search

```bash
.venv/bin/python scripts/evaluate.py --method embed --part test
.venv/bin/python scripts/evaluate.py --method mix --part test
```

`embed` turns every bug into a vector with a small pretrained model and ranks
past bugs by cosine similarity, so a report can find a bug that describes the
same problem in other words. The vectors of past bugs are saved in
`data/cache/`, so only the first run encodes them. The model reads only the
start of a long report (256 word pieces).

`mix` combines the BM25 and embedding rankings with reciprocal rank fusion:
each bug gets `1 / (60 + rank)` from each list, so bugs near the top of both
lists come first. BM25 is good at exact names such as an operator or error
class, and embeddings at the same problem in other words.

Two small models were compared on `tune`:

| Model | Method | Recall@5 | File hit@10 |
|---|---|---|---|
| (none) | BM25 | 0.167 (0.129 to 0.207) | 0.317 (0.275 to 0.363) |
| bge-small-en-v1.5 | embed | 0.216 (0.172 to 0.261) | 0.350 (0.306 to 0.398) |
| bge-small-en-v1.5 | mix | 0.207 (0.166 to 0.250) | 0.350 (0.303 to 0.396) |
| all-MiniLM-L6-v2 | embed | 0.203 (0.164 to 0.246) | 0.347 (0.301 to 0.396) |
| all-MiniLM-L6-v2 | mix | 0.233 (0.195 to 0.276) | 0.391 (0.345 to 0.435) |

The MiniLM mix scored best, so it is the default and the one run on `test`.
The ranges of the top rows overlap, so the gap between the two models is small.

## Fine-tune the embedding model

```bash
.venv/bin/python scripts/fine_tune.py --out data/models/minilm-airflow --batch-size 16
.venv/bin/python scripts/evaluate.py --method embed --model data/models/minilm-airflow --part test
```

This trains all-MiniLM-L6-v2 further with PyTorch on 2,186 pairs from the
answer key: a `train` bug report and an earlier bug related to it. In each
batch the model must pick the right earlier bug for every report out of all
the earlier bugs in the batch (cross-entropy over cosine similarities), so the
other bugs act as wrong answers. No bug appears twice in a batch. Only `train`
bugs are used, so `tune` and `test` stay unseen.

One run: 1 epoch, batch 16, learning rate 2e-5 (batch 32 ran out of memory on
an 8 GB Mac). Results on `tune`:

| Model | Method | Recall@5 | File hit@10 |
|---|---|---|---|
| all-MiniLM-L6-v2 | embed | 0.203 (0.164 to 0.246) | 0.347 (0.301 to 0.396) |
| all-MiniLM-L6-v2 | mix | 0.233 (0.195 to 0.276) | 0.391 (0.345 to 0.435) |
| fine-tuned | embed | 0.258 (0.214 to 0.305) | 0.407 (0.363 to 0.454) |
| fine-tuned | mix | 0.249 (0.208 to 0.295) | 0.398 (0.354 to 0.444) |

The fine-tuned model alone scored best on `tune`, so it is the new choice. On
`test` it raised Recall@5 from 0.237 to 0.301 over the pretrained model. The
ranges still touch, so more tune bugs or runs would be needed to be sure of
the size of the gain. Other settings (more epochs, only the stronger pairs)
are not tried yet.

## Run the tests

```bash
.venv/bin/python -m unittest discover -s tests -t .
```
