from dataclasses import dataclass

from app.modules.llm.base import estimate_tokens
from app.modules.rag.extraction import ExtractedPage


@dataclass(slots=True)
class TextChunk:
    chunk_index: int
    page_number: int
    content: str
    token_count: int


def chunk_pages(
    pages: list[ExtractedPage],
    *,
    chunk_size: int = 800,
    chunk_overlap: int = 120,
) -> list[TextChunk]:
    """Split extracted pages into overlapping character-window chunks preserving sentence boundaries."""
    if chunk_size <= 50:
        raise ValueError("chunk_size must be greater than 50.")
    if chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be smaller than chunk_size.")

    chunks: list[TextChunk] = []
    chunk_index = 0
    step = chunk_size - chunk_overlap

    for page in pages:
        text = page.text
        if not text:
            continue
        start = 0
        length = len(text)
        while start < length:
            end = min(length, start + chunk_size)
            if end < length:
                # Prefer breaking at a paragraph or sentence boundary
                boundary = max(
                    text.rfind("\n\n", start + chunk_size // 2, end),
                    text.rfind(". ", start + chunk_size // 2, end),
                    text.rfind(" ", start + chunk_size // 2, end),
                )
                if boundary > start:
                    end = boundary + (1 if text[boundary] == "." else 0)

            snippet = text[start:end].strip()
            if snippet:
                chunks.append(
                    TextChunk(
                        chunk_index=chunk_index,
                        page_number=page.page_number,
                        content=snippet,
                        token_count=estimate_tokens(snippet),
                    )
                )
                chunk_index += 1

            if end >= length:
                break
            start = max(start + 1, end - chunk_overlap)
            if start >= length:
                break
            # Keep progress strictly moving forward
            if end - chunk_overlap <= start - step:
                start += step

    return chunks
