import unittest

from scripts.confidence_levels import hits_by_level, level, own_frame


class FakeIndex:
    """Gives the same ranking for every text."""

    def __init__(self, ranking):
        self.ranking = ranking

    def scored(self, text):
        return self.ranking


def bug(number, created, closed, text=''):
    return {'number': number, 'created_at': created, 'closed_at': closed, 'clean_title': 'title', 'clean_text': text,
            'body': text}


class LevelTests(unittest.TestCase):
    def test_named_files_are_enough_for_a_good_match(self):
        self.assertEqual(level(['airflow/a.py'], 0.5), 'good')

    def test_named_files_do_not_save_a_text_about_something_else(self):
        self.assertEqual(level(['airflow/a.py'], 0.39), 'none')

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
        self.assertEqual(hits, {'own': [], 'good': [], 'possible': [0.0], 'unsure': [], 'none': []})

    def test_a_named_file_counts_only_if_a_past_fix_changed_it(self):
        key = {1: {'fix_files': ['airflow/a.py']}, 2: {'fix_files': ['airflow/a.py']}}
        for path, expected in (('airflow/a.py', 'good'), ('airflow/cake.py', 'unsure')):
            with self.subTest(path=path):
                bugs = {1: bug(1, '2024-01-01', '2024-02-01'), 2: bug(2, '2025-01-01', '2025-02-01', f'in {path}')}
                hits = hits_by_level(FakeIndex([(1, 0.5)]), bugs, key, [2])
                self.assertEqual([name for name, values in hits.items() if values], [expected])


class OwnFrameTests(unittest.TestCase):
    AIRFLOW = '  File "/usr/lib/python3/site-packages/airflow/models/dag.py", line 5, in run\n'

    def test_last_line_in_a_dag_is_the_users_code(self):
        for path in ('/opt/airflow/dags/sales.py', 'C:\\airflow\\dags\\sales.py', 'dags/team/sales.py'):
            with self.subTest(path=path):
                text = f'{self.AIRFLOW}  File "{path}", line 22, in load\nKeyError: 1'
                self.assertEqual(own_frame(text), (path, '22'))

    def test_error_raised_anywhere_else_is_not(self):
        dag = '  File "/opt/airflow/dags/sales.py", line 22, in load\n'
        package = '  File "/opt/dags/lib/site-packages/airflow/x.py", line 1, in f\n'
        for text in ('', 'no traceback about dags/sales.py', dag + self.AIRFLOW, package):
            with self.subTest(text=text):
                self.assertIsNone(own_frame(text))


if __name__ == '__main__':
    unittest.main()
