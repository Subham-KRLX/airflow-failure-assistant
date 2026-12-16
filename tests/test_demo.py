"""The demo repeats the cleaning and ranking in JavaScript. Check that both give the same answers."""
import json
import random
import shutil
import subprocess
import unittest
from pathlib import Path

from scripts.clean_text import clean_report, normalize
from scripts.confidence_levels import level, own_frame
from scripts.evaluate import FILE_BUGS, TOP_BUGS, TOP_FILES, merge_files, predict_files, report_files

DEMO = Path(__file__).resolve().parents[1] / 'demo'

REPORTS = [
    '',
    'plain text\r\nwith two lines',
    '### What happened\n\nIt broke at 2024-01-02T03:04:05Z\n\n### Operating System\n\nDebian\n\n### Anything else\n\n_No response_',
    '**Apache Airflow version**: 2.0.1\n\n**Environment**:\n- Cloud: AWS\n\n**What happened**: worker died\n\nmore',
    '### Deployment details\n\nkept\n\n### Deployment\n\nHelm\n\n### Environment\n\nValueError: kept because it is an error',
    'Traceback (most recent call last):\n  File "/home/me/.local/lib/python3.12/site-packages/airflow/models/dag.py", line 12, in run\n'
    '  File "/usr/lib/python3/site-packages/airflow/utils/session.py", line 9, in wrapper\nKeyError: \'x\'',
    'see https://github.com/apache/airflow/blob/main/airflow/www/views.py#L10-L20 and [docs](https://example.com/a) #1234 GH-99',
    'pod 10.0.0.1 id 123e4567-e89b-12d3-a456-426614174000 at 0x7f3a hash deadbeef12345678 <!-- hidden\ncomment --> end',
    'Traceback:\n  File "/x/site-packages/airflow/models/dag.py", line 5, in run\n  File "/opt/airflow/dags/a.py", line 22, in f\nKeyError: 1',
    '  File "C:\\dags\\a.py", line 3 in f\n  File "/opt/dags/x/site-packages/b.py", line 4, in g',
    '![shot](https://example.com/a.png) <details><summary>log</summary>\n[2024-01-01 10:00:00] {a.py:42} ERROR - bad\n</details>\n\n\n\nend  ',
]

SCRIPT = """
import { cleanReport, normalize } from './clean.js';
import { ownFrame, search } from './search.js';
let input = '';
for await (const chunk of process.stdin) input += chunk;
const { reports, bugs, vectors, queries, before } = JSON.parse(input);
const answers = queries.map(({ vector, text }) => {
  const { found, files, level } = search(vector, text, bugs, vectors, before);
  return { found: found.map(({ bug }) => bug.number), files: files.map(({ path }) => path), level };
});
console.log(JSON.stringify({ clean: reports.map(cleanReport), normal: reports.map(normalize), own: reports.map(ownFrame), answers }));
"""


@unittest.skipUnless(shutil.which('node'), 'needs Node')
class DemoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rng = random.Random(3)
        cls.bugs = [
            {'number': number, 'closed': f'2025-{rng.randint(1, 12):02}-01',
             'files': rng.sample([f'airflow/f{i}.py' for i in range(8)], rng.randint(0, 4))}
            for number in range(40)
        ]
        cls.vectors = [[rng.randint(-127, 127) for _ in range(4)] for _ in cls.bugs]
        cls.queries = [
            {'vector': [rng.uniform(-0.6, 0.6) for _ in range(4)],
             'text': rng.choice(['no file', 'in airflow/f1.py then airflow/new.py and airflow/f1.py'])}
            for _ in range(60)
        ]
        cls.before = '2025-10-01'
        data = {'reports': REPORTS, 'bugs': cls.bugs, 'vectors': sum(cls.vectors, []),
                'queries': cls.queries, 'before': cls.before}
        result = subprocess.run(['node', '--input-type=module', '-e', SCRIPT], input=json.dumps(data),
                                capture_output=True, text=True, cwd=DEMO)
        if result.returncode:
            raise AssertionError(result.stderr)
        cls.result = json.loads(result.stdout)

    def test_cleans_reports_like_python(self):
        for report, clean, normal in zip(REPORTS, self.result['clean'], self.result['normal']):
            with self.subTest(report=report[:40]):
                self.assertEqual(clean, clean_report(report))
                self.assertEqual(normal, normalize(report))

    def test_finds_the_users_own_code_like_python(self):
        for report, own in zip(REPORTS, self.result['own']):
            with self.subTest(report=report[:40]):
                self.assertEqual(own and (own['path'], own['line']), own_frame(report))
        self.assertEqual(sum(map(bool, self.result['own'])), 1)

    def test_ranks_and_suggests_files_like_python(self):
        fix_files = {bug['number']: bug['files'] for bug in self.bugs}
        levels = set()
        for query, answer in zip(self.queries, self.result['answers']):
            scored = sorted(
                (-sum(q * v for q, v in zip(query['vector'], vector)) / 127, bug['number'])
                for bug, vector in zip(self.bugs, self.vectors) if bug['closed'] < self.before)
            found = [number for _, number in scored]
            named = report_files(query['text'])
            known = {path for number in found for path in fix_files[number]}
            self.assertEqual(answer['found'], found[:TOP_BUGS])
            self.assertEqual(answer['files'], merge_files(named, predict_files(found[:FILE_BUGS], fix_files))[:TOP_FILES])
            self.assertEqual(answer['level'], level([path for path in named if path in known], -scored[0][0]))
            levels.add(answer['level'])
        self.assertGreater(len(levels), 1)


if __name__ == '__main__':
    unittest.main()
