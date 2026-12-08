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


def collect(limit, output):
    token, cursor, checked, kept = get_token(), None, 0, 0
    output.parent.mkdir(parents=True, exist_ok=True)
    partial = output.with_suffix('.partial')
    with partial.open('w') as file:
        while checked < limit:
            page = fetch_page(token, cursor, min(PAGE_SIZE, limit - checked))
            for issue in page['nodes']:
                checked += 1
                record = to_record(issue)
                if record:
                    file.write(json.dumps(record) + '\n')
                    kept += 1
            print(f'Checked {checked} bugs, kept {kept} with a merged fix', flush=True)
            if not page['pageInfo']['hasNextPage']:
                break
            cursor = page['pageInfo']['endCursor']
    # Replace the old file only after a complete run.
    partial.replace(output)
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
