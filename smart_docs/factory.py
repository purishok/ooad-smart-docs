"""Choose document implementations through an extensible format registry."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from smart_docs.document import Document, ImageDocument, TextDocument
from smart_docs.ocr import OcrEngine, TesseractAdapter

Creator = Callable[[Path], Document]


class DocumentFactory:
    """Create text and image documents, allowing new formats to be registered."""

    def __init__(self, ocr: OcrEngine | None = None):
        self.ocr = TesseractAdapter() if ocr is None else ocr
        self.registry: dict[str, Creator] = {}
        for extension in (".txt", ".md"):
            self.register(extension, TextDocument)
        for extension in (".png", ".jpg", ".jpeg", ".tif", ".tiff"):
            self.register(extension, lambda path: ImageDocument(path, self.ocr))

    def register(self, extension: str, creator: Creator) -> None:
        self.registry[extension.lower()] = creator

    def create(self, path: str | Path) -> Document:
        path = Path(path)
        try:
            creator = self.registry[path.suffix.lower()]
        except KeyError:
            raise ValueError(f"Unsupported document format: {path.suffix}") from None
        return creator(path)
