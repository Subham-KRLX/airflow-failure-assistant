import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.build_answer_key import MAX_FIX_FILES, answer_key, file_scores, is_source, linked_pairs, source_files

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/build_answer_key.py'


class SourceFileTests(unittest.TestCase):
    def test_keeps_code_and_config(self):
        for path in ('airflow/models/dag.py', 'chart/values.yaml', 'airflow/ui/src/pages/Dag.tsx',
                     'airflow/kubernetes/pod_generator.py'):
            self.assertTrue(is_source(path), path)

    def test_skips_tests_docs_changelogs_and_generated_files(self):
        for path in (
            'tests/models/test_dag.py', 'providers/amazon/tests/unit/hooks/test_s3.py', 'airflow/conftest.py',
            'docs/apache-airflow/index.rst', 'docker-stack-docs/build.txt', 'README.md',
            'newsfragments/123.bugfix.rst', 'RELEASE_NOTES.rst',
            'airflow/ui/openapi-gen/requests/types.gen.ts', 'airflow/www/yarn.lock', 'images/logo.png',
            'airflow/sdk/api/datamodels/_generated.py', 'airflow/api_fastapi/core_api/openapi/v2-rest-api-generated.yaml',
            'generated/provider_dependencies.json', 'ts-sdk/src/generated/supervisor.ts',
        ):
            self.assertFalse(is_source(path), path)

    def test_joins_the_files_of_every_fix(self):
        bug = {'fixes': [{'files': ['a.py', 'tests/test_a.py']}, {'files': ['b.py', 'a.py']}]}
        self.assertEqual(source_files(bug), {'a.py', 'b.py'})


class FileScoreTests(unittest.TestCase):
    def test_a_busy_file_counts_for_less(self):
        scores = file_scores({1: {'busy.py', 'x.py'}, 2: {'busy.py'}, 3: {'busy.py', 'rare.py'}, 4: {'rare.py'}})
        self.assertEqual(set(scores), {(1, 2), (1, 3), (2, 3), (3, 4)})
        self.assertAlmostEqual(scores[(1, 2)], 1 / 3)
        self.assertAlmostEqual(scores[(3, 4)], 1 / 2)

    def test_adds_up_every_shared_file(self):
        self.assertAlmostEqual(file_scores({1: {'a.py', 'b.py'}, 2: {'a.py', 'b.py'}})[(1, 2)], 1.0)

    def test_leaves_out_huge_fixes(self):
        huge = {f'f{i}.py' for i in range(MAX_FIX_FILES + 1)}
        self.assertEqual(file_scores({1: huge, 2: {'f0.py'}}), {})


def bug(number, body='', fixes=()):
    return {'number': number, 'body': body, 'fixes': [{'number': fix, 'files': []} for fix in fixes]}


class LinkTests(unittest.TestCase):
    def test_finds_links_to_a_bug_or_to_its_fix(self):
        bugs = [
            bug(1000, 'Same as #2000 and https://github.com/apache/airflow/pull/3100'),
            bug(2000), bug(3000, fixes=[3100]),
        ]
        self.assertEqual(linked_pairs(bugs), {(1000, 2000), (1000, 3000)})

    def test_counts_a_link_once_whichever_bug_has_it(self):
        bugs = [bug(1000, 'see #2000'), bug(2000, 'see #1000')]
        self.assertEqual(linked_pairs(bugs), {(1000, 2000)})

    def test_ignores_self_links_unknown_numbers_and_short_numbers(self):
        bugs = [bug(1000, 'fixed by #1100, like #9999, step #2, color &#2000;', fixes=[1100]), bug(2000), bug(2)]
        self.assertEqual(linked_pairs(bugs), set())

    def test_handles_an_empty_report(self):
        self.assertEqual(linked_pairs([bug(1000, None), bug(2000)]), set())


def dated(number, opened, closed, files, body=''):
    return {'number': number, 'created_at': opened, 'closed_at': closed, 'body': body,
            'fixes': [{'number': number + 1, 'files': files}]}


BUGS = [
    dated(1000, '2021-01-01', '2021-02-01', ['rare.py', 'tests/test_rare.py']),
    dated(2000, '2022-01-01', '2022-02-01', ['rare.py']),
    # Opened before 2000 was closed, so 2000 is not an answer for it.
    dated(3000, '2022-01-15', '2022-03-01', ['rare.py'], body='Like #1000'),
    dated(4000, '2023-01-01', '2023-02-01', ['other.py'], body='Maybe #1000?'),
]


class AnswerKeyTests(unittest.TestCase):
    def setUp(self):
        self.key = {entry['number']: entry for entry in answer_key(BUGS)}

    def test_only_earlier_closed_bugs_are_answers(self):
        self.assertEqual(self.key[1000]['related'], [])
        self.assertEqual([item['number'] for item in self.key[2000]['related']], [1000])
        self.assertEqual([item['number'] for item in self.key[3000]['related']], [1000])

    def test_says_why_two_bugs_are_related(self):
        self.assertEqual(self.key[3000]['related'][0],
                         {'number': 1000, 'score': 0.333, 'shared_files': ['rare.py'], 'linked': True})

    def test_a_link_counts_without_shared_files(self):
        self.assertEqual(self.key[4000]['related'],
                         [{'number': 1000, 'score': 0.0, 'shared_files': [], 'linked': True}])

    def test_keeps_the_source_files_of_the_fix(self):
        self.assertEqual(self.key[1000]['fix_files'], ['rare.py'])

    def test_drops_pairs_with_a_low_score(self):
        busy = [dated(n, f'2021-01-{n:02}', f'2021-01-{n:02}T01', ['busy.py']) for n in range(1, 12)]
        self.assertTrue(all(not entry['related'] for entry in answer_key(busy)))

    def test_a_score_on_the_limit_counts(self):
        # Six files that 60 bugs changed: in floating point, 6 * 1/60 adds up to 0.0999...
        files = [f'{name}.py' for name in 'abcdef']
        bugs = [dated(n, f'{n:03}', f'{n:03}.5', files) for n in range(1, 61)]
        self.assertEqual(answer_key(bugs)[-1]['related'][0]['score'], 0.1)

    def test_saves_one_line_per_bug(self):
        with tempfile.TemporaryDirectory() as folder:
            source, target = Path(folder) / 'bugs.jsonl', Path(folder) / 'key.jsonl'
            source.write_text(''.join(json.dumps(bug) + '\n' for bug in BUGS))
            result = subprocess.run([sys.executable, SCRIPT, '--input', source, '--output', target],
                                    capture_output=True, text=True, check=True)
            self.assertEqual(len(target.read_text().splitlines()), len(BUGS))
            self.assertIn('bugs with an earlier related bug: 3', result.stdout)


if __name__ == '__main__':
    unittest.main()
