"""
Multilingual Semantic Embedder for Marathi, Hindi, English complaint matching.
Uses offline TF-IDF + trigram embeddings (dim=512) — no API calls, no rate limits.
Optionally upgrades to Gemini embeddings if API key available.
"""
import os
import re
import math
from typing import List, Optional, Any
import numpy as np
from llm_gateway import get_llm_gateway


def _fallback_embed(texts: List[str], dim: int = 512) -> List[List[float]]:
    """Offline TF-IDF style: word unigrams + char trigrams + bigrams. dim=512."""
    embeddings = []
    for text in texts:
        vec = np.zeros(dim, dtype=np.float32)
        cleaned = (text or "").lower()
        tokens = re.findall(r'\b\w+\b', cleaned)
        word_freq = {}
        for t in tokens:
            word_freq[t] = word_freq.get(t, 0) + 1
        for t, freq in word_freq.items():
            vec[abs(hash(t)) % dim] += math.log(1 + freq)
        for i in range(len(cleaned) - 2):
            vec[abs(hash(cleaned[i:i+3])) % dim] += 0.3
        for i in range(len(tokens) - 1):
            vec[abs(hash(tokens[i] + "_" + tokens[i+1])) % dim] += 0.5
        norm = np.linalg.norm(vec)
        if norm > 0:
            vec = vec / norm
        embeddings.append(vec.tolist())
    return embeddings


class MultilingualEmbedder:
    """
    Embeds text for semantic similarity comparison.
    Uses Gemini API if available, falls back to offline TF-IDF + trigram embeddings.
    Supports INCIDENT_EMBEDDER env var: "hybrid" (default) or "neural" (RealEmbeddingFunction).
    """

    def __init__(self):
        self.gemini_client: Optional[Any] = None
        self.neural_fn = None
        mode = os.getenv("INCIDENT_EMBEDDER", "hybrid").strip().lower()
        self.mode = mode
        if self.mode == "neural":
            try:
                from agents.rag_duplicate_agent import RealEmbeddingFunction
                self.neural_fn = RealEmbeddingFunction()
                print("[MultilingualEmbedder] Neural RealEmbeddingFunction active.")
            except Exception as e:
                print(f"[MultilingualEmbedder] Neural load failed, falling back to hybrid: {e}")
                self.neural_fn = None
                self.mode = "hybrid"

        self.gemini_client = get_llm_gateway().get_client()
        if self.gemini_client:
            print("[MultilingualEmbedder] Gemini embeddings active.")

    def embed(self, texts: List[str]) -> List[List[float]]:
        if self.gemini_client:
            embs = get_llm_gateway().embed_texts(texts, client_override=self.gemini_client)
            if embs is not None:
                return embs
        return _fallback_embed(texts)

    def compute_similarity(self, text_a: str, text_b: str) -> float:
        if not text_a or not text_b:
            return 0.0
        mode = os.getenv("INCIDENT_EMBEDDER", getattr(self, "mode", "hybrid")).strip().lower()
        if mode == "neural":
            try:
                if self.neural_fn is None:
                    from agents.rag_duplicate_agent import RealEmbeddingFunction
                    self.neural_fn = RealEmbeddingFunction()
                embs = self.neural_fn([text_a, text_b])
                v1, v2 = np.array(embs[0]), np.array(embs[1])
                cosine = float(np.dot(v1, v2))
                return round(float(max(0.0, min(1.0, cosine))), 4)
            except Exception as e:
                pass

        try:
            embs = _fallback_embed([text_a, text_b])
            v1, v2 = np.array(embs[0]), np.array(embs[1])
            return round(float(max(0.0, min(1.0, np.dot(v1, v2)))), 4)
        except Exception:
            return 0.0


_SHARED_EMBEDDER: Optional[MultilingualEmbedder] = None


def get_shared_embedder() -> MultilingualEmbedder:
    """Return the process-wide shared MultilingualEmbedder instance."""
    global _SHARED_EMBEDDER
    if _SHARED_EMBEDDER is None:
        _SHARED_EMBEDDER = MultilingualEmbedder()
    return _SHARED_EMBEDDER
