import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.collect_files import collect, fetch_files, find_cut_off_fixes


def bug(number, file_count):
    return {'fixes': [{'number': number, 'files': ['a.py'] * file_count}]}


def page(size):
    return [{'filename': f'{index}.py'} for index in range(size)]


class FileTests(unittest.TestCase):
    def test_finds_each_cut_off_fix_once(self):
        self.assertEqual(find_cut_off_fixes([bug(2, 50), bug(1, 49), bug(2, 50)]), [2])

    def test_reads_every_page(self):
        with patch('scripts.collect_files.fetch_page', side_effect=[page(100), page(3)]):
            self.assertEqual(len(fetch_files('test', 1)), 103)

    def test_continues_after_a_failure(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / 'files.json'
            with (
                patch('scripts.collect_files.get_token', return_value='test'),
                patch('scripts.collect_files.fetch_page') as fetch,
                contextlib.redirect_stdout(io.StringIO()),
            ):
                fetch.side_effect = [page(1), SystemExit('GitHub is down')]
                with self.assertRaises(SystemExit):
                    collect([1, 2], output)
                fetch.side_effect = [page(2)]
                collect([1, 2], output)

            self.assertEqual(json.loads(output.read_text()), {'1': ['0.py'], '2': ['0.py', '1.py']})


if __name__ == '__main__':
    unittest.main()
