"""Complete the list of changed files for fixes that changed many files.

Usage: python3 scripts/collect_files.py

The collector saves at most 50 files per fix. This downloads the full list for
the fixes that reached that limit. If it stops early, run it again to continue.
"""
import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.collect_issues import REPO, get_token  # noqa: E402

INPUT = ROOT / 'data/raw/issues.jsonl'
OUTPUT = ROOT / 'data/raw/changed_files.json'
COLLECTOR_LIMIT = 50
PAGE_SIZE = 100


def find_cut_off_fixes(records):
    """Return the numbers of fixes whose file list reached the collector's limit."""
    return sorted({
        fix['number'] for record in records for fix in record['fixes']
        if len(fix['files']) >= COLLECTOR_LIMIT
    })


def fetch_page(token, number, page):
    request = urllib.request.Request(
        f'https://api.github.com/repos/{REPO}/pulls/{number}/files?per_page={PAGE_SIZE}&page={page}',
        headers={'Authorization': f'Bearer {token}', 'User-Agent': 'issue-collector'},
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.load(response)
    except (urllib.error.URLError, TimeoutError) as error:
        raise SystemExit(f'Could not download the files of #{number}: {error}. Run again to continue.')


def fetch_files(token, number):
    """Return every file path changed by a pull request."""
    paths, page = [], 1
    while True:
        files = fetch_page(token, number, page)
        paths += [file['filename'] for file in files]
        if len(files) < PAGE_SIZE:
            return paths
        page += 1


def collect(numbers, output):
    saved = json.loads(output.read_text()) if output.exists() else {}
    missing = [number for number in numbers if str(number) not in saved]
    token = get_token() if missing else None
    for number in missing:
        saved[str(number)] = fetch_files(token, number)
        # Write to a second file first, so a crash never leaves a half-written file.
        temp = output.with_suffix('.tmp')
        temp.write_text(json.dumps(saved))
        temp.replace(output)
        print(f'#{number}: {len(saved[str(number)])} files', flush=True)
    print(f'{len(saved)} full file lists in {output}')


def main():
    parser = argparse.ArgumentParser(description='Complete the changed files of large fixes.')
    parser.add_argument('--input', type=Path, default=INPUT)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    args = parser.parse_args()
    if not args.input.exists():
        raise SystemExit(f'{args.input} not found. Run scripts/collect_issues.py first.')
    with args.input.open() as file:
        numbers = find_cut_off_fixes(json.loads(line) for line in file)
    collect(numbers, args.output)


if __name__ == '__main__':
    main()
