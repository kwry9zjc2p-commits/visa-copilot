from dataclasses import dataclass
from typing import List
from datetime import datetime
@dataclass
class Alert:
    severity:str  # "incoherence_certaine"|"point_a_verifier"|"donnee_manquante"
    field:str
    doc_a:str
    page_a:int|None
    value_a:str|None
    doc_b:str
    page_b:int|None
    value_b:str|None
    explanation:str
def normalize_name(name:str)->str:
    return re.sub(r"\s+"," ",name.strip().lower()) if name else ""
import re
def check_name_variant(doc_a,doc_b,field_a,field_b)->Alert|None:
    """Variantes de nom (ex. 'Jean Dupont' vs 'Dupont Jean') → point à vérifier, pas incohérence certaine."""
    na,nb=normalize_name(field_a.value or ""),normalize_name(field_b.value or "")
    if not na or not nb: return None
    if na==nb: return None
    # Ordre des mots inversé = point à vérifier (pas certain)
    if set(na.split())==set(nb.split()):
        return Alert("point_a_verifier","nom",doc_a,field_a.page,field_a.value,doc_b,field_b.page,field_b.value,"Les noms contiennent les mêmes mots dans un ordre différent. À vérifier (ex. nom/prénom inversés).")
    return Alert("incoherence_certaine","nom",doc_a,field_a.page,field_a.value,doc_b,field_b.page,field_b.value,"Les noms sont différents.")
def parse_date(s:str)->datetime|None:
    for fmt in ("%d/%m/%Y","%Y-%m-%d"):
        try: return datetime.strptime(s,fmt)
        except: pass
    return None
def check_date_conflict(doc_a,doc_b,field_a,field_b)->Alert|None:
    da,db=parse_date(field_a.value or ""),parse_date(field_b.value or "")
    if not da or not db: return None
    if da==db: return None
    return Alert("incoherence_certaine","date_expiration",doc_a,field_a.page,field_a.value,doc_b,field_b.page,field_b.value,"Les dates d'expiration diffèrent.")
def check_amount_conflict(doc_a,doc_b,field_a,field_b)->Alert|None:
    va,vb=field_a.value,field_b.value
    if not va or not vb: return None
    try:
        fa,fb=float(va.replace(",",".")),float(vb.replace(",","."))
    except: return None
    if fa==fb: return None
    return Alert("incoherence_certaine","montant",doc_a,field_a.page,field_a.value,doc_b,field_b.page,field_b.value,"Les montants diffèrent.")
def check_stay_period(doc_a,doc_b,field_a,field_b)->Alert|None:
    da,db=parse_date(field_a.value or ""),parse_date(field_b.value or "")
    if not da or not db: return None
    if da>=db:
        return Alert("incoherence_certaine","periode_sejour",doc_a,field_a.page,field_a.value,doc_b,field_b.page,field_b.value,"La date de début est postérieure ou égale à la date de fin.")
    return None
def check_expired(doc,field)->Alert|None:
    d=parse_date(field.value or "")
    if not d: return None
    if d<datetime.now():
        return Alert("incoherence_certaine","date_expiration",doc,field.page,field.value,None,None,None,"La pièce est expirée.")
    return None
def check_missing(field)->Alert|None:
    if field.value is None:
        return Alert("donnee_manquante",field.field,"","",None,"","",None,f"Champ '{field.field}' non lu.")
    return None
def run_checks(docs:List[dict])->List[Alert]:
    """docs: liste de {id, fields:[ExtractedField]}"""
    alerts=[]
    # Champs manquants
    for d in docs:
        for f in d["fields"]:
            a=check_missing(f)
            if a: alerts.append(a)
    # Comparaisons par paires
    for i in range(len(docs)):
        for j in range(i+1,len(docs)):
            fa={f["field"]:f for f in docs[i]["fields"]}
            fb={f["field"]:f for f in docs[j]["fields"]}
            for field in ["nom","date_expiration","montant"]:
                if field in fa and field in fb:
                    if field=="nom":
                        a=check_name_variant(docs[i]["id"],docs[j]["id"],fa[field],fb[field])
                    elif field=="date_expiration":
                        a=check_date_conflict(docs[i]["id"],docs[j]["id"],fa[field],fb[field])
                    else:
                        a=check_amount_conflict(docs[i]["id"],docs[j]["id"],fa[field],fb[field])
                    if a: alerts.append(a)
            # Période de séjour (début/fin)
            if "date_debut" in fa and "date_fin" in fb:
                a=check_stay_period(docs[i]["id"],docs[j]["id"],fa["date_debut"],fb["date_fin"])
                if a: alerts.append(a)
    # Pièce expirée
    for d in docs:
        for f in d["fields"]:
            if f["field"]=="date_expiration":
                a=check_expired(d["id"],f)
                if a: alerts.append(a)
    return alerts
