import unittest

from scripts.check_quality import fix_names_issue, has_traceback, summarize


def record(number=123, body='Log', fix_body=''):
    return {'number': number, 'body': body, 'fixes': [{'title': 'Fix it', 'body': fix_body}]}


class QualityTests(unittest.TestCase):
    def test_finds_a_full_traceback(self):
        self.assertTrue(has_traceback('Log:\nTraceback (most recent call last):\n  File "a.py"'))
        self.assertFalse(has_traceback('There was a traceback'))
        self.assertFalse(has_traceback(None))

    def test_finds_the_issue_number_in_a_fix(self):
        self.assertTrue(fix_names_issue(record(fix_body='closes: #123')))
        self.assertTrue(fix_names_issue(record(fix_body='https://github.com/apache/airflow/issues/123')))
        self.assertFalse(fix_names_issue(record(fix_body='closes: #1234')))
        self.assertFalse(fix_names_issue(record(fix_body=None)))

    def test_counts_duplicates_and_empty_reports(self):
        report = summarize([record(1), record(1), record(2, body=None)])
        self.assertEqual((report['bugs'], report['duplicates'], report['empty reports']), (3, 1, 1))


if __name__ == '__main__':
    unittest.main()
