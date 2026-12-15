# Experiments

Every search method measured so far. Choices are made on `tune` (bugs from
July to December 2025) and `test` (2026 bugs) is run once at the end of each
step. Numbers in brackets are 95% bootstrap ranges. See [method](method.md)
for how the scores are computed.

## Results on test

| Method | Recall@5 | File hit@10 |
|---|---|---|
| Newest bugs (ignores the text) | 0.011 (0.004 to 0.019) | 0.022 (0.011 to 0.034) |
| BM25 keyword search | 0.201 (0.174 to 0.231) | 0.406 (0.367 to 0.445) |
| Embedding search | 0.237 (0.207 to 0.267) | 0.421 (0.382 to 0.459) |
| BM25 and embeddings mixed | 0.269 (0.237 to 0.304) | 0.482 (0.444 to 0.524) |
| Fine-tuned embeddings | 0.301 (0.265 to 0.335) | 0.482 (0.444 to 0.519) |
| Fine-tuned embeddings mixed with BM25 | 0.297 (0.265 to 0.333) | 0.498 (0.458 to 0.535) |
| Fine-tuned embeddings, files named in the report first | 0.301 (0.265 to 0.335) | 0.559 (0.521 to 0.596) |

## BM25

```bash
python3 scripts/evaluate.py --method bm25 --part test
```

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

## Files named in the report

```bash
.venv/bin/python scripts/evaluate.py --method embed --model data/models/minilm-airflow --part test --report-files
```

Many reports paste a traceback that names Airflow files. With
`--report-files`, up to 5 of them (the last one named first, as in a Python
traceback that is where the error was raised) go before the files guessed from
past fixes. Only file suggestions change, so Recall@5 stays the same.

| On | File hit@10 without | With |
|---|---|---|
| `tune` | 0.407 (0.363 to 0.454) | 0.472 (0.428 to 0.521) |
| `test` | 0.482 (0.444 to 0.519) | 0.559 (0.521 to 0.596) |

On `test` the two ranges do not overlap. Not tried yet: a different number of
named files, or skipping files that almost every traceback passes through,
such as `airflow/utils/session.py`.

## Answering only when sure

The same command also prints how often a right file is in the top 10 when
only the most confident bugs are answered. A bug is more confident if its
report names Airflow files, and then the more of its top 5 past bugs whose
fixes changed the same file. Fine-tuned embeddings with files named in the
report:

| Bugs answered | File hit@10 on `tune` | On `test` |
|---|---|---|
| 25% most confident | 0.648 | 0.798 |
| 50% | 0.574 | 0.718 |
| 75% | 0.537 | 0.639 |
| All | 0.472 | 0.559 |

So the score does separate likely right answers from likely wrong ones. Not
done yet: confidence ranges for these rows, and a better order for bugs with
equal confidence (they keep date order now).

## Confidence levels in the demo

```bash
.venv/bin/python scripts/confidence_levels.py --model data/models/minilm-airflow --part tune
```

How similar the best past bug is turned out to be a good sign of a right
answer, so the demo uses it to say how far to trust each answer. The limits
were picked on `tune`:

| Level | Rule | File hit@10 on `tune` | Bugs |
|---|---|---|---|
| Good match | the report names Airflow files, or similarity is at least 0.8 | 0.644 (0.569 to 0.713) | 37% |
| Possible match | similarity is at least 0.7 | 0.434 (0.362 to 0.510) | 45% |
| Not sure | similarity is at least 0.4 | 0.211 (0.118 to 0.303) | 18% |
| No match | anything lower | no bugs | 0% |

These numbers may be a little too good, because the same bugs were used to
pick the limits. The levels are not measured on `test` yet.

## The model in the browser

The demo uses the fine-tuned model with 8-bit weights (23 MB instead of 90 MB)
and 8-bit bug vectors. On `tune`, the JavaScript search got File hit@10 0.470,
against 0.472 for the Python one.
