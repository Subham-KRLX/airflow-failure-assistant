"""BM25 keyword search: the baseline every other method has to beat."""
import math
import re
from collections import Counter, defaultdict

WORD = re.compile(r'[a-z0-9_]+')


def tokenize(text):
    return WORD.findall(text.lower())


class BM25:
    """Rank documents by BM25 over their words.

    k1 limits how much a repeated word counts, and b how much long documents
    are pushed down. The values are the usual defaults.
    """

    def __init__(self, documents, k1=1.2, b=0.75):
        self.k1, self.b = k1, b
        self.postings = defaultdict(list)
        self.lengths = {}
        for number, text in documents.items():
            words = tokenize(text)
            self.lengths[number] = len(words)
            for word, count in Counter(words).items():
                self.postings[word].append((number, count))
        self.average_length = sum(self.lengths.values()) / max(len(self.lengths), 1)

    def idf(self, word):
        matches = len(self.postings[word])
        return math.log(1 + (len(self.lengths) - matches + 0.5) / (matches + 0.5))

    def search(self, text):
        """Return document numbers that share a word with text, best first."""
        scores = defaultdict(float)
        for word in set(tokenize(text)):
            if word not in self.postings:
                continue
            idf = self.idf(word)
            for number, count in self.postings[word]:
                length = self.lengths[number] / self.average_length
                scores[number] += idf * count * (self.k1 + 1) / (count + self.k1 * (1 - self.b + self.b * length))
        return sorted(scores, key=lambda number: (-scores[number], number))
