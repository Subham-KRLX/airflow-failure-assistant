import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.label_errors import error_kind

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/label_errors.py'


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


class LabelScriptTests(unittest.TestCase):
    def test_saves_every_bug_with_its_error_kind(self):
        with tempfile.TemporaryDirectory() as folder:
            source, target = Path(folder, 'in.jsonl'), Path(folder, 'out/bugs.jsonl')
            bugs = [{'number': 1, 'body': "KeyError: 'x'"}, {'number': 2, 'body': 'No error here'}]
            source.write_text(''.join(json.dumps(bug) + '\n' for bug in bugs))

            result = subprocess.run(
                [sys.executable, SCRIPT, '--input', source, '--output', target],
                capture_output=True, text=True, check=True)

            saved = [json.loads(line) for line in target.read_text().splitlines()]
            self.assertEqual([bug['error_kind'] for bug in saved], ['exception', None])
            self.assertIn('usable as test questions: 1', result.stdout)


if __name__ == '__main__':
    unittest.main()
