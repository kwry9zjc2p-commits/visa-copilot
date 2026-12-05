from abc import ABC,abstractmethod
from dataclasses import dataclass
@dataclass
class RefusalExplanation:
    quote:str
    explanation:str
    disclaimer:str
class RefusalExplainer(ABC):
    @abstractmethod
    def explain(self,text:str)->list[RefusalExplanation]: pass
class DummyRefusalExplainer(RefusalExplainer):
    """Expliqueur fictif pour dev/test — ne prédit pas l'issue."""
    def explain(self,text:str)->list[RefusalExplanation]:
        explanations=[]
        # Détection simple de motifs courants (à remplacer par un LLM si activé)
        if "insufficient funds" in text.lower() or "fonds insuffisants" in text.lower():
            explanations.append(RefusalExplanation(
                quote="insufficient funds" if "insufficient funds" in text.lower() else "fonds insuffisants",
                explanation="Le motif évoque des ressources financières jugées insuffisantes. Vérifiez les justificatifs fournis.",
                disclaimer="Interprétation indicative. Ne constitue pas un conseil juridique ni une prédiction d'issue."
            ))
        if "purpose of travel" in text.lower() or "motif du voyage" in text.lower():
            explanations.append(RefusalExplanation(
                quote="purpose of travel" if "purpose of travel" in text.lower() else "motif du voyage",
                explanation="Le motif évoque une incertitude sur l'objet du séjour. Clarifiez le but du voyage.",
                disclaimer="Interprétation indicative. Ne constitue pas un conseil juridique ni une prédiction d'issue."
            ))
        return explanations
_explainer:RefusalExplainer=DummyRefusalExplainer()
def set_explainer(e:RefusalExplainer): global _explainer;_explainer=e
def explain_refusal(text:str)->list[RefusalExplanation]:
    return _explainer.explain(text)
