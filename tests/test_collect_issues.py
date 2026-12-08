import unittest

from scripts.collect_issues import to_record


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


if __name__ == '__main__':
    unittest.main()
