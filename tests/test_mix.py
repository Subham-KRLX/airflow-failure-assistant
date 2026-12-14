import unittest

from scripts.mix import Mix, fuse
from tests.test_embed import fake_encode


class FuseTests(unittest.TestCase):
    def test_a_bug_high_in_both_lists_wins(self):
        self.assertEqual(fuse([[1, 2, 3], [2, 3, 1]], k=1)[0], 2)

    def test_keeps_bugs_found_by_only_one_list(self):
        self.assertEqual(sorted(fuse([[1], [2]])), [1, 2])

    def test_equal_scores_go_to_the_lower_number(self):
        self.assertEqual(fuse([[2, 1], [1, 2]]), [1, 2])


class MixTests(unittest.TestCase):
    def test_uses_both_keyword_and_meaning(self):
        # BM25 alone finds only bug 1 (shared word "deadlock"); the fake
        # embedding ranks bug 2 first ("scheduler"). Both make the mix.
        mix = Mix({1: 'ui deadlock', 2: 'scheduler', 3: 'mysql'},
                  encode=fake_encode, cache_dir=None)
        found = mix.search('deadlock scheduler')
        self.assertEqual(set(found[:2]), {1, 2})
        self.assertEqual(found[2], 3)


if __name__ == '__main__':
    unittest.main()
