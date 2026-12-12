"""Build the answer key: for each bug, the earlier bugs that count as related.

Usage: python3 scripts/build_answer_key.py

Two bugs are related if their fixes changed the same source files, or if one
report links to the other bug or to its fix. A file that many bugs changed says
little, so it counts for less. Tests, docs, changelogs and generated files do
not count.
"""
import re
from collections import defaultdict
from itertools import combinations

NOT_SOURCE_FOLDERS = {'tests', 'test', 'helm-tests', 'helm_tests', 'docs', 'newsfragments', 'images', 'openapi-gen'}
NOT_SOURCE_ENDINGS = ('.rst', '.md', '.png', '.svg', '.md5sum', '.lock')
NOT_SOURCE_NAMES = ('CHANGELOG', 'RELEASE_NOTES', 'UPDATING')

# A fix that changes more source files is a refactor or a rename, not a targeted fix.
MAX_FIX_FILES = 20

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
    if name.endswith(NOT_SOURCE_ENDINGS) or '.gen.' in name:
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
