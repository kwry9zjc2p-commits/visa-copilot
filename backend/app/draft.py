from dataclasses import dataclass
from typing import List,Dict
@dataclass
class DraftField:
    label:str
    value:str|None
    source:str  # "user_answer"|"document"
    source_ref:str|None
class DraftGenerator:
    """Génère un brouillon à partir des seules infos confirmées. N'invente rien."""
    def __init__(self,confirmed_data:Dict[str,DraftField]):
        self.data=confirmed_data
    def generate(self)->Dict:
        template="Lettre d'accompagnement\n\n"
        missing=[]
        for label,field in self.data.items():
            if field.value:
                template+=f"{label} : {field.value}\n"
            else:
                template+=f"{label} : [À COMPLÉTER]\n"
                missing.append(label)
        template+="\nCe brouillon est basé uniquement sur les informations que vous avez confirmées. Aucun fait non fourni n'a été ajouté."
        return {"draft":template,"missing_fields":missing,"disclaimer":"Brouillon modifiable. Validez avant export. Ne constitue pas un conseil juridique."}
