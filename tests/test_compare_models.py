import unittest

from scripts.compare_models import average_runs, gain


class CompareModelsTests(unittest.TestCase):
    def test_averages_runs_bug_by_bug(self):
        self.assertEqual(average_runs([[1.0, 0.0], [0.0, 0.0]]), [0.5, 0.0])

    def test_same_gain_on_every_bug_has_no_spread(self):
        self.assertEqual(gain([0.0, 0.5], [0.5, 1.0]), (0.5, 0.5, 0.5))

    def test_mixed_result_has_a_range_around_zero(self):
        mean, low, high = gain([1.0, 0.0] * 20, [0.0, 1.0] * 20)
        self.assertEqual(mean, 0)
        self.assertLess(low, 0)
        self.assertGreater(high, 0)

    def test_rejects_scores_of_different_bugs(self):
        with self.assertRaises(ValueError):
            gain([1.0], [1.0, 0.0])


if __name__ == '__main__':
    unittest.main()
