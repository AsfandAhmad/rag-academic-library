from sentence_transformers import SentenceTransformer
from typing import List
import os
import threading
import torch

# SciBERT - domain specific for academic/scientific text (as mentioned in paper)
MODEL_NAME = os.getenv("EMBEDDING_MODEL") or "allenai/scibert_scivocab_uncased"


class Embedder:
    _instance = None  # singleton
    _lock = threading.Lock()

    def __init__(self):
        print(f"🔄 Loading embedding model: {MODEL_NAME}")
        device = "cuda" if torch.cuda.is_available() else "cpu"
        self.name = MODEL_NAME
        self.model = SentenceTransformer(MODEL_NAME, device=device)
        self.dimension = self.model.get_sentence_embedding_dimension()
        print(f"✅ Embedding model loaded on {device}")

    @classmethod
    def get_instance(cls):
        """Singleton - load model only once."""
        with cls._lock:
            if cls._instance is None:
                cls._instance = cls()
        return cls._instance

    def embed_text(self, text: str) -> List[float]:
        """Embed a single string."""
        return self.embed_batch([text])[0]

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """Embed a list of strings (faster than one by one)."""
        embeddings = self.model.encode(texts, batch_size=32, show_progress_bar=False, convert_to_tensor=False)
        return [e.tolist() for e in embeddings]


def get_embedder() -> Embedder:
    return Embedder.get_instance()
