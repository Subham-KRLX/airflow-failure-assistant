"""Clean the bugs so they can be searched and compared.

Usage: python3 scripts/clean_text.py

Adds to each bug its clean text and Airflow version, and to each fix its clean
text and changed files. The original body is kept for display.
"""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.label_errors import error_kind  # noqa: E402

INPUT = ROOT / 'data/processed/bugs.jsonl'
FILES = ROOT / 'data/raw/changed_files.json'
OUTPUT = ROOT / 'data/processed/clean_bugs.jsonl'

# Sections of Airflow's bug form that say nothing about the bug itself.
NOISE_SECTIONS = (
    'apache airflow version', 'if "other airflow', 'kubernetes version', 'official helm chart version',
    'operating system', 'versions of apache airflow providers', 'apache airflow provider versions',
    'environment', 'deployment', 'are you willing to submit', 'code of conduct', 'committer',
    'under which category',
)
# Sections worth keeping. Only their headings are removed, because every report repeats them.
USEFUL_SECTIONS = (
    'what happened', 'what you think should happen', 'what you expected to happen', 'how to reproduce',
    'anything else', 'deployment details', 'apache airflow provider(s)', 'helm chart configuration',
    'docker image customi', 'what do you see as an issue', 'solving the problem', 'body',
)
VERSION_SECTIONS = ('apache airflow version', 'if "other airflow')

HEADING = re.compile(r'^(?:#{2,4}\s+(?P<form>.+)|\*\*(?P<bold>[^*]+)\*\*(?P<rest>.*))$')
VERSION = re.compile(r'(?<![\d.])[123]\.\d+(?:\.\d+)?')
PINNED_VERSION = re.compile(r'\bapache-airflow==([123]\.\d+(?:\.\d+)?)')

# Everything below the description in Airflow's pull request form.
PR_FOOTER = re.compile(r'^(?:\*\*\^ Add meaningful|#+ .*co-author this PR|(?:\* )?Read the \*\*\[Pull Request|Make sure to mark the boxes).*', re.M | re.S)

# Applied in order: links are shortened before the leftover URLs are replaced.
REPLACEMENTS = [
    (re.compile(r'<!--.*?-->', re.S), ''),
    (re.compile(r'!\[[^\]]*\]\([^)]*\)|</?(?:img|details|summary|br|p)\b[^>]*>', re.I), ''),
    # A link to Airflow code names a file, which is a strong clue, so keep the path.
    (re.compile(r'https://github\.com/apache/airflow/blob/[^/\s]+/([^\s#)\]]+)(?:#[\w-]*)?'), r'\1'),
    (re.compile(r'\[([^\]\n]*)\]\([^)\s]*\)'), r'\1'),
    # References to other issues would give away which bugs are related.
    (re.compile(r'https://github\.com/apache/airflow/(?:issues|pull|discussions)/\d+\S*'), ''),
    (re.compile(r'(?:apache/airflow)?#\d+\b|\bGH-\d+\b'), ''),
    (re.compile(r'https?://[^\s)>\]"\']+'), '<url>'),
    (re.compile(r'\d{4}-\d\d-\d\d[T ,]+\d\d:\d\d(?::\d\d)?(?:[.,]\d+)?\s*(?:Z\b|UTC\b|[+-]\d\d:?\d\d\b)?'), '<time>'),
    (re.compile(r'\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b', re.I), '<id>'),
    (re.compile(r'\b0x[0-9a-f]+\b', re.I), '<address>'),
    (re.compile(r'\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{12,}\b'), '<id>'),
    (re.compile(r'\b(?:\d{1,3}\.){3}\d{1,3}\b'), '<ip>'),
    # Where Python was installed depends on the machine, so keep only the module path.
    (re.compile(r'(?:[A-Za-z]:)?[^\s"\'(]*/(?:site|dist)-packages/'), ''),
    (re.compile(r'(?<![\w/.])/(?:home|usr|opt|root|var|tmp|mnt|Users|private)/(?:[^\s"\'():,]+/)*([^\s"\'():,/]+)'), r'\1'),
    (re.compile(r', line \d+|(?<=\.py):\d+'), ''),
    (re.compile(r'^\s*(?:_No response_|-\s*\[[ xX]\] (?:Yes,? I am willing|I agree to follow).*)\s*$', re.M), ''),
    (re.compile(r'[ \t]+$', re.M), ''),
    (re.compile(r'\n{3,}'), '\n\n'),
]

# Airflow moved its code into separate packages in 2024 and 2025.
PACKAGE_FOLDER = re.compile(r'^(?!airflow/)[\w./-]*?src/(?=airflow)')


def normalize(text):
    """Remove markup and replace details that differ in every report."""
    text = (text or '').replace('\r\n', '\n')
    for pattern, replacement in REPLACEMENTS:
        text = pattern.sub(replacement, text)
    return text.strip()


def is_noise(section):
    return section.startswith(NOISE_SECTIONS) and not section.startswith(USEFUL_SECTIONS)


def split_sections(body):
    """Return the report as (section name, text) pairs. Text outside a section has an empty name."""
    sections = [('', [])]
    in_old_noise = False
    for line in re.sub(r'<!--.*?-->', '', (body or '').replace('\r\n', '\n'), flags=re.S).split('\n'):
        match = HEADING.match(line.strip())
        title = (match['form'] or match['bold']).strip(' *:?').lower() if match else ''
        is_form_section = title.startswith(NOISE_SECTIONS + USEFUL_SECTIONS)
        if is_form_section:
            sections.append((title, [(match['rest'] or '').lstrip(' :')]))
            # The old form (2020-2021) has bold headings, and its noise ends with the first paragraph.
            in_old_noise = bool(match['bold']) and is_noise(title)
        elif match and match['form']:
            sections.append(('', [line]))
            in_old_noise = False
        elif in_old_noise and not line.strip() and any(text.strip() for text in sections[-1][1]):
            sections.append(('', []))
            in_old_noise = False
        else:
            sections[-1][1].append(line)
    return [(name, '\n'.join(lines)) for name, lines in sections]


def clean_report(body):
    """Return the parts of a bug report that describe the bug."""
    # Some people paste their error into the wrong section, so never drop an error.
    useful = [text for name, text in split_sections(body) if not is_noise(name) or error_kind(text)]
    return normalize('\n'.join(useful))


def airflow_version(body):
    """Return the Airflow version of a report ('2.9.1' or 'main'), or None if it is not given."""
    stated = '\n'.join(text for name, text in split_sections(body) if name.startswith(VERSION_SECTIONS))
    number = VERSION.search(stated)
    if number:
        return number.group()
    if re.search(r'\b(?:main|master)\b', stated):
        return 'main'
    pinned = PINNED_VERSION.search(body or '')
    return pinned.group(1) if pinned else None


def clean_fix(text, issue_number):
    """Return a fix description without the form text and without its issue number, which would leak the answer."""
    text = normalize(PR_FOOTER.sub('', (text or '').replace('\r\n', '\n')))
    text = re.sub(rf'(?<!\d){issue_number}(?!\d)', '', text)
    text = re.sub(r'^[\s*-]*(?:closes|fixes|resolves|related)(?: to)?:?\s*$', '', text, flags=re.I | re.M)
    return re.sub(r'\n{3,}', '\n\n', text).strip(' \n-')


def normalize_path(path):
    """Give a file the same path before and after Airflow's code was moved."""
    return PACKAGE_FOLDER.sub('', path)


def clean_bug(bug, full_files):
    fixes = [
        {
            **fix,
            'clean_title': clean_fix(fix['title'], bug['number']),
            'clean_text': clean_fix(fix['body'], bug['number']),
            'files': sorted({normalize_path(path) for path in full_files.get(str(fix['number']), fix['files'])}),
        }
        for fix in bug['fixes']
    ]
    return {
        **bug,
        'clean_title': normalize(bug['title']),
        'clean_text': clean_report(bug['body']),
        'airflow_version': airflow_version(bug['body']),
        'fixes': fixes,
    }


def main():
    parser = argparse.ArgumentParser(description='Clean the text and file paths of each bug.')
    parser.add_argument('--input', type=Path, default=INPUT)
    parser.add_argument('--files', type=Path, default=FILES)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    args = parser.parse_args()
    for path, script in ((args.input, 'label_errors.py'), (args.files, 'collect_files.py')):
        if not path.exists():
            raise SystemExit(f'{path} not found. Run scripts/{script} first.')

    full_files = json.loads(args.files.read_text())
    with args.input.open() as file:
        bugs = [clean_bug(json.loads(line), full_files) for line in file]
    with args.output.open('w') as file:
        for bug in bugs:
            file.write(json.dumps(bug) + '\n')

    versions = Counter((bug['airflow_version'] or 'unknown')[0] for bug in bugs)
    before, after = (sum(len(bug[key] or '') for bug in bugs) for key in ('body', 'clean_text'))
    print(f'bugs: {len(bugs)}')
    print(f'text kept: {after / max(before, 1):.0%}')
    print(f"empty after cleaning: {sum(not bug['clean_text'] for bug in bugs)}")
    for name, key in (('1.x', '1'), ('2.x', '2'), ('3.x', '3'), ('main', 'm'), ('unknown', 'u')):
        print(f'Airflow {name}: {versions[key]}')
    print(f'saved to {args.output}')


if __name__ == '__main__':
    main()
