import unittest

import numpy as np

from scripts.export_demo import demo_bug, demo_example, to_int8, to_map

BUG = {
    'number': 7, 'title': 'It fails', 'body': 'first\r\nsecond\r\n', 'created_at': '2026-01-01', 'closed_at': '2026-02-01',
    'fixes': [{'number': 8, 'title': 'Fix it', 'body': 'long text'}],
}


class ExportDemoTests(unittest.TestCase):
    def test_keeps_only_what_the_page_shows(self):
        self.assertEqual(demo_bug(BUG, ['airflow/a.py']), {
            'number': 7, 'title': 'It fails', 'closed': '2026-02-01',
            'fixes': [{'number': 8, 'title': 'Fix it'}], 'files': ['airflow/a.py'],
        })

    def test_leaves_out_the_files_of_very_big_fixes(self):
        self.assertEqual(demo_bug(BUG, [f'airflow/{i}.py' for i in range(21)])['files'], [])

    def test_example_is_the_report_as_pasted(self):
        example = demo_example(BUG, 'A bug', ['airflow/a.py'])
        self.assertEqual(example['text'], 'It fails\n\nfirst\nsecond')
        self.assertEqual(example['opened'], '2026-01-01')

    def test_small_vectors_keep_their_direction(self):
        vectors = np.random.default_rng(1).normal(size=(20, 384))
        vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
        small = to_int8(vectors)
        self.assertEqual(small.dtype, np.int8)
        self.assertLess(np.abs(small / 127 @ vectors.T - vectors @ vectors.T).max(), 0.01)

    def test_map_fills_both_axes_and_keeps_the_order(self):
        places = to_map([[-3, 10], [0, 30], [3, 20]])
        self.assertEqual(places.dtype, np.dtype('<u2'))
        self.assertEqual(places.tolist(), [[0, 0], [32768, 65535], [65535, 32768]])


if __name__ == '__main__':
    unittest.main()
