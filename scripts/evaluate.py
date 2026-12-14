"""Measure how well a search method finds related bugs and the files to fix.

Usage: python3 scripts/evaluate.py --method bm25 --part test
       .venv/bin/python scripts/evaluate.py --method mix --part test

For each bug in the chosen part of the date split, the method searches all
bugs closed before it was opened. Two scores are printed, each with a 95%
confidence range:

- Recall@5: the share of a bug's related bugs (from the answer key) found in
  the top 5 results, averaged over bugs that have any.
- File hit@10: how often one of the files its fix really changed is among the
  10 files most changed by the fixes of the top 5 results.
"""
import argparse
import json
import random
import sys
from collections import Counter
from functools import partial
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.bm25 import BM25  # noqa: E402

BUGS = ROOT / 'data/processed/clean_bugs.jsonl'
KEY = ROOT / 'data/processed/answer_key.jsonl'
SPLIT = ROOT / 'data/processed/split.json'

TOP_BUGS = 5
TOP_FILES = 10
MAX_FIX_FILES = 20  # the answer key skips bigger fixes too
ROUNDS = 1000
SEED = 7

class Newest:
    """Ignore the text and return the newest bugs: the floor any search must beat."""

    def __init__(self, documents):
        self.numbers = sorted(documents, reverse=True)

    def search(self, text):
        return self.numbers


METHODS = ('bm25', 'embed', 'mix', 'newest')


def make_method(name, model):
    """Return the class for name; embed and mix use the given model."""
    if name in ('embed', 'mix'):
        # Imported here so BM25 runs without the embedding libraries.
        from scripts.embed import Embeddings
        from scripts.mix import Mix
        return partial({'embed': Embeddings, 'mix': Mix}[name], model=model)
    return {'bm25': BM25, 'newest': Newest}[name]


def query_text(bug):
    """What a user would paste: the report itself."""
    return f"{bug['clean_title']}\n{bug['clean_text']}"


def document_text(bug):
    """What a search can see about a past bug: the report and its fixes."""
    fixes = '\n'.join(f"{fix['clean_title']}\n{fix['clean_text']}" for fix in bug['fixes'])
    return f"{query_text(bug)}\n{fixes}"


def recall(found, related):
    return len(set(found) & related) / len(related)


def predict_files(found, fix_files):
    """Return files changed by the fixes of the found bugs, most changed first.

    Ties go to the file of the better-ranked bug.
    """
    counts, first_seen = Counter(), {}
    for rank, number in enumerate(found):
        for path in fix_files.get(number, []):
            counts[path] += 1
            first_seen.setdefault(path, rank)
    return sorted(counts, key=lambda path: (-counts[path], first_seen[path]))


def file_hit(predicted, true_files):
    return float(bool(set(predicted[:TOP_FILES]) & set(true_files)))


def confidence_range(values, rounds=ROUNDS, seed=SEED):
    """Return the 95% bootstrap range of the mean of values."""
    rng = random.Random(seed)
    means = sorted(sum(rng.choices(values, k=len(values))) / len(values) for _ in range(rounds))
    return means[int(rounds * 0.025)], means[int(rounds * 0.975) - 1]


def evaluate(search, bugs, key, numbers):
    """Return the per-bug recall and file hit values for the bugs in numbers."""
    fix_files = {n: entry['fix_files'] for n, entry in key.items() if len(entry['fix_files']) <= MAX_FIX_FILES}
    recalls, hits = [], []
    for number in numbers:
        opened = bugs[number]['created_at']
        found = [n for n in search(query_text(bugs[number])) if bugs[n]['closed_at'] < opened][:TOP_BUGS]
        related = {item['number'] for item in key[number]['related']}
        if related:
            recalls.append(recall(found, related))
        if fix_files.get(number):
            hits.append(file_hit(predict_files(found, fix_files), fix_files[number]))
    return recalls, hits


def report(name, values):
    low, high = confidence_range(values)
    mean = sum(values) / len(values)
    return f'{name}: {mean:.3f} (95% range {low:.3f} to {high:.3f}, {len(values)} bugs)'


def main():
    parser = argparse.ArgumentParser(description='Measure a search method on the date split.')
    parser.add_argument('--method', choices=METHODS, default='bm25')
    parser.add_argument('--model', default='sentence-transformers/all-MiniLM-L6-v2',
                        help='embedding model for embed and mix')
    parser.add_argument('--part', choices=('tune', 'test'), default='tune')
    parser.add_argument('--bugs', type=Path, default=BUGS)
    parser.add_argument('--key', type=Path, default=KEY)
    parser.add_argument('--split', type=Path, default=SPLIT)
    args = parser.parse_args()
    for path, script in ((args.bugs, 'clean_text.py'), (args.key, 'build_answer_key.py'),
                         (args.split, 'split_by_date.py')):
        if not path.exists():
            raise SystemExit(f'{path} not found. Run scripts/{script} first.')

    with args.bugs.open() as file:
        bugs = {bug['number']: bug for bug in map(json.loads, file)}
    with args.key.open() as file:
        key = {entry['number']: entry for entry in map(json.loads, file)}
    split = json.loads(args.split.read_text())

    search = make_method(args.method, args.model)({n: document_text(bug) for n, bug in bugs.items()}).search
    numbers = sorted(n for n in bugs if split[str(n)] == args.part)
    recalls, hits = evaluate(search, bugs, key, numbers)
    model = f' ({args.model})' if args.method in ('embed', 'mix') else ''
    print(f'{args.method}{model} on {args.part}')
    print(report(f'Recall@{TOP_BUGS}', recalls))
    print(report(f'File hit@{TOP_FILES}', hits))


if __name__ == '__main__':
    main()
