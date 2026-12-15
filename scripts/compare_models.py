"""Compare a newly trained model with the current one on the tune bugs.

Usage: .venv/bin/python scripts/compare_models.py --current data/models/a \
           --new data/models/b-seed7 data/models/b-seed8 data/models/b-seed9

One training run can win by luck, so each side can be several runs of the same
settings with different seeds. Their scores are averaged per bug. The gain is
then given with a 95% range over bugs: if the range includes zero, the new
settings are not clearly better.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.embed import Embeddings  # noqa: E402
from scripts.evaluate import BUGS, KEY, SPLIT, confidence_range, document_text, evaluate  # noqa: E402


def average_runs(runs):
    """Average the scores of several runs, bug by bug."""
    return [sum(values) / len(values) for values in zip(*runs, strict=True)]


def gain(current, new):
    """Return the mean gain of new over current and its 95% range. Both hold one score per bug."""
    differences = [b - a for a, b in zip(current, new, strict=True)]
    return sum(differences) / len(differences), *confidence_range(differences)


def main():
    parser = argparse.ArgumentParser(description='Compare two sets of models on the tune bugs.')
    parser.add_argument('--current', nargs='+', required=True, help='model folders of the current settings')
    parser.add_argument('--new', nargs='+', required=True, help='model folders of the new settings')
    args = parser.parse_args()

    with BUGS.open() as file:
        bugs = {bug['number']: bug for bug in map(json.loads, file)}
    with KEY.open() as file:
        key = {entry['number']: entry for entry in map(json.loads, file)}
    split = json.loads(SPLIT.read_text())
    numbers = sorted(n for n in bugs if split[str(n)] == 'tune')
    documents = {n: document_text(bug) for n, bug in bugs.items()}

    averages = []
    for models in (args.current, args.new):
        runs = []
        for model in models:
            recalls, hits, _ = evaluate(Embeddings(documents, model).search, bugs, key, numbers, True)
            print(f'{model}: Recall@5 {sum(recalls) / len(recalls):.3f}, File hit@10 {sum(hits) / len(hits):.3f}',
                  flush=True)
            runs.append((recalls, hits))
        averages.append([average_runs(values) for values in zip(*runs)])
    for name, current, new in zip(('Recall@5', 'File hit@10'), *averages):
        mean, low, high = gain(current, new)
        print(f'{name}: {sum(current) / len(current):.3f} to {sum(new) / len(new):.3f}, '
              f'gain {mean:+.3f} (95% range {low:+.3f} to {high:+.3f})')


if __name__ == '__main__':
    main()
