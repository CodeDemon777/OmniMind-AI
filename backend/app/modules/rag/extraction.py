from dataclasses import dataclass
from pathlib import Path
import re


@dataclass(slots=True)
class ExtractedPage:
    page_number: int
    text: str


def clean_text(raw: str) -> str:
    """Normalize whitespace and strip control characters from extracted text."""
    text = raw.replace("\x00", " ").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_text_from_file(file_path: Path, extension: str) -> list[ExtractedPage]:
    """Extract structured page text from PDF, DOCX, TXT, or MD files."""
    ext = extension.lower()
    if ext == ".pdf":
        from pypdf import PdfReader

        pages: list[ExtractedPage] = []
        reader = PdfReader(str(file_path))
        for idx, page in enumerate(reader.pages, start=1):
            cleaned = clean_text(page.extract_text() or "")
            if cleaned:
                pages.append(ExtractedPage(page_number=idx, text=cleaned))
        return pages

    if ext == ".docx":
        import docx

        document = docx.Document(str(file_path))
        paragraphs = [p.text.strip() for p in document.paragraphs if p.text.strip()]
        for table in document.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    paragraphs.append(row_text)
        joined = clean_text("\n\n".join(paragraphs))
        return [ExtractedPage(page_number=1, text=joined)] if joined else []

    if ext in (".txt", ".md"):
        try:
            raw = file_path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raw = file_path.read_text(encoding="latin-1", errors="replace")
        cleaned = clean_text(raw)
        return [ExtractedPage(page_number=1, text=cleaned)] if cleaned else []

    raise ValueError(f"Unsupported document extension: {ext}")
