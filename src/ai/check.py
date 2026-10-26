"""Check that the AI provider works, feature by feature. Run from the project root:

    python -m src.ai.check

Prints PASS / FAIL for: settings, plain text (chat answers), structured JSON (routing, exams,
quick add), embeddings (meaning search) and image reading (photos of notes, LIB-13). Never prints
the API key. Each check is one small request, so it costs almost nothing of the free quota.
"""

import struct
import sys
import zlib

from src.ai.llm import LLMError, get_llm
from src.core.config import get_settings
from src.models.schemas import OcrResult, QuickAdd


def _test_png(size: int = 96) -> bytes:
    """A real PNG (white square with a black bar), big enough for vision models to accept."""
    rows = b""
    for y in range(size):
        dark = size // 3 <= y < size // 3 + 8
        rows += b"\x00" + bytes(0 if dark and 8 <= x < size - 8 else 255 for x in range(size))

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    header = struct.pack(">IIBBBBB", size, size, 8, 0, 0, 0, 0)  # 8-bit grayscale
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


def _line(ok: bool, name: str, detail: str) -> bool:
    print(f"  {'PASS' if ok else 'FAIL'}  {name:<22} {detail}")
    return ok


def main() -> int:
    """Run every check; exit code 0 when all pass."""
    settings = get_settings()
    key = settings.GEMINI_API_KEY
    print(f"Provider: {settings.LLM_PROVIDER}   chat model: {settings.GEMINI_CHAT_MODEL}")
    if settings.LLM_PROVIDER != "gemini":
        print("  Offline mode (LLM_PROVIDER=stub): no AI is used. Set LLM_PROVIDER=gemini in .env.")
        return 1
    key_detail = f"set ({len(key)} characters)" if key else "missing in .env"
    if not _line(bool(key), "API key", key_detail):
        return 1
    try:
        llm = get_llm()
    except LLMError as exc:
        _line(False, "Connect", str(exc))
        return 1

    results = []
    try:
        text = llm.generate_text("Reply with exactly one word.", "Say: ready")
        results.append(_line(bool(text), "Text (chat answers)", repr(text[:40])))
    except LLMError as exc:
        results.append(_line(False, "Text (chat answers)", str(exc)))
    try:
        reply = llm.generate_json(
            "Put the answer in `text`.", "What is 2 + 3? One digit.", QuickAdd
        )
        results.append(_line(True, "JSON (routing, exams)", f"text={reply.text!r}"))
    except LLMError as exc:
        results.append(_line(False, "JSON (routing, exams)", str(exc)))
    try:
        vectors = llm.embed(["recursion base case"])
        ok = bool(vectors and vectors[0])
        detail = f"{len(vectors[0])} numbers per text" if ok else "provider returned no vectors"
        results.append(_line(ok, "Embeddings (search)", detail))
    except LLMError as exc:
        results.append(_line(False, "Embeddings (search)", str(exc)))
    try:
        ocr = llm.read_image("Read the text in this image.", _test_png(), "image/png", OcrResult)
        results.append(_line(True, "Images (photo notes)", f"confidence={ocr.confidence}"))
    except LLMError as exc:
        results.append(_line(False, "Images (photo notes)", str(exc)))

    print(f"{sum(results)}/{len(results)} AI features work. LLM calls made: {llm.calls}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
