"""Pick test bugs to check the answer key by hand.

Usage: python3 scripts/sample_review.py

Writes a checklist with each picked bug and its top related bugs. Tick a box
when the two bugs really are related: knowing the fix of one would help with
the other.
"""
import argparse
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUGS = ROOT / 'data/processed/clean_bugs.jsonl'
KEY = ROOT / 'data/processed/answer_key.jsonl'
SPLIT = ROOT / 'data/processed/split.json'
OUTPUT = ROOT / 'data/review/answer_key_check.md'

SAMPLE_SIZE = 50
SHOWN_ANSWERS = 3
SHOWN_FILES = 3
SEED = 5


def pick(key, split, size=SAMPLE_SIZE, seed=SEED):
    """Return a fixed random sample of test bugs that have an earlier related bug."""
    numbers = sorted(entry['number'] for entry in key if entry['related'] and split[str(entry['number'])] == 'test')
    return random.Random(seed).sample(numbers, min(size, len(numbers)))


def reason(item):
    files = [f'`{path}`' for path in item['shared_files'][:SHOWN_FILES]]
    more = len(item['shared_files']) - SHOWN_FILES
    parts = [f"score {item['score']}"]
    if files:
        parts.append('shared: ' + ', '.join(files) + (f' and {more} more' if more > 0 else ''))
    if item['linked']:
        parts.append('linked')
    return ' · '.join(parts)


def checklist(picked, key, bugs):
    """Return the checklist as Markdown."""
    key_by_number = {entry['number']: entry for entry in key}
    lines = [
        '# Answer key check',
        '',
        'Tick a box when the two bugs really are related: knowing the fix of one would help with the other.',
    ]
    for index, number in enumerate(picked, 1):
        bug = bugs[number]
        lines += ['', f"## {index}. [#{number} {bug['title']}]({bug['url']})", '']
        for item in key_by_number[number]['related'][:SHOWN_ANSWERS]:
            answer = bugs[item['number']]
            lines.append(f"- [ ] [#{item['number']} {answer['title']}]({answer['url']}) · {reason(item)}")
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser(description='Pick test bugs to check the answer key by hand.')
    parser.add_argument('--bugs', type=Path, default=BUGS)
    parser.add_argument('--key', type=Path, default=KEY)
    parser.add_argument('--split', type=Path, default=SPLIT)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    args = parser.parse_args()
    for path, script in ((args.bugs, 'clean_text.py'), (args.key, 'build_answer_key.py'),
                         (args.split, 'split_by_date.py')):
        if not path.exists():
            raise SystemExit(f'{path} not found. Run scripts/{script} first.')

    with args.bugs.open() as file:
        bugs = {bug['number']: bug for bug in map(json.loads, file)}
    with args.key.open() as file:
        key = [json.loads(line) for line in file]
    picked = pick(key, json.loads(args.split.read_text()))

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(checklist(picked, key, bugs))
    pairs = sum(min(len(entry['related']), SHOWN_ANSWERS) for entry in key if entry['number'] in set(picked))
    print(f'picked {len(picked)} test bugs with {pairs} related bugs to check')
    print(f'saved to {args.output}')


if __name__ == '__main__':
    main()
