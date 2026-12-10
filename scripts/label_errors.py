"""Label each collected bug with the kind of error text its report contains.

Usage: python3 scripts/label_errors.py

Bugs with error text can be used as test questions: their error is what a user
would paste. Bugs without it are still useful as search results.
"""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.check_quality import has_traceback  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / 'data/raw/issues.jsonl'
OUTPUT = ROOT / 'data/processed/bugs.jsonl'

# A Python exception on its own line, e.g. "KeyError: 'x'" or
# "airflow.exceptions.AirflowException: Waiter error".
EXCEPTION_LINE = re.compile(r'^[ \t>]*(?:[A-Za-z_]\w*\.)*[A-Z]\w*(?:Error|Exception)(?::\s*\S|$)', re.M)

# An error line from an Airflow log, e.g. "{scheduler.py:42} ERROR - ..." or "[error    ] ...".
# Upper case only, so words like "--error-file" are not counted.
LOG_ERROR_LINE = re.compile(r'\}\s+(?:ERROR|CRITICAL)\s+-|\[(?:error|ERROR|CRITICAL)\s*\]|\bERROR\s+-\s')


def error_kind(text):
    """Return 'traceback', 'exception', 'log' or None, checking the richest kind first."""
    text = text or ''
    if has_traceback(text):
        return 'traceback'
    if EXCEPTION_LINE.search(text):
        return 'exception'
    if LOG_ERROR_LINE.search(text):
        return 'log'
    return None


def main():
    parser = argparse.ArgumentParser(description='Label each bug with the kind of error it contains.')
    parser.add_argument('--input', type=Path, default=INPUT)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    args = parser.parse_args()
    if not args.input.exists():
        raise SystemExit(f'{args.input} not found. Run scripts/collect_issues.py first.')

    counts = Counter()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.input.open() as source, args.output.open('w') as target:
        for line in source:
            record = json.loads(line)
            record['error_kind'] = error_kind(record['body'])
            counts[record['error_kind']] += 1
            target.write(json.dumps(record) + '\n')

    for kind in ('traceback', 'exception', 'log', None):
        print(f'{kind or "no error text"}: {counts[kind]}')
    print(f'usable as test questions: {sum(counts.values()) - counts[None]}')
    print(f'saved to {args.output}')


if __name__ == '__main__':
    main()
