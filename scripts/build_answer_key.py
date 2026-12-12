"""Build the answer key: for each bug, the earlier bugs that count as related.

Usage: python3 scripts/build_answer_key.py

Two bugs are related if their fixes changed the same source files, or if one
report links to the other bug or to its fix. A file that many bugs changed says
little, so it counts for less. Tests, docs, changelogs and generated files do
not count.

A bug only gets related bugs that were closed before it was opened, because
those are the only ones a search could have found at the time.
"""
import argparse
import json
import re
from collections import defaultdict
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / 'data/processed/clean_bugs.jsonl'
OUTPUT = ROOT / 'data/processed/answer_key.jsonl'

NOT_SOURCE_FOLDERS = {
    'tests', 'test', 'helm-tests', 'helm_tests', 'docs', 'newsfragments', 'images', 'openapi-gen', 'generated',
}
NOT_SOURCE_ENDINGS = ('.rst', '.md', '.png', '.svg', '.md5sum', '.sha256sum', '.lock')
NOT_SOURCE_NAMES = ('CHANGELOG', 'RELEASE_NOTES', 'UPDATING')

# A fix that changes more source files is a refactor or a rename, not a targeted fix.
MAX_FIX_FILES = 20

# For example one shared file that at most 10 bugs changed, or several busier ones.
MIN_SCORE = 0.1

# "#12345" or a link to an issue or pull request. Airflow numbers have at least
# 4 digits, so short numbers like "step #2" are not read as links.
REFERENCE = re.compile(r'(?:github\.com/apache/airflow/(?:issues|pull)/|(?<![\w/&])#)(\d{4,})\b')


def is_source(path):
    """Return whether a changed file is code or config, not a test, doc, changelog or generated file."""
    *folders, name = path.split('/')
    if any(folder in NOT_SOURCE_FOLDERS or folder.endswith('-docs') for folder in folders):
        return False
    if name.startswith('test_') or name.endswith('_test.py') or name == 'conftest.py':
        return False
    # Generated files, e.g. "types.gen.ts", "_generated.py" or "v2-rest-api-generated.yaml".
    if name.endswith(NOT_SOURCE_ENDINGS) or '.gen.' in name or name.split('.')[0].endswith('generated'):
        return False
    return not name.upper().startswith(NOT_SOURCE_NAMES)


def source_files(bug):
    """Return the source files changed by the fixes of a bug."""
    return {path for fix in bug['fixes'] for path in fix['files'] if is_source(path)}


def file_scores(files_by_bug):
    """Score each pair of bugs whose fixes changed the same files.

    Each shared file adds 1 / (number of bugs that changed it): a file only two
    bugs changed adds 0.5, a file changed for 100 bugs adds 0.01. Bugs with more
    than MAX_FIX_FILES source files are left out.
    """
    bugs_by_file = defaultdict(list)
    for number, files in files_by_bug.items():
        if len(files) <= MAX_FIX_FILES:
            for path in files:
                bugs_by_file[path].append(number)
    scores = defaultdict(float)
    for numbers in bugs_by_file.values():
        for pair in combinations(sorted(numbers), 2):
            scores[pair] += 1 / len(numbers)
    return dict(scores)


def linked_pairs(bugs):
    """Return the pairs of bugs where one report links to the other bug or to its fix.

    Uses the original body, because cleaning removes issue numbers.
    """
    bugs_by_number = defaultdict(set)
    for bug in bugs:
        bugs_by_number[bug['number']].add(bug['number'])
        for fix in bug['fixes']:
            bugs_by_number[fix['number']].add(bug['number'])
    pairs = set()
    for bug in bugs:
        for reference in REFERENCE.findall(bug['body'] or ''):
            for other in bugs_by_number.get(int(reference), ()):
                if other != bug['number']:
                    pairs.add(tuple(sorted((bug['number'], other))))
    return pairs


def answer_key(bugs):
    """Return, for each bug, its fix files and the earlier bugs that count as related."""
    by_number = {bug['number']: bug for bug in bugs}
    files = {number: source_files(bug) for number, bug in by_number.items()}
    scores = file_scores(files)
    links = linked_pairs(bugs)

    related = defaultdict(list)
    for pair in set(scores) | links:
        # Rounded first, because floating point adds six shares of 1/60 up to 0.0999...
        score = round(scores.get(pair, 0.0), 3)
        if score < MIN_SCORE and pair not in links:
            continue
        for question, answer in (pair, pair[::-1]):
            if by_number[answer]['closed_at'] < by_number[question]['created_at']:
                related[question].append({
                    'number': answer,
                    'score': score,
                    'shared_files': sorted(files[question] & files[answer]),
                    'linked': pair in links,
                })

    return [
        {
            'number': bug['number'],
            'created_at': bug['created_at'],
            'fix_files': sorted(files[bug['number']]),
            'related': sorted(related[bug['number']], key=lambda item: (-item['score'], item['number'])),
        }
        for bug in bugs
    ]


def main():
    parser = argparse.ArgumentParser(description='Save the related earlier bugs of each bug.')
    parser.add_argument('--input', type=Path, default=INPUT)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    args = parser.parse_args()
    if not args.input.exists():
        raise SystemExit(f'{args.input} not found. Run scripts/clean_text.py first.')

    with args.input.open() as file:
        bugs = [json.loads(line) for line in file]
    key = answer_key(bugs)
    with args.output.open('w') as file:
        for entry in key:
            file.write(json.dumps(entry) + '\n')

    answers = [item for entry in key for item in entry['related']]
    print(f'bugs: {len(key)}')
    print(f"related pairs: {len(answers)} ({sum(item['score'] >= MIN_SCORE for item in answers)} from files, "
          f"{sum(item['linked'] for item in answers)} from links)")
    print(f"bugs with an earlier related bug: {sum(bool(entry['related']) for entry in key)}")
    print(f"bugs without source files: {sum(not entry['fix_files'] for entry in key)}")
    print(f'saved to {args.output}')


if __name__ == '__main__':
    main()
