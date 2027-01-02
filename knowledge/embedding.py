"""Sentence Transformers MiniLM on CPU, with attention-masked mean pooling."""

from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from knowledge.prepare import CACHE, FILES, verified


class Encoder:
    def __init__(self):
        for name, digest in FILES.items():
            if not verified(CACHE / Path(name).name, digest):
                raise ValueError("Run python -m knowledge.prepare before indexing.")
        self.tokenizer = Tokenizer.from_file(str(CACHE / "tokenizer.json"))
        # The published tokenizer defaults can otherwise silently shorten a passage.
        self.tokenizer.no_truncation()
        self.tokenizer.no_padding()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(CACHE / "model_quint8_avx2.onnx"),
            options,
            providers=["CPUExecutionProvider"],
        )

    def encode(self, text: str) -> np.ndarray:
        encoded = self.tokenizer.encode(text)
        if len(encoded.ids) > 256:
            raise ValueError("MiniLM input exceeds 256 tokens.")
        inputs = {
            "input_ids": np.array([encoded.ids], dtype=np.int64),
            "token_type_ids": np.array([encoded.type_ids], dtype=np.int64),
            "attention_mask": np.array([encoded.attention_mask], dtype=np.int64),
        }
        hidden = self.session.run(None, inputs)[0][0]
        vector = hidden[np.array(encoded.attention_mask, dtype=bool)].mean(axis=0)
        return vector / np.linalg.norm(vector)
