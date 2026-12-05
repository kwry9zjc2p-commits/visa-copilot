from dataclasses import dataclass
from datetime import datetime
import re
from typing import Any, List


@dataclass
class Alert:
    severity: str  # incoherence_certaine | point_a_verifier | donnee_manquante
    field: str
    doc_a: str
    page_a: int | None
    value_a: str | None
    doc_b: str | None
    page_b: int | None
    value_b: str | None
    explanation: str


def field_value(field: Any, name: str, default: Any = None) -> Any:
    if isinstance(field, dict):
        return field.get(name, default)
    return getattr(field, name, default)


def normalize_name(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip().lower()) if name else ""


def check_name_variant(doc_a: str, doc_b: str, field_a: Any, field_b: Any) -> Alert | None:
    """Les noms inversés restent un point à vérifier, pas une incohérence certaine."""
    value_a = field_value(field_a, "value") or ""
    value_b = field_value(field_b, "value") or ""
    normalized_a, normalized_b = normalize_name(value_a), normalize_name(value_b)
    if not normalized_a or not normalized_b or normalized_a == normalized_b:
        return None
    page_a = field_value(field_a, "page")
    page_b = field_value(field_b, "page")
    if set(normalized_a.split()) == set(normalized_b.split()):
        return Alert(
            "point_a_verifier", "nom", doc_a, page_a, value_a, doc_b, page_b, value_b,
            "Les noms contiennent les mêmes mots dans un ordre différent. À vérifier (ex. nom/prénom inversés).",
        )
    return Alert("incoherence_certaine", "nom", doc_a, page_a, value_a, doc_b, page_b, value_b, "Les noms sont différents.")


def parse_date(value: str) -> datetime | None:
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt)
        except (TypeError, ValueError):
            pass
    return None


def check_date_conflict(doc_a: str, doc_b: str, field_a: Any, field_b: Any) -> Alert | None:
    value_a = field_value(field_a, "value")
    value_b = field_value(field_b, "value")
    date_a, date_b = parse_date(value_a or ""), parse_date(value_b or "")
    if not date_a or not date_b or date_a == date_b:
        return None
    return Alert(
        "incoherence_certaine", "date_expiration", doc_a,
        field_value(field_a, "page"), value_a, doc_b, field_value(field_b, "page"), value_b,
        "Les dates d'expiration diffèrent.",
    )


def check_amount_conflict(doc_a: str, doc_b: str, field_a: Any, field_b: Any) -> Alert | None:
    value_a = field_value(field_a, "value")
    value_b = field_value(field_b, "value")
    if not value_a or not value_b:
        return None
    try:
        amount_a = float(value_a.replace(",", "."))
        amount_b = float(value_b.replace(",", "."))
    except (AttributeError, TypeError, ValueError):
        return None
    if amount_a == amount_b:
        return None
    return Alert(
        "incoherence_certaine", "montant", doc_a,
        field_value(field_a, "page"), value_a, doc_b, field_value(field_b, "page"), value_b,
        "Les montants diffèrent.",
    )


def check_stay_period(doc_a: str, doc_b: str, field_a: Any, field_b: Any) -> Alert | None:
    value_a = field_value(field_a, "value")
    value_b = field_value(field_b, "value")
    date_a, date_b = parse_date(value_a or ""), parse_date(value_b or "")
    if not date_a or not date_b or date_a < date_b:
        return None
    return Alert(
        "incoherence_certaine", "periode_sejour", doc_a,
        field_value(field_a, "page"), value_a, doc_b, field_value(field_b, "page"), value_b,
        "La date de début est postérieure ou égale à la date de fin.",
    )


def check_expired(doc: str, field: Any) -> Alert | None:
    value = field_value(field, "value")
    date = parse_date(value or "")
    if not date or date >= datetime.now():
        return None
    return Alert(
        "incoherence_certaine", "date_expiration", doc,
        field_value(field, "page"), value, None, None, None, "La pièce est expirée.",
    )


def check_missing(field: Any) -> Alert | None:
    if field_value(field, "value") is not None:
        return None
    field_name = field_value(field, "field", "")
    return Alert("donnee_manquante", field_name, "", None, None, "", None, None, f"Champ '{field_name}' non lu.")


def run_checks(docs: List[dict]) -> List[Alert]:
    """Vérifie des champs extraits reçus comme objets ou comme dictionnaires JSON."""
    alerts: List[Alert] = []
    for document in docs:
        for field in document.get("fields", []):
            alert = check_missing(field)
            if alert:
                alerts.append(alert)

    for index, document_a in enumerate(docs):
        for document_b in docs[index + 1:]:
            fields_a = {field_value(field, "field"): field for field in document_a.get("fields", [])}
            fields_b = {field_value(field, "field"): field for field in document_b.get("fields", [])}
            for name in ("nom", "date_expiration", "montant"):
                if name not in fields_a or name not in fields_b:
                    continue
                checker = {
                    "nom": check_name_variant,
                    "date_expiration": check_date_conflict,
                    "montant": check_amount_conflict,
                }[name]
                alert = checker(document_a["id"], document_b["id"], fields_a[name], fields_b[name])
                if alert:
                    alerts.append(alert)
            if "date_debut" in fields_a and "date_fin" in fields_b:
                alert = check_stay_period(document_a["id"], document_b["id"], fields_a["date_debut"], fields_b["date_fin"])
                if alert:
                    alerts.append(alert)

    for document in docs:
        for field in document.get("fields", []):
            if field_value(field, "field") == "date_expiration":
                alert = check_expired(document["id"], field)
                if alert:
                    alerts.append(alert)
    return alerts
