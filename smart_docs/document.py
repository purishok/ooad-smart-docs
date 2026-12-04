"""Documents and the GoF Decorator pattern over them."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
import sqlite3
from time import perf_counter

from smart_docs.ocr import OcrEngine


class Document(ABC):
    @property
    @abstractmethod
    def key(self) -> str:
        """A string that identifies this document's content (used as the cache key)."""

    @abstractmethod
    def parse(self) -> str:
        """Return the text of the document."""


class FileDocument(Document, ABC):
    def __init__(self, path: str | Path):
        self.path = Path(path)

    @property
    def key(self) -> str:
        stat = self.path.stat()
        return f"{self.path.resolve()}:{stat.st_mtime_ns}:{stat.st_size}"


class TextDocument(FileDocument):
    def parse(self) -> str:
        return self.path.read_text(encoding="utf-8").strip()


class ImageDocument(FileDocument):
    """An image whose text is read by OCR (slow: this is what the decorators are for)."""

    def __init__(self, path: str | Path, ocr: OcrEngine):
        super().__init__(path)
        self.ocr = ocr

    def parse(self) -> str:
        return self.ocr.extract_text(self.path)


class DocumentDecorator(Document):
    """Forward the document interface to the wrapped document."""

    def __init__(self, document: Document):
        self.document = document

    @property
    def key(self) -> str:
        return self.document.key

    def parse(self) -> str:
        return self.document.parse()


class TimedDocument(DocumentDecorator):
    """Keep the duration of the last parse, including failed calls."""

    def __init__(self, document: Document):
        super().__init__(document)
        self.last_duration: float | None = None

    def parse(self) -> str:
        start = perf_counter()
        try:
            return super().parse()
        finally:
            self.last_duration = perf_counter() - start


class SqliteCache:
    """Persistent key-to-text cache, or an in-memory cache by default."""

    def __init__(self, path: str | Path = ":memory:"):
        self.connection = sqlite3.connect(str(path))
        with self.connection:
            self.connection.execute(
                "CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, text TEXT NOT NULL)"
            )

    def get(self, key: str) -> str | None:
        row = self.connection.execute("SELECT text FROM cache WHERE key = ?", (key,)).fetchone()
        return None if row is None else row[0]

    def put(self, key: str, text: str) -> None:
        with self.connection:
            self.connection.execute(
                "INSERT INTO cache (key, text) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET text = excluded.text",
                (key, text),
            )

    def close(self) -> None:
        self.connection.close()


class CachedDocument(DocumentDecorator):
    """Parse only on cache misses; hit records the source of the last result."""

    def __init__(self, document: Document, cache: SqliteCache):
        super().__init__(document)
        self.cache = cache
        self.hit = False

    def parse(self) -> str:
        key = self.key
        text = self.cache.get(key)
        self.hit = text is not None
        if self.hit:
            return text
        text = super().parse()
        self.cache.put(key, text)
        return text
