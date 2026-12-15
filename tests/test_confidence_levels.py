import unittest

from scripts.confidence_levels import hits_by_level, level


class FakeIndex:
    """Gives the same ranking for every text."""

    def __init__(self, ranking):
        self.ranking = ranking

    def scored(self, text):
        return self.ranking


def bug(number, created, closed, text=''):
    return {'number': number, 'created_at': created, 'closed_at': closed, 'clean_title': 'title', 'clean_text': text}


class LevelTests(unittest.TestCase):
    def test_named_files_are_enough_for_a_good_match(self):
        self.assertEqual(level(['airflow/a.py'], 0.1), 'good')

    def test_similarity_decides_without_named_files(self):
        for similarity, expected in ((0.8, 'good'), (0.79, 'possible'), (0.7, 'possible'),
                                     (0.69, 'unsure'), (0.4, 'unsure'), (0.39, 'none')):
            with self.subTest(similarity=similarity):
                self.assertEqual(level([], similarity), expected)


class HitsTests(unittest.TestCase):
    def test_uses_only_bugs_closed_before_the_report(self):
        bugs = {
            1: bug(1, '2024-01-01', '2024-02-01'),
            2: bug(2, '2024-01-01', '2026-01-01'),
            3: bug(3, '2025-01-01', '2025-02-01'),
        }
        key = {
            1: {'fix_files': ['airflow/a.py']},
            2: {'fix_files': ['airflow/b.py']},
            3: {'fix_files': ['airflow/b.py']},
        }
        # Bug 2 has the right file but was still open when bug 3 was reported.
        hits = hits_by_level(FakeIndex([(3, 1.0), (2, 0.9), (1, 0.75)]), bugs, key, [3])
        self.assertEqual(hits, {'good': [], 'possible': [0.0], 'unsure': [], 'none': []})


if __name__ == '__main__':
    unittest.main()
