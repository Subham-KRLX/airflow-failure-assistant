"""Build the files the demo page needs, so it can search inside the browser.

Usage: .venv/bin/python scripts/export_demo.py --model data/models/minilm-airflow

Writes the model as an 8-bit ONNX file, the past bugs with the files their
fixes changed, one vector per bug, and a place on the page's map for each bug.
Needs: onnx, onnxruntime, onnxscript, scikit-learn.
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.embed import Embeddings  # noqa: E402
from scripts.evaluate import BUGS, KEY, MAX_FIX_FILES, document_text  # noqa: E402

OUTPUT = ROOT / 'demo/data'
# Real 2026 bugs to try in the demo. The last one is a miss, to show the limits.
EXAMPLES = {
    61913: 'Celery traceback',
    62398: 'Pod left running',
    62414: 'Empty log download',
    60075: 'One it gets wrong',
}
MODEL_FILES = ('config.json', 'tokenizer.json', 'tokenizer_config.json')


def demo_bug(bug, fix_files):
    """Keep only what the page shows. Very big fixes give no files, as in evaluate.py."""
    return {
        'number': bug['number'],
        'title': bug['title'],
        'closed': bug['closed_at'],
        'fixes': [{'number': fix['number'], 'title': fix['title']} for fix in bug['fixes']],
        'files': fix_files if len(fix_files) <= MAX_FIX_FILES else [],
    }


def demo_example(bug, label, fix_files):
    """Return a bug as a user would paste it, with what its fix really changed."""
    return {
        'label': label,
        'number': bug['number'],
        'opened': bug['created_at'],
        'text': f"{bug['title']}\n\n{bug['body']}".replace('\r\n', '\n').strip(),
        'files': fix_files,
    }


def to_int8(vectors):
    """Store unit vectors in a quarter of the space. Divide by 127 to read them."""
    return np.round(np.asarray(vectors) * 127).astype(np.int8)


def to_map(places):
    """Scale 2D places to 0-65535 on each axis, stored as x, y pairs."""
    places = np.asarray(places, dtype=np.float64)
    low, high = places.min(axis=0), places.max(axis=0)
    return np.round((places - low) / (high - low) * 65535).astype('<u2')


def map_places(vectors):
    """Put every bug on a flat map where similar bugs are close together."""
    from sklearn.manifold import TSNE

    return TSNE(metric='cosine', init='pca', random_state=7).fit_transform(np.asarray(vectors))


def export_model(source, target):
    """Save the model as ONNX with 8-bit weights, which is about 4 times smaller."""
    import torch
    from onnxruntime.quantization import QuantType, quantize_dynamic
    from transformers import AutoModel

    bert = AutoModel.from_pretrained(source, attn_implementation='eager').eval()

    class TokenVectors(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.bert = bert

        def forward(self, input_ids, attention_mask, token_type_ids):
            return self.bert(input_ids=input_ids, attention_mask=attention_mask,
                             token_type_ids=token_type_ids).last_hidden_state

    inputs = ['input_ids', 'attention_mask', 'token_type_ids']
    ids = torch.randint(1000, 2000, (2, 16))
    (target / 'onnx').mkdir(parents=True, exist_ok=True)
    full = target / 'onnx/model.onnx'
    torch.onnx.export(
        TokenVectors(), (ids, torch.ones_like(ids), torch.zeros_like(ids)), str(full),
        input_names=inputs, output_names=['last_hidden_state'],
        dynamic_axes={name: {0: 'batch', 1: 'sequence'} for name in [*inputs, 'last_hidden_state']},
        opset_version=17, dynamo=False)
    quantize_dynamic(str(full), str(target / 'onnx/model_quantized.onnx'),
                     weight_type=QuantType.QInt8, per_channel=True)
    full.unlink()
    for name in MODEL_FILES:
        shutil.copy(Path(source) / name, target / name)


def main():
    parser = argparse.ArgumentParser(description='Build the files of the demo page.')
    parser.add_argument('--model', required=True, help='folder of the fine-tuned model')
    parser.add_argument('--output', type=Path, default=OUTPUT)
    args = parser.parse_args()

    with BUGS.open() as file:
        bugs = {bug['number']: bug for bug in map(json.loads, file)}
    with KEY.open() as file:
        fix_files = {entry['number']: entry['fix_files'] for entry in map(json.loads, file)}

    args.output.mkdir(parents=True, exist_ok=True)
    index = Embeddings({number: document_text(bug) for number, bug in bugs.items()}, args.model)
    to_int8(index.vectors).tofile(args.output / 'vectors.bin')
    to_map(map_places(index.vectors)).tofile(args.output / 'map.bin')
    records = [demo_bug(bugs[number], fix_files[number]) for number in index.numbers]
    (args.output / 'bugs.json').write_text(json.dumps(records, separators=(',', ':')))
    examples = [demo_example(bugs[number], label, fix_files[number]) for number, label in EXAMPLES.items()]
    (args.output / 'examples.json').write_text(json.dumps(examples, indent=1))
    export_model(args.model, args.output / 'model')
    for path in sorted(args.output.rglob('*')):
        if path.is_file():
            print(f'{path.relative_to(args.output)}: {path.stat().st_size / 1e6:.1f} MB')


if __name__ == '__main__':
    main()
