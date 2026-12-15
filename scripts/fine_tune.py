"""Fine-tune the embedding model on related Airflow bugs with PyTorch.

Usage: .venv/bin/python scripts/fine_tune.py --out data/models/minilm-airflow

Each training example is a bug report and an earlier related bug, as the
search sees them: the new report alone, the old bug with its fix. In every
batch the model must pick the right old bug for each report out of all the old
bugs in the batch, so the other ones act as wrong answers for free. The loss
is cross-entropy over the cosine similarities (in-batch negatives).

Only train bugs are used. The saved model can then be measured with
scripts/evaluate.py --model <out>.
"""
import argparse
import json
import sys
from pathlib import Path

import torch
import torch.nn.functional as F

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.embed import MODEL  # noqa: E402
from scripts.evaluate import BUGS, KEY, SPLIT, document_text, query_text  # noqa: E402
from scripts.train_pairs import batches, training_pairs  # noqa: E402

TEMPERATURE = 0.05  # divides the similarities, so the right answer stands out more


def contrastive_loss(queries, documents, temperature=TEMPERATURE):
    """Loss for unit vectors where queries[i] belongs with documents[i]."""
    scores = queries @ documents.T / temperature
    return F.cross_entropy(scores, torch.arange(len(queries), device=scores.device))


def train(encode, parameters, pairs, query_of, document_of, epochs, batch_size, lr, seed):
    """Train in place and return the mean loss of each epoch.

    encode turns a list of texts into unit vectors with gradients; query_of and
    document_of give the text of a bug number.
    """
    torch.manual_seed(seed)
    optimizer = torch.optim.AdamW(parameters, lr=lr)
    losses = []
    for epoch in range(epochs):
        total, steps = 0.0, 0
        for batch in batches(pairs, batch_size, seed + epoch):
            if len(batch) < 2:
                continue  # one example has no wrong answers to learn from
            queries = encode([query_of(a) for a, _ in batch])
            documents = encode([document_of(b) for _, b in batch])
            loss = contrastive_loss(queries, documents)
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            total, steps = total + loss.item(), steps + 1
        losses.append(total / steps)
        print(f'epoch {epoch + 1}: loss {losses[-1]:.4f}', flush=True)
    return losses


def device():
    if torch.cuda.is_available():
        return 'cuda'
    if torch.backends.mps.is_available():
        return 'mps'
    return 'cpu'


def main():
    parser = argparse.ArgumentParser(description='Fine-tune the embedding model on train bugs.')
    parser.add_argument('--out', type=Path, required=True, help='folder to save the model in')
    parser.add_argument('--model', default=MODEL, help='model to start from')
    parser.add_argument('--min-score', type=float, default=0.0,
                        help='keep only answer-key pairs with at least this score (links always kept)')
    parser.add_argument('--epochs', type=int, default=1)
    parser.add_argument('--batch-size', type=int, default=32)
    parser.add_argument('--lr', type=float, default=2e-5)
    parser.add_argument('--seed', type=int, default=7)
    args = parser.parse_args()

    with BUGS.open() as file:
        bugs = {bug['number']: bug for bug in map(json.loads, file)}
    with KEY.open() as file:
        key = {entry['number']: entry for entry in map(json.loads, file)}
    pairs = training_pairs(key, json.loads(SPLIT.read_text()), args.min_score)
    print(f'{len(pairs)} training pairs', flush=True)

    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(args.model, device=device())
    model.train()

    def encode(texts):
        features = {name: value.to(model.device) if torch.is_tensor(value) else value
                    for name, value in model.preprocess(texts).items()}
        return F.normalize(model(features)['sentence_embedding'], dim=-1)

    train(encode, list(model.parameters()), pairs,
          lambda n: query_text(bugs[n]), lambda n: document_text(bugs[n]),
          args.epochs, args.batch_size, args.lr, args.seed)
    model.eval()
    model.save(str(args.out))
    print(f'saved to {args.out}')


if __name__ == '__main__':
    main()
