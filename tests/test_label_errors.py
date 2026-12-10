import unittest

from scripts.label_errors import error_kind


class ErrorKindTests(unittest.TestCase):
    def test_traceback_wins_over_shorter_errors(self):
        text = 'Traceback (most recent call last):\n  File "a.py"\nKeyError: \'x\''
        self.assertEqual(error_kind(text), 'traceback')

    def test_finds_an_exception_line(self):
        self.assertEqual(error_kind("It fails with\nKeyError: 'logical_date'"), 'exception')
        self.assertEqual(
            error_kind('airflow.exceptions.AirflowException: Waiter error'), 'exception')
        self.assertEqual(error_kind('```\nNotImplementedError\n```'), 'exception')

    def test_finds_an_airflow_log_error_line(self):
        self.assertEqual(
            error_kind('[2022-03-12] {taskinstance.py:1} ERROR - Failed to execute job'), 'log')
        self.assertEqual(error_kind('[error    ] Error on OAuth authorize'), 'log')

    def test_ignores_text_that_only_mentions_errors(self):
        self.assertIsNone(error_kind("raise ValueError('boom')"))
        self.assertIsNone(error_kind('Run it with --error-file /tmp/x'))
        self.assertIsNone(error_kind('I raise an error : it is ignored'))
        self.assertIsNone(error_kind('The ValueError is not shown'))
        self.assertIsNone(error_kind(None))


if __name__ == '__main__':
    unittest.main()
