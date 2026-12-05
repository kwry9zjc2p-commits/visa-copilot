from abc import ABC,abstractmethod
from dataclasses import dataclass
@dataclass
class QualityIssue:
    issue:str
    severity:str  # "warning"|"error"
    advice:str
class QualityChecker(ABC):
    @abstractmethod
    def check(self,path:str)->list[QualityIssue]: pass
class DummyQualityChecker(QualityChecker):
    """Précontrôle fictif pour dev/test — ne juge pas l'authenticité."""
    def check(self,path:str)->list[QualityIssue]:
        issues=[]
        # Exemples de contrôles (à remplacer par une vraie analyse d'image)
        if path.endswith(".pdf"):
            issues.append(QualityIssue("pages_manquantes","warning","Vérifiez que toutes les pages sont présentes."))
        if path.endswith((".jpg",".jpeg",".png")):
            issues.append(QualityIssue("image_floue","warning","Recadrez ou rescannez l'image si elle est floue."))
        return issues
class RealQualityChecker(QualityChecker):
    """À implémenter avec OpenCV/PIL pour une vraie analyse."""
    def check(self,path:str)->list[QualityIssue]:
        # Placeholder — nécessite OpenCV/PIL
        return []
_checker:QualityChecker=DummyQualityChecker()
def set_checker(c:QualityChecker): global _checker;_checker=c
def check_quality(path:str)->list[QualityIssue]:
    return _checker.check(path)
