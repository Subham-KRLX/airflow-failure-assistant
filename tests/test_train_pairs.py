import unittest

from scripts.train_pairs import batches, training_pairs


def related(number, score, linked=False):
    return {'number': number, 'score': score, 'shared_files': [], 'linked': linked}


KEY = {
    10: {'related': [related(1, 0.5), related(2, 0.1)]},
    11: {'related': [related(3, 0.05, linked=True)]},
    20: {'related': [related(10, 0.9)]},
}
SPLIT = {'1': 'train', '2': 'train', '3': 'train', '10': 'train', '11': 'train', '20': 'tune'}


class TrainingPairsTests(unittest.TestCase):
    def test_uses_only_train_bugs(self):
        self.assertEqual(training_pairs(KEY, SPLIT), [(10, 1), (10, 2), (11, 3)])

    def test_min_score_drops_weak_pairs_but_keeps_links(self):
        self.assertEqual(training_pairs(KEY, SPLIT, min_score=0.3), [(10, 1), (11, 3)])


class BatchesTests(unittest.TestCase):
    def test_no_bug_twice_in_a_batch(self):
        pairs = [(10, 1), (10, 2), (11, 1), (12, 3), (13, 4)]
        for batch in batches(pairs, size=4, seed=0):
            numbers = [n for pair in batch for n in pair]
            self.assertEqual(len(numbers), len(set(numbers)))

    def test_keeps_every_pair_once(self):
        pairs = [(10, 1), (10, 2), (11, 1), (12, 3), (13, 4)]
        found = [pair for batch in batches(pairs, size=2, seed=0) for pair in batch]
        self.assertEqual(sorted(found), sorted(pairs))

    def test_respects_the_batch_size(self):
        pairs = [(n, n + 100) for n in range(7)]
        self.assertEqual([len(b) for b in batches(pairs, size=3, seed=0)], [3, 3, 1])

    def test_same_seed_same_batches(self):
        pairs = [(n, n + 100) for n in range(20)]
        self.assertEqual(batches(pairs, 4, seed=1), batches(pairs, 4, seed=1))


if __name__ == '__main__':
    unittest.main()
