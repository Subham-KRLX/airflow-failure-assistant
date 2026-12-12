import unittest

from scripts.sample_review import checklist, pick, reason

KEY = [
    {'number': 1, 'related': []},
    {'number': 2, 'related': [{'number': 1, 'score': 0.5, 'shared_files': ['a.py'], 'linked': False}]},
    {'number': 3, 'related': [{'number': 1, 'score': 0.0, 'shared_files': [], 'linked': True}]},
    {'number': 4, 'related': []},
]
SPLIT = {'1': 'train', '2': 'test', '3': 'test', '4': 'test'}


class PickTests(unittest.TestCase):
    def test_picks_only_test_bugs_with_an_answer(self):
        self.assertEqual(sorted(pick(KEY, SPLIT, size=10)), [2, 3])

    def test_gives_the_same_sample_every_time(self):
        key = [{'number': n, 'related': [{'number': 0}]} for n in range(100)]
        split = {str(n): 'test' for n in range(100)}
        self.assertEqual(pick(key, split, size=5), pick(key, split, size=5))
        self.assertEqual(len(set(pick(key, split, size=5))), 5)


class ChecklistTests(unittest.TestCase):
    def test_says_why_bugs_are_related(self):
        item = {'score': 0.4, 'shared_files': ['a.py', 'b.py', 'c.py', 'd.py', 'e.py'], 'linked': True}
        self.assertEqual(reason(item), 'score 0.4 · shared: `a.py`, `b.py`, `c.py` and 2 more · linked')
        self.assertEqual(reason({'score': 0.0, 'shared_files': [], 'linked': True}), 'score 0.0 · linked')

    def test_lists_each_bug_with_a_box_per_answer(self):
        bugs = {n: {'title': f'Bug {n}', 'url': f'https://example.com/{n}'} for n in (1, 2)}
        text = checklist([2], KEY, bugs)
        self.assertIn('## 1. [#2 Bug 2](https://example.com/2)', text)
        self.assertIn('- [ ] [#1 Bug 1](https://example.com/1) · score 0.5 · shared: `a.py`', text)


if __name__ == '__main__':
    unittest.main()
