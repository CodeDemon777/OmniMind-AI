from app.modules.rag.embeddings import tokenize

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "how",
    "in", "is", "it", "of", "on", "or", "that", "the", "this", "to", "what",
    "when", "where", "which", "who", "why", "with",
}


def keyword_overlap_score(query: str, document: str) -> float:
    """Compute fraction of meaningful query tokens present in chunk text."""
    q_tokens = {t for t in tokenize(query) if t not in _STOPWORDS and len(t) > 1}
    if not q_tokens:
        return 0.0
    d_tokens = set(tokenize(document))
    return len(q_tokens & d_tokens) / len(q_tokens)


def hybrid_rerank_score(cosine_similarity: float, query: str, content: str) -> float:
    """Combine normalized pgvector cosine similarity with lexical keyword overlap."""
    sim = max(0.0, min(1.0, (cosine_similarity + 1.0) / 2.0))
    kw = keyword_overlap_score(query, content)
    return round(0.65 * sim + 0.35 * kw, 4)
