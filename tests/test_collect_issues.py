import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.collect_issues import collect, to_record


def pull_request(number=2, merged=True, repo='apache/airflow'):
    return {
        'number': number, 'title': 'Fix it', 'body': '', 'url': '', 'merged': merged,
        'mergedAt': '2026-01-02T00:00:00Z' if merged else None,
        'repository': {'nameWithOwner': repo}, 'files': {'nodes': [{'path': 'a.py'}]},
    }


def issue(*prs, reason='COMPLETED'):
    return {
        'number': 1, 'title': 'Broken', 'body': 'Log', 'url': '', 'stateReason': reason,
        'createdAt': '2026-01-01T00:00:00Z', 'closedAt': '2026-01-02T00:00:00Z',
        'labels': {'nodes': [{'name': 'kind:bug'}]},
        'closedByPullRequestsReferences': {'nodes': list(prs)},
    }


class ToRecordTests(unittest.TestCase):
    def test_keeps_only_merged_airflow_fixes(self):
        record = to_record(issue(pull_request(2), pull_request(3, merged=False), pull_request(4, repo='other/repo')))
        self.assertEqual([fix['number'] for fix in record['fixes']], [2])
        self.assertEqual(record['fixes'][0]['files'], ['a.py'])
        self.assertEqual(record['labels'], ['kind:bug'])

    def test_skips_issues_without_a_usable_fix(self):
        self.assertIsNone(to_record(issue()))
        self.assertIsNone(to_record(issue(pull_request(merged=False))))
        self.assertIsNone(to_record(issue(pull_request(), reason='DUPLICATE')))

    def test_handles_missing_file_list(self):
        self.assertEqual(to_record(issue({**pull_request(), 'files': None}))['fixes'][0]['files'], [])


def page(number, cursor, has_next):
    return {
        'nodes': [{**issue(pull_request()), 'number': number}],
        'pageInfo': {'hasNextPage': has_next, 'endCursor': cursor},
    }


class ResumeTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.output = Path(folder.name) / 'issues.jsonl'

    def run_collect(self, *pages):
        with (
            patch('scripts.collect_issues.get_token', return_value='test'),
            patch('scripts.collect_issues.fetch_page', side_effect=pages) as fetch,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            try:
                collect(10, self.output)
            finally:
                self.cursors = [call.args[1] for call in fetch.call_args_list]

    def test_continues_from_the_last_saved_page(self):
        self.output.write_text('old data')
        with self.assertRaises(SystemExit):
            self.run_collect(page(1, 'a', True), SystemExit('GitHub is down'))
        self.assertEqual(self.output.read_text(), 'old data')

        # Pretend the run also stopped halfway through writing a bug.
        with self.output.with_suffix('.partial').open('a') as file:
            file.write('{"number": 2, "ti')

        self.run_collect(page(2, 'b', False))
        self.assertEqual(self.cursors, ['a'])
        numbers = [json.loads(line)['number'] for line in self.output.read_text().splitlines()]
        self.assertEqual(numbers, [1, 2])

    def test_starts_fresh_after_a_complete_run(self):
        self.run_collect(page(1, 'a', False))
        self.run_collect(page(1, 'a', False))
        self.assertEqual(self.cursors, [None])
        self.assertEqual(len(self.output.read_text().splitlines()), 1)


if __name__ == '__main__':
    unittest.main()
