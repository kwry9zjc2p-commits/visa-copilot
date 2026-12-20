from abc import ABC, abstractmethod
from pathlib import Path

OCR_TIMEOUT_SECONDS = 30


class OCRUnavailableError(RuntimeError):
    """Raised when no real OCR engine is configured for document analysis."""


class OCREngine(ABC):
    @abstractmethod
    def extract(self, path: str) -> str:
        raise NotImplementedError


class DummyOCR(OCREngine):
    """Safe placeholder for tests and demos; it never fabricates document data."""

    def extract(self, path: str) -> str:
        return ""


class TesseractOCR(OCREngine):
    """Optional OCR for image files when Tesseract and its Python bindings are installed."""

    def extract(self, path: str) -> str:
        if Path(path).suffix.lower() == ".pdf":
            raise OCRUnavailableError(
                "L’OCR des PDF n’est pas configuré. Aucune donnée n’a été extraite."
            )
        try:
            import pytesseract
            from PIL import Image
        except ImportError as exc:
            raise OCRUnavailableError(
                "Le moteur OCR image n’est pas installé. Aucune donnée n’a été extraite."
            ) from exc

        try:
            with Image.open(path) as image:
                return pytesseract.image_to_string(image, timeout=OCR_TIMEOUT_SECONDS)
        except Exception as exc:
            raise OCRUnavailableError(
                "Le document n’a pas pu être lu par le moteur OCR configuré."
            ) from exc


_engine: OCREngine | None = None


def set_engine(engine: OCREngine | None) -> None:
    """Configure the OCR engine. Production deployments must provide a real engine."""
    global _engine
    _engine = engine


def extract_text(path: str) -> str:
    if _engine is None:
        raise OCRUnavailableError(
            "L’analyse OCR n’est pas configurée. Le document a été importé, mais aucune donnée n’a été extraite."
        )
    return _engine.extract(path)
