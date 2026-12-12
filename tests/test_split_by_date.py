import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.split_by_date import split_of

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/split_by_date.py'


class SplitTests(unittest.TestCase):
    def test_splits_on_the_opening_date(self):
        self.assertEqual(split_of('2020-03-27T23:41:10Z'), 'train')
        self.assertEqual(split_of('2025-06-30T23:59:59Z'), 'train')
        self.assertEqual(split_of('2025-07-01T00:00:00Z'), 'tune')
        self.assertEqual(split_of('2025-12-31T23:59:59Z'), 'tune')
        self.assertEqual(split_of('2026-01-01T00:00:00Z'), 'test')

    def test_saves_the_set_of_each_bug_and_counts_answers(self):
        bugs = [
            {'number': 1, 'created_at': '2024-01-01T00:00:00Z', 'error_kind': None},
            {'number': 2, 'created_at': '2025-08-01T00:00:00Z', 'error_kind': 'traceback'},
            {'number': 3, 'created_at': '2026-02-01T00:00:00Z', 'error_kind': 'log'},
        ]
        key = [{'number': 1, 'related': []}, {'number': 2, 'related': []}, {'number': 3, 'related': [{'number': 1}]}]
        with tempfile.TemporaryDirectory() as folder:
            paths = {name: Path(folder) / name for name in ('bugs.jsonl', 'key.jsonl', 'split.json')}
            paths['bugs.jsonl'].write_text(''.join(json.dumps(bug) + '\n' for bug in bugs))
            paths['key.jsonl'].write_text(''.join(json.dumps(entry) + '\n' for entry in key))
            result = subprocess.run(
                [sys.executable, SCRIPT, '--bugs', paths['bugs.jsonl'], '--key', paths['key.jsonl'],
                 '--output', paths['split.json']],
                capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(paths['split.json'].read_text()), {'1': 'train', '2': 'tune', '3': 'test'})
            self.assertIn('test: 1 bugs, 1 with error text, 1 with an earlier related bug', result.stdout)


if __name__ == '__main__':
    unittest.main()
