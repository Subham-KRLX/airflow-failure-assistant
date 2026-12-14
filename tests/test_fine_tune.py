import unittest

import torch
import torch.nn.functional as F

from scripts.fine_tune import contrastive_loss, train


class ContrastiveLossTests(unittest.TestCase):
    def test_matching_pairs_give_a_low_loss(self):
        vectors = torch.eye(3)
        swapped = vectors[[1, 0, 2]]
        self.assertLess(contrastive_loss(vectors, vectors), contrastive_loss(vectors, swapped))

    def test_perfect_match_is_near_zero(self):
        self.assertLess(contrastive_loss(torch.eye(4), torch.eye(4)).item(), 1e-6)


class TrainTests(unittest.TestCase):
    def test_loss_goes_down_on_a_tiny_model(self):
        # Bug n's texts share the word "wN", so a model that learns word
        # vectors can match each report to its earlier bug.
        words = {f'w{n}': n for n in range(8)}
        table = torch.nn.EmbeddingBag(len(words), 4, mode='mean')

        def encode(texts):
            ids = [torch.tensor([words[w] for w in text.split()]) for text in texts]
            offsets = torch.tensor([0] + [len(i) for i in ids[:-1]]).cumsum(0)
            return F.normalize(table(torch.cat(ids), offsets), dim=-1)

        pairs = [(n, n + 100) for n in range(8)]
        losses = train(encode, list(table.parameters()), pairs,
                       lambda n: f'w{n}', lambda n: f'w{n - 100}',
                       epochs=30, batch_size=8, lr=0.1, seed=0)
        self.assertLess(losses[-1], losses[0] / 2)


if __name__ == '__main__':
    unittest.main()
