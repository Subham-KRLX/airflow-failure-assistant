"""Split the bugs into train, tune and test sets by the date they were opened.

Usage: python3 scripts/split_by_date.py

Older bugs train the model, newer ones tune it and the newest test it, as if the
tool had been built before they were reported. Run scripts/build_answer_key.py
first: the counts show how many bugs of each set have an answer to find.
"""
import argparse
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUGS = ROOT / 'data/processed/clean_bugs.jsonl'
KEY = ROOT / 'data/processed/answer_key.jsonl'
OUTPUT = ROOT / 'data/processed/split.json'

# Airflow 3 came out in April 2025, so tuning and testing both use bugs from after it.
TUNE_START = '2025-07-01'
TEST_START = '2026-01-01'
SETS = ('train', 'tune', 'test')


def split_of(created_at):
    if created_at < TUNE_START:
        return 'train'
    return 'tune' if created_at < TEST_START else 'test'


def read_lines(path):
    with path.open() as file:
        return [json.loads(line) for line in file]


def main():
    parser = argparse.ArgumentParser(description='Split the bugs by the date they were opened.')
    parser.add_argument('--bugs', type=Path, default=BUGS)
    parser.add_argument('--key', type=Path, default=KEY)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    args = parser.parse_args()
    for path, script in ((args.bugs, 'clean_text.py'), (args.key, 'build_answer_key.py')):
        if not path.exists():
            raise SystemExit(f'{path} not found. Run scripts/{script} first.')

    bugs = read_lines(args.bugs)
    split = {str(bug['number']): split_of(bug['created_at']) for bug in bugs}
    args.output.write_text(json.dumps(split, indent=1) + '\n')

    answered = {entry['number'] for entry in read_lines(args.key) if entry['related']}
    counts = Counter(split.values())
    with_error = Counter(split[str(bug['number'])] for bug in bugs if bug['error_kind'])
    with_answer = Counter(split[str(number)] for number in answered)
    for name in SETS:
        print(f'{name}: {counts[name]} bugs, {with_error[name]} with error text, '
              f'{with_answer[name]} with an earlier related bug')
    print(f'saved to {args.output}')


if __name__ == '__main__':
    main()
