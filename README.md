# Airflow Failure Assistant

Paste an Apache Airflow bug report or error, and get similar bugs that were
already fixed, plus the files their fixes changed, which are likely the files
to fix now.

**Live demo:** https://huggingface.co/spaces/Subham-KRLX/airflow-failure-assistant

**Status:** work in progress. Search, a fine-tuned embedding model and the demo
are built. Next: measure the demo's confidence levels on the test bugs.

## Results

Measured on 684 Airflow bugs opened in 2026. Each bug searches only bugs that
were closed before it was opened, as a real search would. Numbers in brackets
are 95% confidence ranges.

| Method | Recall@5 | File hit@10 |
|---|---|---|
| BM25 keyword search | 0.201 (0.174 to 0.231) | 0.406 (0.367 to 0.445) |
| Pretrained embeddings (all-MiniLM-L6-v2) | 0.237 (0.207 to 0.267) | 0.421 (0.382 to 0.459) |
| Fine-tuned embeddings | 0.301 (0.265 to 0.335) | 0.482 (0.444 to 0.519) |
| **Fine-tuned embeddings + files named in the error** | **0.301** (0.265 to 0.335) | **0.559** (0.521 to 0.596) |

- **Recall@5:** share of a bug's related past bugs found in the top 5 results.
- **File hit@10:** how often a file the real fix changed is among the 10 files
  suggested from the top 5 results.

When it answers only the 25% of test bugs it is most sure about, a right file
is in its top 10 for 0.798 of them (0.559 for all bugs). See
[answering only when sure](docs/experiments.md#answering-only-when-sure).

The fine-tuned model was picked by its score on separate bugs, from July to
December 2025. The related-bug answer key is noisy (a hand
check found 39% of its pairs right), so Recall@5 is best used to compare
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

6. **Demo:** the page in `demo/` runs the model in the browser, so there is no
   server and pasted errors stay on the user's device. It says how sure it is:
   good match, possible match, not sure or no match.

Details: [method](docs/method.md) and [all experiments](docs/experiments.md).

## Run it

Needs Python 3.11+ and a GitHub token or a logged-in GitHub CLI for collecting.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/evaluate.py --method bm25 --part test
.venv/bin/python -m unittest discover -s tests -t .
```

To try the demo page on your machine, with Node installed for its tests:

```bash
.venv/bin/python scripts/export_demo.py --model data/models/minilm-airflow
python3 -m http.server 8765 --directory demo
```

The data is not committed. [docs/method.md](docs/method.md) lists the scripts
that build it, in order.
