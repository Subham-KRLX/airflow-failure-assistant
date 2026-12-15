"""Pick the pairs of bugs used to fine-tune the embedding model.

Each pair is a bug and an earlier bug the answer key calls related. Only bugs
in the train part of the date split are used, so tuning and testing stay
unseen. A check of 118 pairs found shared-file pairs often wrong, so min_score can
keep only the stronger ones; pairs where one report links the other are always
kept.
"""
import random


def training_pairs(key, split, min_score=0.0):
    """Return (bug, earlier related bug) number pairs from the train part."""
    pairs = []
    for number in sorted(key):
        if split[str(number)] != 'train':
            continue
        for item in key[number]['related']:
            if item['linked'] or item['score'] >= min_score:
                pairs.append((number, item['number']))
    return pairs


def batches(pairs, size, seed):
    """Shuffle pairs into batches where no bug appears twice.

    During training the other documents in a batch count as wrong answers, so
    a bug that appeared twice would be both a right and a wrong answer.
    """
    waiting = list(pairs)
    random.Random(seed).shuffle(waiting)
    result = []
    while waiting:
        batch, seen, left = [], set(), []
        for pair in waiting:
            if len(batch) < size and not seen & set(pair):
                batch.append(pair)
                seen.update(pair)
            else:
                left.append(pair)
        result.append(batch)
        waiting = left
    return result
