import hashlib
import importlib.util
import shutil
import struct
from typing import Any


def detect_capabilities() -> list[dict[str, Any]]:
    has_tesseract = bool(shutil.which("tesseract") and importlib.util.find_spec("pytesseract"))
    has_whisper = bool(
        importlib.util.find_spec("whisper") or importlib.util.find_spec("faster_whisper")
    )
    has_piper = bool(shutil.which("piper"))
    return [
        {
            "id": "image_inspector",
            "modality": "image",
            "name": "Image Header & Metadata Inspector",
            "available": True,
            "engine": "stdlib-struct",
            "detail": "Always available locally (PNG, JPEG, GIF, WEBP dimensions, format, SHA-256).",
        },
        {
            "id": "ocr_tesseract",
            "modality": "ocr",
            "name": "OCR (Tesseract)",
            "available": has_tesseract,
            "engine": "tesseract",
            "detail": (
                "Tesseract OCR is ready."
                if has_tesseract
                else "Optional: install Tesseract binary + `pip install pytesseract pillow`."
            ),
        },
        {
            "id": "stt_whisper",
            "modality": "stt",
            "name": "Speech-to-Text (Whisper)",
            "available": has_whisper,
            "engine": "whisper",
            "detail": (
                "Whisper STT engine is ready."
                if has_whisper
                else "Optional: run in Colab/Kaggle or `pip install faster-whisper`."
            ),
        },
        {
            "id": "tts_piper",
            "modality": "tts",
            "name": "Text-to-Speech (Piper)",
            "available": has_piper,
            "engine": "piper",
            "detail": (
                "Piper TTS binary is ready."
                if has_piper
                else "Optional: install Piper TTS CLI for local offline speech synthesis."
            ),
        },
    ]


def inspect_image_bytes(raw: bytes, filename: str) -> dict[str, Any]:
    """Extract format, dimensions, size, and SHA-256 from PNG/GIF/JPEG/WEBP headers."""
    fmt = "unknown"
    width: int | None = None
    height: int | None = None

    if raw.startswith(b"\x89PNG\r\n\x1a\n") and len(raw) >= 24:
        fmt = "PNG"
        width, height = struct.unpack(">II", raw[16:24])
    elif raw[:6] in (b"GIF87a", b"GIF89a") and len(raw) >= 10:
        fmt = "GIF"
        width, height = struct.unpack("<HH", raw[6:10])
    elif raw.startswith(b"\xff\xd8"):
        fmt = "JPEG"
        idx = 2
        while idx + 9 < len(raw):
            if raw[idx] != 0xFF:
                idx += 1
                continue
            marker = raw[idx + 1]
            if marker in (0xC0, 0xC1, 0xC2):
                height, width = struct.unpack(">HH", raw[idx + 5 : idx + 9])
                break
            length = struct.unpack(">H", raw[idx + 2 : idx + 4])[0]
            idx += 2 + length
    elif raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        fmt = "WEBP"

    return {
        "filename": filename,
        "format": fmt,
        "width": width,
        "height": height,
        "size_bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def try_ocr_bytes(raw: bytes) -> tuple[bool, str | None, str]:
    """Run Tesseract OCR if installed; otherwise gracefully report engine unavailable."""
    if not (shutil.which("tesseract") and importlib.util.find_spec("pytesseract")):
        return (
            False,
            None,
            "Tesseract OCR is not installed locally. Image metadata was still extracted safely.",
        )
    try:
        import io
        from PIL import Image  # type: ignore
        import pytesseract  # type: ignore

        text = pytesseract.image_to_string(Image.open(io.BytesIO(raw))).strip()
        return True, text, "OCR completed via Tesseract."
    except Exception as exc:
        return False, None, f"OCR failed: {exc}"
