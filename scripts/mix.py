"""Mix BM25 and embedding results with reciprocal rank fusion.

BM25 is good at exact names such as an operator or an error class, and
embeddings at the same problem told in other words. Each bug gets
1 / (K + rank) from each list it is in, so a bug near the top of both lists
wins. Only ranks are used, so the two kinds of score never need to match.
"""
from collections import defaultdict

from scripts.bm25 import BM25
from scripts.embed import MODEL, Embeddings

K = 60  # the usual value: it keeps one list's top result from deciding alone


def fuse(rankings, k=K):
    """Return document numbers from all rankings, best combined rank first."""
    scores = defaultdict(float)
    for ranking in rankings:
        for rank, number in enumerate(ranking, start=1):
            scores[number] += 1 / (k + rank)
    return sorted(scores, key=lambda number: (-scores[number], number))


class Mix:
    def __init__(self, documents, model=MODEL, **embedding_options):
        self.bm25 = BM25(documents)
        self.embeddings = Embeddings(documents, model, **embedding_options)

    def search(self, text):
        return fuse([self.bm25.search(text), self.embeddings.search(text)])
