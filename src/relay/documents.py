"""Read and chunk documents with Docling.

Docling is imported inside the functions because it is slow to load, and most
relay commands do not need it.
"""

import re
from pathlib import Path

_TOKEN = re.compile(r"\w{1,8}|[^\w\s]")


def _tokenizer(max_tokens: int):
    """An approximate token counter that works with any embedding model."""
    from docling_core.transforms.chunker.tokenizer.base import BaseTokenizer

    class ApproxTokenizer(BaseTokenizer):
        limit: int

        def count_tokens(self, text: str) -> int:
            return len(_TOKEN.findall(text))

        def get_max_tokens(self) -> int:
            return self.limit

        def get_tokenizer(self):
            return self.count_tokens

    return ApproxTokenizer(limit=max_tokens)


def _convert(path: str | None, text: str | None):
    from docling.datamodel.base_models import InputFormat
    from docling.document_converter import DocumentConverter

    converter = DocumentConverter()
    if path and not path.startswith(("http://", "https://")):
        file = Path(path).expanduser()
        if not file.is_file():
            raise ValueError(f"file not found: {path}")
        if file.suffix.lower() == ".txt":
            text, path = file.read_text(encoding="utf-8"), None
        else:
            path = str(file)
    if path:
        return converter.convert(path).document
    return converter.convert_string(text, InputFormat.MD).document


def load_chunks(
    *, path: str | None = None, text: str | None = None, max_tokens: int = 256
) -> list[str]:
    """Chunks of one file, URL or string, each prefixed with its headings."""
    if max_tokens < 16:
        raise ValueError("max_tokens must be at least 16")
    if not path and not (text or "").strip():
        raise ValueError("there is no text to embed")

    from docling.chunking import HybridChunker

    document = _convert(path, text)
    chunker = HybridChunker(tokenizer=_tokenizer(max_tokens))
    return [chunker.contextualize(c) for c in chunker.chunk(dl_doc=document)]
