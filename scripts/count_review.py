"""Count how many answers in the hand-checked answer key are right.

Usage: python3 scripts/count_review.py

Reads the ticked checklist from sample_review.py and prints the share of
related bugs that really are related, overall and by why they matched.
"""
import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKLIST = ROOT / 'data/review/answer_key_check.md'

ANSWER = re.compile(r'^- \[([ xX])\] .* · score ([0-9.]+)')
HIGH_SCORE = 0.3


def read_answers(text):
    """Return (ticked, score, linked) for each answer line in the checklist."""
    answers = []
    for line in text.splitlines():
        match = ANSWER.match(line)
        if match:
            answers.append((match.group(1) != ' ', float(match.group(2)), line.endswith('· linked')))
    return answers


def groups(answers):
    """Return the answers split by why they matched, as (name, answers) pairs."""
    linked = [a for a in answers if a[2]]
    files = [a for a in answers if not a[2]]
    return [
        ('all', answers),
        ('linked reports', linked),
        (f'shared files, score >= {HIGH_SCORE}', [a for a in files if a[1] >= HIGH_SCORE]),
        (f'shared files, score < {HIGH_SCORE}', [a for a in files if a[1] < HIGH_SCORE]),
    ]


def main():
    parser = argparse.ArgumentParser(description='Count the hand-checked answer key.')
    parser.add_argument('--checklist', type=Path, default=CHECKLIST)
    args = parser.parse_args()
    if not args.checklist.exists():
        raise SystemExit(f'{args.checklist} not found. Run scripts/sample_review.py first.')

    for name, items in groups(read_answers(args.checklist.read_text())):
        right = sum(ticked for ticked, _, _ in items)
        share = f'{right / len(items):.0%}' if items else '-'
        print(f'{name}: {right} of {len(items)} right ({share})')


if __name__ == '__main__':
    main()
