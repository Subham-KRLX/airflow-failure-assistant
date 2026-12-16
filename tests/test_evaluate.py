import unittest

from scripts.bm25 import BM25
from scripts.evaluate import (Newest, accuracy_by_coverage, confidence, confidence_range, evaluate, file_hit, make_method, merge_files,
                              only_traceback, predict_files, recall, report_files)


def bug(created, closed):
    return {'created_at': created, 'closed_at': closed, 'clean_title': '', 'clean_text': '', 'fixes': []}


class ScoreTests(unittest.TestCase):
    def test_recall_is_the_share_of_related_bugs_found(self):
        self.assertEqual(recall([1, 2, 3], {2, 9}), 0.5)

    def test_files_changed_most_come_first_then_by_rank(self):
        fix_files = {1: ['a.py', 'b.py'], 2: ['c.py', 'b.py'], 3: ['c.py']}
        self.assertEqual(predict_files([1, 2, 3], fix_files), ['b.py', 'c.py', 'a.py'])

    def test_bugs_without_known_files_add_nothing(self):
        self.assertEqual(predict_files([4, 1], {1: ['a.py']}), ['a.py'])

    def test_file_hit_needs_one_right_file(self):
        self.assertEqual(file_hit(['a.py', 'b.py'], ['b.py', 'z.py']), 1.0)
        self.assertEqual(file_hit(['a.py'], ['z.py']), 0.0)

    def test_confidence_range_holds_the_mean_and_repeats(self):
        values = [0.0, 1.0] * 50
        low, high = confidence_range(values)
        self.assertLess(low, 0.5)
        self.assertGreater(high, 0.5)
        self.assertEqual(confidence_range(values), (low, high))


class EvaluateTests(unittest.TestCase):
    def setUp(self):
        self.bugs = {
            1: bug('2024-01-01', '2024-01-05'),
            2: bug('2024-02-01', '2024-03-01'),
            3: bug('2024-02-10', '2024-02-20'),
        }
        self.key = {
            1: {'fix_files': ['a.py'], 'related': []},
            2: {'fix_files': ['b.py'], 'related': []},
            3: {'fix_files': ['a.py'], 'related': [{'number': 1}]},
        }

    def test_only_bugs_closed_before_the_query_count(self):
        # Bug 2 is ranked first but was still open when bug 3 was opened.
        recalls, hits, _ = evaluate(lambda text: [2, 1], self.bugs, self.key, [3])
        self.assertEqual(recalls, [1.0])
        self.assertEqual(hits, [1.0])

    def test_skips_recall_for_bugs_without_related_bugs(self):
        recalls, hits, _ = evaluate(lambda text: [], self.bugs, self.key, [2])
        self.assertEqual(recalls, [])
        self.assertEqual(hits, [0.0])

    def test_files_come_from_more_bugs_than_recall_counts(self):
        bugs = {n: bug('2024-01-01', '2024-01-05') for n in range(1, 8)} | {9: bug('2024-02-01', '2024-02-02')}
        key = {n: {'fix_files': [f'{n}.py'], 'related': []} for n in range(1, 8)}
        key[9] = {'fix_files': ['7.py'], 'related': [{'number': 7}]}
        recalls, hits, _ = evaluate(lambda text: list(range(1, 8)), bugs, key, [9])
        self.assertEqual(recalls, [0.0])
        self.assertEqual(hits, [1.0])

    def test_newest_baseline_ignores_the_text(self):
        newest = Newest({1: 'a', 3: 'b', 2: 'c'})
        self.assertEqual(newest.search('anything'), [3, 2, 1])

    def test_only_embedding_methods_get_the_model(self):
        self.assertIs(make_method('bm25', 'org/model'), BM25)
        self.assertEqual(make_method('mix', 'org/model').keywords, {'model': 'org/model'})

    def test_skips_file_hit_for_huge_fixes(self):
        self.key[3]['fix_files'] = [f'{n}.py' for n in range(21)]
        _, hits, _ = evaluate(lambda text: [1], self.bugs, self.key, [3])
        self.assertEqual(hits, [])


class TracebackTests(unittest.TestCase):
    def test_keeps_the_traceback_up_to_its_error(self):
        trace = 'Traceback (most recent call last):\n  File "a.py", in f\n    raise ValueError(1)\nsqlalchemy.exc.OperationalError: x'
        self.assertEqual(only_traceback(f'My dag fails\n{trace}\nPlease help'), trace)

    def test_no_traceback_gives_no_text(self):
        self.assertEqual(only_traceback('ValueError: x'), '')


class ReportFilesTests(unittest.TestCase):
    def test_last_named_file_comes_first(self):
        text = 'File "airflow/models/dag.py", line 1\nFile "airflow/providers/amazon/aws/hooks/s3.py", line 2'
        self.assertEqual(report_files(text), ['airflow/providers/amazon/aws/hooks/s3.py', 'airflow/models/dag.py'])

    def test_each_file_once_and_at_most_five(self):
        text = ' '.join(f'airflow/f{n}.py airflow/f{n}.py' for n in range(8))
        self.assertEqual(report_files(text), [f'airflow/f{n}.py' for n in range(7, 2, -1)])

    def test_ignores_other_paths(self):
        self.assertEqual(report_files('see /usr/lib/python3/json.py and myairflow/x.py'), [])

    def test_named_files_go_before_guessed_ones(self):
        self.assertEqual(merge_files(['b.py'], ['a.py', 'b.py', 'c.py']), ['b.py', 'a.py', 'c.py'])


class ConfidenceTests(unittest.TestCase):
    def test_counts_how_many_top_bugs_share_a_file(self):
        fix_files = {1: ['a.py'], 2: ['a.py', 'b.py'], 3: ['c.py']}
        self.assertEqual(confidence([], [1, 2, 3], fix_files), (False, 2))

    def test_named_files_beat_any_vote_count(self):
        self.assertGreater(confidence(['x.py'], [], {}), confidence([], [1, 2], {1: ['a.py'], 2: ['a.py']}))

    def test_accuracy_rises_when_only_sure_bugs_are_answered(self):
        scored = [((False, 1), 0.0), ((True, 0), 1.0), ((False, 3), 1.0), ((False, 0), 0.0)]
        self.assertEqual(accuracy_by_coverage(scored, shares=(0.5, 1.0)), [(0.5, 1.0), (1.0, 0.5)])


if __name__ == '__main__':
    unittest.main()
