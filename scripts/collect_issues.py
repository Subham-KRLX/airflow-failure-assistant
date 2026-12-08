"""Download closed Airflow bugs together with the merged PRs that fixed them.

Usage: python3 scripts/collect_issues.py --limit 500
Needs GITHUB_TOKEN, or the GitHub CLI logged in (`gh auth login`).
"""
import argparse
import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = 'apache/airflow'
PAGE_SIZE = 25
OUTPUT = Path(__file__).resolve().parents[1] / 'data/raw/issues.jsonl'

# Usernames are left out on purpose: the project only needs the technical text.
QUERY = '''
query($cursor: String, $size: Int!) {
  repository(owner: "apache", name: "airflow") {
    issues(first: $size, after: $cursor, states: CLOSED, labels: ["kind:bug"],
           orderBy: {field: CREATED_AT, direction: DESC}) {
      pageInfo { hasNextPage endCursor }
      nodes {
        number title body url createdAt closedAt stateReason
        labels(first: 30) { nodes { name } }
        closedByPullRequestsReferences(first: 10, includeClosedPrs: true) {
          nodes {
            number title body url merged mergedAt
            repository { nameWithOwner }
            files(first: 50) { nodes { path } }
          }
        }
      }
    }
  }
}
'''


def get_token():
    token = os.environ.get('GITHUB_TOKEN')
    if token:
        return token
    try:
        return subprocess.run(['gh', 'auth', 'token'], capture_output=True, text=True, check=True).stdout.strip()
    except (FileNotFoundError, subprocess.CalledProcessError):
        raise SystemExit('Set GITHUB_TOKEN or run `gh auth login` first.')


def fetch_page(token, cursor, size, attempts=5):
    """Return one page of issues, retrying when GitHub is briefly unavailable."""
    request = urllib.request.Request(
        'https://api.github.com/graphql',
        data=json.dumps({'query': QUERY, 'variables': {'cursor': cursor, 'size': size}}).encode(),
        headers={'Authorization': f'Bearer {token}', 'User-Agent': 'issue-collector'},
    )
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                result = json.load(response)
            if 'errors' not in result:
                return result['data']['repository']['issues']
            problem = result['errors'][0].get('message', 'unknown error')
        except urllib.error.HTTPError as error:
            if error.code == 401:
                raise SystemExit('GitHub rejected the token.')
            problem = f'HTTP {error.code}'
        except (urllib.error.URLError, TimeoutError) as error:
            problem = str(error)
        if attempt < attempts - 1:
            time.sleep(2 ** attempt)
    raise SystemExit(f'GitHub request failed after {attempts} attempts: {problem}')


def to_record(issue):
    """Return an issue with its merged fixes, or None if it has no usable fix."""
    if issue['stateReason'] != 'COMPLETED':
        return None
    fixes = [
        {
            'number': pr['number'], 'title': pr['title'], 'body': pr['body'], 'url': pr['url'],
            'merged_at': pr['mergedAt'],
            'files': [file['path'] for file in (pr['files'] or {}).get('nodes', [])],
        }
        for pr in issue['closedByPullRequestsReferences']['nodes']
        if pr['merged'] and pr['repository']['nameWithOwner'] == REPO
    ]
    if not fixes:
        return None
    return {
        'number': issue['number'], 'title': issue['title'], 'body': issue['body'], 'url': issue['url'],
        'created_at': issue['createdAt'], 'closed_at': issue['closedAt'],
        'labels': [label['name'] for label in issue['labels']['nodes']],
        'fixes': fixes,
    }


def load_progress(path):
    """Return the saved progress of an unfinished run, or a fresh start."""
    if path.exists():
        return json.loads(path.read_text())
    return {'cursor': None, 'checked': 0, 'kept': 0, 'size': 0}


def save_progress(path, progress):
    # Write to a second file first, so a crash never leaves half-written progress.
    temp = path.with_suffix('.progress.tmp')
    temp.write_text(json.dumps(progress))
    temp.replace(path)


def collect(limit, output):
    token = get_token()
    output.parent.mkdir(parents=True, exist_ok=True)
    partial, progress_file = output.with_suffix('.partial'), output.with_suffix('.progress')
    progress = load_progress(progress_file)
    if progress['checked']:
        print(f"Resuming after {progress['checked']} bugs", flush=True)
    with partial.open('r+b' if progress['checked'] else 'wb') as file:
        # Drop anything written after the last saved page, so no bug is stored twice.
        file.truncate(progress['size'])
        file.seek(progress['size'])
        while progress['checked'] < limit:
            page = fetch_page(token, progress['cursor'], min(PAGE_SIZE, limit - progress['checked']))
            records = [record for record in map(to_record, page['nodes']) if record]
            for record in records:
                file.write((json.dumps(record) + '\n').encode())
            file.flush()
            progress = {
                'cursor': page['pageInfo']['endCursor'],
                'checked': progress['checked'] + len(page['nodes']),
                'kept': progress['kept'] + len(records),
                'size': file.tell(),
            }
            save_progress(progress_file, progress)
            print(f"Checked {progress['checked']} bugs, kept {progress['kept']} with a merged fix", flush=True)
            if not page['pageInfo']['hasNextPage']:
                break
    # Replace the old file only after a complete run.
    partial.replace(output)
    progress_file.unlink(missing_ok=True)
    print(f'Saved to {output}')


def main():
    parser = argparse.ArgumentParser(description='Collect solved Airflow bugs and their fixes.')
    parser.add_argument('--limit', type=int, default=500, help='how many closed bugs to check, newest first')
    parser.add_argument('--output', type=Path, default=OUTPUT)
    args = parser.parse_args()
    if args.limit < 1:
        parser.error('--limit must be at least 1')
    collect(args.limit, args.output)


if __name__ == '__main__':
    main()
