import unittest

from scripts.count_review import groups, read_answers

CHECKLIST = """# Answer key check

## 1. [#9 Bug 9](https://example.com/9)

- [x] [#1 Bug 1](https://example.com/1) · score 0.5 · shared: `a.py`
- [ ] [#2 Bug 2](https://example.com/2) · score 0.1 · shared: `b.py`
- [X] [#3 Bug 3](https://example.com/3) · score 0.0 · linked
"""


class ReadAnswersTests(unittest.TestCase):
    def test_reads_tick_score_and_link_of_each_answer(self):
        self.assertEqual(read_answers(CHECKLIST), [(True, 0.5, False), (False, 0.1, False), (True, 0.0, True)])


class GroupsTests(unittest.TestCase):
    def test_splits_answers_by_why_they_matched(self):
        counts = {name: len(items) for name, items in groups(read_answers(CHECKLIST))}
        self.assertEqual(list(counts.values()), [3, 1, 1, 1])


if __name__ == '__main__':
    unittest.main()
