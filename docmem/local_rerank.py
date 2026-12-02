"""CPU ONNX cross-encoder reranking from a pre-provisioned model directory."""

import json
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer


class LocalReranker:
    def __init__(self, directory: Path):
        directory = Path(directory)
        self.tokenizer = Tokenizer.from_file(str(directory / 'tokenizer.json'))
        config = json.loads((directory / 'config.json').read_text())
        self.context = int(config['max_position_embeddings'])
        self.cls = self.tokenizer.token_to_id('[CLS]')
        self.sep = self.tokenizer.token_to_id('[SEP]')
        if self.cls is None or self.sep is None:
            raise ValueError('local reranker requires a BERT tokenizer with CLS and SEP tokens')
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        self.session = ort.InferenceSession(str(directory / 'onnx/model_quantized.onnx'),
                                            sess_options=options, providers=['CPUExecutionProvider'])

    def scores(self, question: str, documents: list[str]) -> list[float]:
        query = self.tokenizer.encode(question, add_special_tokens=False).ids
        capacity = self.context - len(query) - 3
        if capacity < 1:
            raise ValueError('question exceeds the local reranker model context')
        scores = []
        for document in documents:
            tokens = self.tokenizer.encode(document, add_special_tokens=False).ids
            chunks = [tokens[i:i + capacity] for i in range(0, len(tokens), capacity)] or [[]]
            chunk_scores = []
            for chunk in chunks:
                ids = [self.cls, *query, self.sep, *chunk, self.sep]
                types = [0] * (len(query) + 2) + [1] * (len(chunk) + 1)
                inputs = {'input_ids': np.array([ids], dtype=np.int64),
                          'attention_mask': np.ones((1, len(ids)), dtype=np.int64),
                          'token_type_ids': np.array([types], dtype=np.int64)}
                chunk_scores.append(float(self.session.run(None, inputs)[0].reshape(-1)[0]))
            scores.append(max(chunk_scores))
        return scores


def rerank(question: str, hits: list[dict], k: int, model_dir: Path) -> list[dict]:
    usable = [h for h in hits if h['status'] == 'ok']
    if not usable:
        return hits[:k]
    scores = LocalReranker(model_dir).scores(question, [h['path'] + '\n\n' + h['text'] for h in usable])
    order = sorted(range(len(usable)), key=lambda i: -scores[i])
    return [{**usable[i], 'rerank': scores[i]} for i in order[:k]]
