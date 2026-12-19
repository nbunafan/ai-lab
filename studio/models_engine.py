"""Local-only ONNX embeddings and schema-constrained Qwen inference."""
import json
import logging
import os
from importlib.util import find_spec
from threading import Lock
from functools import lru_cache
import numpy as np
from .download_models import MODELS

log = logging.getLogger(__name__)


class Encoder:
    def __init__(self, folder=MODELS):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        settings = ort.SessionOptions()
        settings.intra_op_num_threads = 2
        settings.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(folder / "bge.onnx"), settings,
                                            providers=["CPUExecutionProvider"])
        self.tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=200)
        self.tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")

    def encode(self, texts):
        tokens = self.tokenizer.encode_batch(texts)
        params = {name: np.array([getattr(t, key) for t in tokens], dtype=np.int64)
                  for name, key in (("input_ids", "ids"), ("attention_mask", "attention_mask"),
                                    ("token_type_ids", "type_ids"))}
        vectors = self.session.run(None, params)[0][:, 0, :]
        return vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-9)

    @lru_cache(maxsize=128)
    def query(self, text):
        return self.encode(["为这个句子生成表示以用于检索相关文章：" + text])[0]


class LocalModels:
    def __init__(self, folder=MODELS, use_llm=True):
        self.encoder = None
        self.llm = None
        self.model_path = folder / "qwen.gguf"
        self.lock = Lock()
        self.use_llm = use_llm and self.model_path.is_file() and find_spec("llama_cpp") is not None
        if (folder / "bge.onnx").is_file() and (folder / "tokenizer.json").is_file():
            try:
                self.encoder = Encoder(folder)
            except Exception as exc:
                log.warning("BGE unavailable (%s). Using lexical retrieval.", type(exc).__name__)

    def constrained(self, instruction, user, schema, max_tokens=84):
        if not self.use_llm:
            return None
        # llama.cpp shares a mutable KV cache per context. Serialize completions.
        with self.lock:
            try:
                from llama_cpp import Llama, LlamaGrammar
                if self.llm is None:
                    self.llm = Llama(model_path=str(self.model_path), n_ctx=2048,
                                     n_threads=min(6, os.cpu_count() or 2), n_batch=512,
                                     n_gpu_layers=0, seed=42, verbose=False)
                grammar = LlamaGrammar.from_json_schema(json.dumps(schema, ensure_ascii=False), verbose=False)
                user = user.replace("<|", "〈|").replace("|>", "|〉")
                text = (f"<|im_start|>system\n{instruction}<|im_end|>\n"
                        f"<|im_start|>user\n{user} /no_think<|im_end|>\n"
                        "<|im_start|>assistant\n<think>\n\n</think>\n\n")
                result = self.llm.create_completion(text, temperature=0, max_tokens=max_tokens,
                                                    grammar=grammar, seed=42,
                                                    stop=["<|im_end|>"], echo=False)
                return json.loads(result["choices"][0]["text"])
            except Exception as exc:
                log.warning("Structured generation unavailable (%s).", type(exc).__name__)
                if self.llm is None:
                    self.use_llm = False
                return None

    def close(self):
        with self.lock:
            if self.llm is not None:
                self.llm.close()
                self.llm = None
