import unittest

from scripts.build_answer_key import MAX_FIX_FILES, file_scores, is_source, linked_pairs, source_files


class SourceFileTests(unittest.TestCase):
    def test_keeps_code_and_config(self):
        for path in ('airflow/models/dag.py', 'chart/values.yaml', 'airflow/ui/src/pages/Dag.tsx'):
            self.assertTrue(is_source(path), path)

    def test_skips_tests_docs_changelogs_and_generated_files(self):
        for path in (
            'tests/models/test_dag.py', 'providers/amazon/tests/unit/hooks/test_s3.py', 'airflow/conftest.py',
            'docs/apache-airflow/index.rst', 'docker-stack-docs/build.txt', 'README.md',
            'newsfragments/123.bugfix.rst', 'RELEASE_NOTES.rst',
            'airflow/ui/openapi-gen/requests/types.gen.ts', 'airflow/www/yarn.lock', 'images/logo.png',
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


if __name__ == '__main__':
    unittest.main()
