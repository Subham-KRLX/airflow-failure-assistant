"""Embedding search: rank bugs by how close their meaning is, not their words.

A small pretrained model turns each text into a vector. Texts about the same
problem get vectors that point the same way even when they use different
words, so bugs are ranked by cosine similarity to the query.
"""
import hashlib
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / 'data/cache'
MODEL = 'sentence-transformers/all-MiniLM-L6-v2'


def load_model(name):
    """Return a function that turns texts into unit-length vectors."""
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(name)

    def encode(texts):
        return model.encode(texts, batch_size=32, normalize_embeddings=True, convert_to_numpy=True)

    return encode


def model_version(model):
    """Return a short hash of a local model's weights, or '' for a hub model.

    A fine-tuned model saved again to the same folder gets new weights, so its
    old cached vectors must not be reused.
    """
    weights = sorted(Path(model).glob('*.safetensors')) if Path(model).is_dir() else []
    digest = hashlib.sha256()
    for path in weights:
        digest.update(path.read_bytes())
    return digest.hexdigest()[:8] if weights else ''


def cached_vectors(texts, model, encode, cache_dir):
    """Encode texts once and reuse the vectors while the texts and model stay the same."""
    digest = hashlib.sha256('\0'.join(texts).encode()).hexdigest()[:16]
    name = model.strip('/').replace('/', '_')
    version = model_version(model)
    path = cache_dir / f"{name}{'-' + version if version else ''}-{digest}.npy"
    if path.exists():
        return np.load(path)
    vectors = encode(texts)
    cache_dir.mkdir(parents=True, exist_ok=True)
    np.save(path, vectors)
    return vectors


class Embeddings:
    """Rank documents by the cosine similarity of their vectors to the query."""

    def __init__(self, documents, model=MODEL, encode=None, cache_dir=CACHE):
        self.encode = encode or load_model(model)
        self.numbers = list(documents)
        texts = [documents[number] for number in self.numbers]
        if cache_dir:
            self.vectors = cached_vectors(texts, model, self.encode, cache_dir)
        else:
            self.vectors = np.asarray(self.encode(texts))

    def scored(self, text):
        """Return (document number, similarity) pairs, most similar first."""
        scores = self.vectors @ np.asarray(self.encode([text]))[0]
        order = sorted(range(len(self.numbers)), key=lambda i: (-scores[i], self.numbers[i]))
        return [(self.numbers[i], float(scores[i])) for i in order]

    def search(self, text):
        """Return all document numbers, most similar first."""
        return [number for number, _ in self.scored(text)]
