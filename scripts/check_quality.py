"""Print a short quality report of the collected bugs.

Usage: python3 scripts/check_quality.py
"""
import argparse
import json
import re
from collections import Counter
from pathlib import Path

INPUT = Path(__file__).resolve().parents[1] / 'data/raw/issues.jsonl'


def has_traceback(text):
    """Return True if the bug report contains a full Python traceback."""
    return 'Traceback (most recent call last)' in (text or '')


def fix_names_issue(record):
    """Return True if a fix mentions the number of its issue, which would leak the answer in a test."""
    number = re.compile(rf'(?<!\d){record["number"]}(?!\d)')
    return any(number.search(f"{fix['title']} {fix['body'] or ''}") for fix in record['fixes'])


def summarize(records):
    return {
        'bugs': len(records),
        'duplicates': len(records) - len({record['number'] for record in records}),
        'empty reports': sum(not (record['body'] or '').strip() for record in records),
        'with a traceback': sum(has_traceback(record['body']) for record in records),
        'fix names the issue': sum(fix_names_issue(record) for record in records),
    }


def main():
    parser = argparse.ArgumentParser(description='Check the quality of the collected bugs.')
    parser.add_argument('--input', type=Path, default=INPUT)
    args = parser.parse_args()
    if not args.input.exists():
        raise SystemExit(f'{args.input} not found. Run scripts/collect_issues.py first.')
    with args.input.open() as file:
        records = [json.loads(line) for line in file]

    for name, count in summarize(records).items():
        print(f'{name}: {count}')
    years = Counter(record['created_at'][:4] for record in records)
    tracebacks = Counter(record['created_at'][:4] for record in records if has_traceback(record['body']))
    print('\nyear  bugs  with a traceback')
    for year in sorted(years):
        print(f'{year}  {years[year]:4}  {tracebacks[year]:4}')


if __name__ == '__main__':
    main()
