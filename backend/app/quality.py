"""Visual quality pre-check of uploaded files.

No real image analysis is bundled. By default no checker is configured and the API answers 503
("unavailable") instead of returning made-up issues or an empty list that would read as "no problem".
`DummyQualityChecker` returns fixed example issues and must only be used in tests or demos.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass


class QualityUnavailableError(RuntimeError):
    """Raised when no real quality checker is configured."""


@dataclass
class QualityIssue:
    issue: str
    severity: str  # "warning" | "error"
    advice: str


class QualityChecker(ABC):
    @abstractmethod
    def check(self, path: str) -> list[QualityIssue]:
        raise NotImplementedError


class DummyQualityChecker(QualityChecker):
    """Fixed example issues for tests/demos only. It does not analyse the file."""

    def check(self, path: str) -> list[QualityIssue]:
        issues = []
        if path.endswith(".pdf"):
            issues.append(QualityIssue("pages_manquantes", "warning", "Vérifiez que toutes les pages sont présentes."))
        if path.endswith((".jpg", ".jpeg", ".png")):
            issues.append(QualityIssue("image_floue", "warning", "Recadrez ou rescannez l'image si elle est floue."))
        return issues


class RealQualityChecker(QualityChecker):
    """Placeholder for a future OpenCV/PIL implementation: reports itself as unavailable."""

    def check(self, path: str) -> list[QualityIssue]:
        raise QualityUnavailableError("Le contrôle de qualité visuelle n’est pas encore implémenté.")


_checker: QualityChecker | None = None


def set_checker(checker: QualityChecker | None) -> None:
    global _checker
    _checker = checker


def check_quality(path: str) -> list[QualityIssue]:
    if _checker is None:
        raise QualityUnavailableError(
            "Le contrôle de qualité visuelle n’est pas configuré. Aucune analyse du fichier n’a été faite."
        )
    return _checker.check(path)
