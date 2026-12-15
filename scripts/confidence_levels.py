"""Check how often the file suggestions are right at each confidence level.

Usage: .venv/bin/python scripts/confidence_levels.py --model data/models/minilm-airflow --part tune

The demo shows one of these levels with every answer. The limits were picked
on the tune bugs.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.embed import MODEL, Embeddings  # noqa: E402
from scripts.evaluate import (  # noqa: E402
    BUGS, KEY, MAX_FIX_FILES, SPLIT, TOP_BUGS, confidence_range, document_text, file_hit, merge_files,
    predict_files, query_text, report_files,
)

GOOD = 0.8
POSSIBLE = 0.7
OFF_TOPIC = 0.4  # no full tune report is this far from every past bug
LEVELS = ('good', 'possible', 'unsure', 'none')


def level(named, similarity):
    """Return how far to trust an answer.

    named holds the Airflow files the report names, similarity is the cosine
    similarity of the best past bug.
    """
    if named or similarity >= GOOD:
        return 'good'
    if similarity >= POSSIBLE:
        return 'possible'
    return 'unsure' if similarity >= OFF_TOPIC else 'none'


def hits_by_level(index, bugs, key, numbers):
    """Return {level: [1.0 or 0.0 per bug]}. Each bug sees only bugs closed before it was opened."""
    fix_files = {n: entry['fix_files'] for n, entry in key.items() if len(entry['fix_files']) <= MAX_FIX_FILES}
    hits = {name: [] for name in LEVELS}
    for number in numbers:
        if not fix_files.get(number):
            continue
        text = query_text(bugs[number])
        opened = bugs[number]['created_at']
        past = [(n, score) for n, score in index.scored(text) if bugs[n]['closed_at'] < opened][:TOP_BUGS]
        named = report_files(text)
        files = merge_files(named, predict_files([n for n, _ in past], fix_files))
        hits[level(named, past[0][1])].append(file_hit(files, fix_files[number]))
    return hits


def main():
    parser = argparse.ArgumentParser(description='Measure the file suggestions at each confidence level.')
    parser.add_argument('--model', default=MODEL)
    parser.add_argument('--part', choices=('tune', 'test'), default='tune')
    args = parser.parse_args()

    with BUGS.open() as file:
        bugs = {bug['number']: bug for bug in map(json.loads, file)}
    with KEY.open() as file:
        key = {entry['number']: entry for entry in map(json.loads, file)}
    split = json.loads(SPLIT.read_text())
    index = Embeddings({n: document_text(bug) for n, bug in bugs.items()}, args.model)
    hits = hits_by_level(index, bugs, key, sorted(n for n in bugs if split[str(n)] == args.part))
    total = sum(map(len, hits.values()))
    for name, values in hits.items():
        if values:
            low, high = confidence_range(values)
            print(f'{name}: File hit@10 {sum(values) / len(values):.3f} (95% range {low:.3f} to {high:.3f}), '
                  f'{len(values)} bugs, {len(values) / total:.0%}')


if __name__ == '__main__':
    main()
