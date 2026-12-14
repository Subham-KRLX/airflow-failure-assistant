import tempfile
import unittest
from pathlib import Path

import numpy as np

from scripts.embed import Embeddings, cached_vectors

# A stand-in for the model: each known word points along its own axis.
AXES = {'scheduler': [1, 0, 0], 'ui': [0, 1, 0], 'mysql': [0, 0, 1]}


def fake_encode(texts):
    vectors = []
    for text in texts:
        vector = np.sum([AXES[word] for word in text.split() if word in AXES] or [[0, 0, 0]], axis=0)
        norm = np.linalg.norm(vector)
        vectors.append(vector / norm if norm else vector)
    return np.array(vectors, dtype=float)


class EmbeddingsTests(unittest.TestCase):
    def setUp(self):
        self.index = Embeddings({1: 'ui button', 2: 'scheduler mysql', 3: 'scheduler'},
                                encode=fake_encode, cache_dir=None)

    def test_ranks_the_closest_meaning_first(self):
        self.assertEqual(self.index.search('scheduler hangs'), [3, 2, 1])

    def test_returns_every_document(self):
        self.assertEqual(sorted(self.index.search('nothing known')), [1, 2, 3])

    def test_ties_go_to_the_lower_number(self):
        index = Embeddings({5: 'ui', 4: 'ui'}, encode=fake_encode, cache_dir=None)
        self.assertEqual(index.search('ui'), [4, 5])


class CacheTests(unittest.TestCase):
    def test_encodes_once_for_the_same_texts(self):
        calls = []

        def counting_encode(texts):
            calls.append(texts)
            return fake_encode(texts)

        with tempfile.TemporaryDirectory() as folder:
            first = cached_vectors(['ui', 'mysql'], 'org/model', counting_encode, Path(folder))
            second = cached_vectors(['ui', 'mysql'], 'org/model', counting_encode, Path(folder))
            cached_vectors(['ui'], 'org/model', counting_encode, Path(folder))
        self.assertEqual(len(calls), 2)
        np.testing.assert_array_equal(first, second)

    def test_encodes_again_when_a_local_model_changes(self):
        calls = []

        def counting_encode(texts):
            calls.append(texts)
            return fake_encode(texts)

        with tempfile.TemporaryDirectory() as folder:
            model, cache = Path(folder) / 'model', Path(folder) / 'cache'
            model.mkdir()
            (model / 'model.safetensors').write_bytes(b'old weights')
            cached_vectors(['ui'], str(model), counting_encode, cache)
            cached_vectors(['ui'], str(model), counting_encode, cache)
            (model / 'model.safetensors').write_bytes(b'new weights')
            cached_vectors(['ui'], str(model), counting_encode, cache)
        self.assertEqual(len(calls), 2)


if __name__ == '__main__':
    unittest.main()
