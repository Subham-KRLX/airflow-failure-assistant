import unittest

from scripts.bm25 import BM25
from scripts.evaluate import Newest, confidence_range, evaluate, file_hit, make_method, predict_files, recall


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
        recalls, hits = evaluate(lambda text: [2, 1], self.bugs, self.key, [3])
        self.assertEqual(recalls, [1.0])
        self.assertEqual(hits, [1.0])

    def test_skips_recall_for_bugs_without_related_bugs(self):
        recalls, hits = evaluate(lambda text: [], self.bugs, self.key, [2])
        self.assertEqual(recalls, [])
        self.assertEqual(hits, [0.0])

    def test_newest_baseline_ignores_the_text(self):
        newest = Newest({1: 'a', 3: 'b', 2: 'c'})
        self.assertEqual(newest.search('anything'), [3, 2, 1])

    def test_only_embedding_methods_get_the_model(self):
        self.assertIs(make_method('bm25', 'org/model'), BM25)
        self.assertEqual(make_method('mix', 'org/model').keywords, {'model': 'org/model'})

    def test_skips_file_hit_for_huge_fixes(self):
        self.key[3]['fix_files'] = [f'{n}.py' for n in range(21)]
        _, hits = evaluate(lambda text: [1], self.bugs, self.key, [3])
        self.assertEqual(hits, [])


if __name__ == '__main__':
    unittest.main()
