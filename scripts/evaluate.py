"""Measure how well a search method finds related bugs and the files to fix.

Usage: python3 scripts/evaluate.py --method bm25 --part test
       .venv/bin/python scripts/evaluate.py --method mix --part test

For each bug in the chosen part of the date split, the method searches all
bugs closed before it was opened. Two scores are printed, each with a 95%
confidence range:

- Recall@5: the share of a bug's related bugs (from the answer key) found in
  the top 5 results, averaged over bugs that have any.
- File hit@10: how often one of the files its fix really changed is among the
  10 files most changed by the fixes of the top 10 results.
"""
import argparse
import json
import random
import re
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

TOP_BUGS = 5  # shown as similar bugs
FILE_BUGS = 10  # their fixes pick the files
TOP_FILES = 10
MAX_FIX_FILES = 20  # the answer key skips bigger fixes too
MAX_REPORT_FILES = 5  # files named in the report that go before the guessed ones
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


ERROR_LINE = re.compile(r'^[ \t>]*(?:\w+\.)*\w*(?:Error|Exception|Exit|Interrupt)\b')


def only_traceback(text):
    """Return the first traceback up to its error line, or '' if there is none."""
    start = text.find('Traceback (most recent call last)')
    if start < 0:
        return ''
    lines = text[start:].split('\n')
    end = next((i for i, line in enumerate(lines[1:], start=2) if ERROR_LINE.match(line)), len(lines))
    return '\n'.join(lines[:end])


# An Airflow source path inside a traceback or link, after clean_text.py
# removed the part that depends on the machine.
REPORT_PATH = re.compile(r'(?<![\w-])((?:airflow|providers|task-sdk)/[\w/.-]+?\.py)\b')


def report_files(text):
    """Return Airflow files the report names, the last one named first.

    In a Python traceback the last file is where the error was raised, so it
    is the best guess.
    """
    found = []
    for path in reversed(REPORT_PATH.findall(text)):
        if path not in found:
            found.append(path)
    return found[:MAX_REPORT_FILES]


def merge_files(named, predicted):
    """Put files the report names first, then the ones guessed from past fixes."""
    return named + [path for path in predicted if path not in named]


def confidence(named, found, fix_files):
    """How sure a file suggestion is: (the report names files, top file votes).

    Files named in a traceback are strong clues. Otherwise, the more of the top
    bugs whose fixes changed the same file, the more they agree.
    """
    votes = Counter(path for number in found for path in fix_files.get(number, []))
    return (bool(named), max(votes.values(), default=0))


def accuracy_by_coverage(scored, shares=(0.25, 0.5, 0.75, 1.0)):
    """Return (share answered, accuracy) when only the most confident bugs are answered.

    scored holds (confidence, hit) pairs; ties keep their order.
    """
    ranked = [hit for _, hit in sorted(scored, key=lambda item: item[0], reverse=True)]
    result = []
    for share in shares:
        answered = ranked[:max(1, round(len(ranked) * share))]
        result.append((share, sum(answered) / len(answered)))
    return result


def file_hit(predicted, true_files):
    return float(bool(set(predicted[:TOP_FILES]) & set(true_files)))


def confidence_range(values, rounds=ROUNDS, seed=SEED):
    """Return the 95% bootstrap range of the mean of values."""
    rng = random.Random(seed)
    means = sorted(sum(rng.choices(values, k=len(values))) / len(values) for _ in range(rounds))
    return means[int(rounds * 0.025)], means[int(rounds * 0.975) - 1]


def evaluate(search, bugs, key, numbers, use_report_files=False, query=query_text):
    """Return the per-bug recall and file hit values for the bugs in numbers.

    query turns a bug into the text to search with.
    """
    fix_files = {n: entry['fix_files'] for n, entry in key.items() if len(entry['fix_files']) <= MAX_FIX_FILES}
    recalls, hits, scored = [], [], []
    for number in numbers:
        opened = bugs[number]['created_at']
        text = query(bugs[number])
        found = [n for n in search(text) if bugs[n]['closed_at'] < opened][:FILE_BUGS]
        related = {item['number'] for item in key[number]['related']}
        if related:
            recalls.append(recall(found[:TOP_BUGS], related))
        if fix_files.get(number):
            named = report_files(text) if use_report_files else []
            hits.append(file_hit(merge_files(named, predict_files(found, fix_files)), fix_files[number]))
            scored.append((confidence(named, found, fix_files), hits[-1]))
    return recalls, hits, scored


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
    parser.add_argument('--report-files', action='store_true',
                        help='suggest files named in the report first')
    parser.add_argument('--traceback-only', action='store_true',
                        help='score bugs with a traceback twice: searching with only that, and with the full report')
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
    if args.traceback_only:
        numbers = [n for n in numbers if only_traceback(query_text(bugs[n]))]
        for name, query in (('only the traceback', lambda bug: only_traceback(query_text(bug))),
                            ('the full report', query_text)):
            print(f'searching with {name}')
            print(report(f'File hit@{TOP_FILES}', evaluate(search, bugs, key, numbers, args.report_files, query)[1]))
        return
    recalls, hits, scored = evaluate(search, bugs, key, numbers, args.report_files)
    model = f' ({args.model})' if args.method in ('embed', 'mix') else ''
    files = ', report files first' if args.report_files else ''
    print(f'{args.method}{model} on {args.part}{files}')
    print(report(f'Recall@{TOP_BUGS}', recalls))
    print(report(f'File hit@{TOP_FILES}', hits))
    for share, accuracy in accuracy_by_coverage(scored):
        print(f'answering the {share:.0%} most confident bugs: File hit@{TOP_FILES} {accuracy:.3f}')


if __name__ == '__main__':
    main()
