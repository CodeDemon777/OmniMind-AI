import hashlib
import math
import re

import httpx

from app.core.config import get_settings

settings = get_settings()

_WORD_RE = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    return _WORD_RE.findall(text.lower())


def _normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0.0:
        return vec
    return [v / norm for v in vec]


def _fit_dimension(vec: list[float], target_dim: int) -> list[float]:
    if len(vec) == target_dim:
        return _normalize(vec)
    if len(vec) > target_dim:
        return _normalize(vec[:target_dim])
    return _normalize(vec + [0.0] * (target_dim - len(vec)))


def compute_local_hash_embedding(text: str, dim: int = 384) -> list[float]:
    """
    Deterministic signed feature-hashing vector combining unigrams, bigrams,
    and character trigrams. Provides zero-cost local cosine search in pgvector
    when neural embedding models (Sentence Transformers / Ollama) are unavailable.
    """
    vec = [0.0] * dim
    tokens = tokenize(text)
    if not tokens:
        return vec

    features: list[tuple[str, float]] = []
    for tok in tokens:
        features.append((f"w:{tok}", 2.0))
        if len(tok) >= 4:
            for i in range(len(tok) - 2):
                features.append((f"c:{tok[i:i+3]}", 0.35))
    for i in range(len(tokens) - 1):
        features.append((f"b:{tokens[i]}_{tokens[i+1]}", 1.25))

    for feat, weight in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign * weight

    return _normalize(vec)


def _try_ollama_embed(texts: list[str], dim: int) -> list[list[float]] | None:
    url = settings.ollama_base_url.rstrip("/") + "/api/embed"
    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.post(
                url,
                json={"model": settings.ollama_embedding_model, "input": texts},
            )
            if resp.status_code != 200:
                return None
            embeddings = resp.json().get("embeddings")
            if not embeddings or len(embeddings) != len(texts):
                return None
            return [_fit_dimension(e, dim) for e in embeddings]
    except Exception:
        return None


def _try_sentence_transformers_embed(texts: list[str], dim: int) -> list[list[float]] | None:
    try:
        from sentence_transformers import SentenceTransformer  # type: ignore
    except ImportError:
        return None
    try:
        model = SentenceTransformer(settings.sentence_transformer_model)
        encoded = model.encode(texts, normalize_embeddings=True)
        return [_fit_dimension(list(map(float, row)), dim) for row in encoded]
    except Exception:
        return None


def embed_texts(texts: list[str]) -> tuple[list[list[float]], str, str]:
    """
    Generate normalized embeddings using configured provider.
    Returns (vectors, provider_name, model_name).
    """
    dim = settings.embedding_dim
    mode = settings.embedding_provider.lower().strip()

    if mode == "sentence_transformers":
        st = _try_sentence_transformers_embed(texts, dim)
        if st is not None:
            return st, "sentence_transformers", settings.sentence_transformer_model

    if mode in ("ollama", "auto"):
        ol = _try_ollama_embed(texts, dim)
        if ol is not None:
            return ol, "ollama", settings.ollama_embedding_model

    if mode == "auto":
        st = _try_sentence_transformers_embed(texts, dim)
        if st is not None:
            return st, "sentence_transformers", settings.sentence_transformer_model

    # Guaranteed zero-cost local fallback
    return (
        [compute_local_hash_embedding(t, dim=dim) for t in texts],
        "local_hash",
        f"blake2b-tfidf-{dim}d",
    )


def active_embedding_info() -> dict[str, str | int]:
    """Report configured embedding strategy without triggering slow model downloads."""
    return {
        "configured_mode": settings.embedding_provider,
        "embedding_dim": settings.embedding_dim,
        "ollama_model": settings.ollama_embedding_model,
        "sentence_transformer_model": settings.sentence_transformer_model,
        "fallback": f"local_hash (blake2b-tfidf-{settings.embedding_dim}d)",
    }
