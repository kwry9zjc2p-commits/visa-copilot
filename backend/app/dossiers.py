"""Order / shipment dossiers: validation, provenance tracking, import from analysed text, drafts, CSV.

Pure functions only (no database access) so the business rules can be unit-tested directly.

Rules that matter for users:
- Every field is optional: a small exporter rarely has all the data at once.
- Nothing is invented. A value taken from analysed text keeps ``source="text"`` and is never
  marked as confirmed until the user confirms or corrects it. Ambiguous values (03/04/2027,
  "1,500", several amounts, "$" or "dinars") are not stored as values: they are kept as
  ``candidates`` with a ``reason`` so the user decides.
- Amounts and quantities are stored as canonical decimal strings ("12500.50"), never floats.
"""

from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from .automation.catalog import EXPORT_DOCUMENTS, L, pick
from .automation.engine import assess_date, extract_field

KINDS = ("order", "shipment")
# Progress of an export order, from reception to shipment. Statuses are set by the user;
# ``suggest_status`` only proposes one from the checklist and the fields, it never changes it.
STATUSES = ("to_complete", "ready_for_review", "waiting_customer", "ready_to_ship", "shipped", "closed", "cancelled")
DEFAULT_STATUS = "to_complete"
LEGACY_STATUSES = {"open": "to_complete", "in_preparation": "to_complete"}  # values used before this version
INCOTERMS = ("EXW", "FCA", "FAS", "FOB", "CFR", "CIF", "CPT", "CIP", "DAP", "DPU", "DDP")
CHECK_STATUSES = ("present", "missing", "to_confirm")
SOURCES = ("manual", "text", "document")

MAX_DOSSIERS_PER_USER = 5000
MAX_ITEMS = 100
MAX_CHECKLIST = 50
MAX_DOCUMENTS = 50
MAX_EXPORT_ROWS = 5000
MAX_AMOUNT = Decimal("1000000000000")

# field -> (kind, max length)
FIELDS: dict[str, tuple[str, int]] = {
    "reference": ("text", 100),
    "client_name": ("text", 200),
    "client_contact": ("text", 200),
    "order_date": ("date", 10),
    "requested_date": ("date", 10),
    "destination": ("text", 200),
    "incoterm": ("incoterm", 3),
    "incoterm_place": ("text", 100),
    "currency": ("currency", 3),
    "total_amount": ("decimal", 32),
    "payment_terms": ("text", 300),
    "notes": ("text", 5000),
}
# Useful fields shown as "not filled in" (informative, never mandatory).
TRACKED_EMPTY = ("reference", "client_name", "requested_date", "destination", "incoterm", "currency", "total_amount")

FIELD_LABELS = {
    "reference": L("Référence de commande", "Order reference", "مرجع الطلبية"),
    "client_name": L("Client", "Customer", "العميل"),
    "client_contact": L("Contact client", "Customer contact", "جهة اتصال العميل"),
    "order_date": L("Date de commande", "Order date", "تاريخ الطلبية"),
    "requested_date": L("Date souhaitée", "Requested date", "التاريخ المطلوب"),
    "destination": L("Destination", "Destination", "الوجهة"),
    "incoterm": L("Incoterm", "Incoterm", "شرط التسليم (Incoterm)"),
    "incoterm_place": L("Lieu de l’Incoterm", "Incoterm place", "مكان شرط التسليم"),
    "currency": L("Devise", "Currency", "العملة"),
    "total_amount": L("Montant total", "Total amount", "المبلغ الإجمالي"),
    "payment_terms": L("Conditions de paiement", "Payment terms", "شروط الدفع"),
    "notes": L("Notes", "Notes", "ملاحظات"),
    "items": L("Produits et quantités", "Products and quantities", "المنتجات والكميات"),
    "status": L("Statut", "Status", "الحالة"),
    "kind": L("Type", "Type", "النوع"),
}


class DossierError(ValueError):
    def __init__(self, field: str, reason: str):
        super().__init__(f"{field}: {reason}")
        self.field = field
        self.reason = reason


def now() -> datetime:
    return datetime.now(timezone.utc)


# --------------------------------------------------------------------------- normalisation
def parse_decimal(raw: Any, field: str, positive: bool = False) -> str | None:
    """Canonical decimal string from user input. Ambiguous separators are refused, not guessed."""
    if raw is None:
        return None
    text = str(raw).strip().replace("\u00a0", " ").replace("\u202f", " ")
    if text == "":
        return None
    if not re.fullmatch(r"[0-9][0-9 .,]*", text) or len(text) > 32:
        raise DossierError(field, "invalid_number")
    compact = text.replace(" ", "")
    if "," in compact and "." in compact:
        decimal_sep = "," if compact.rfind(",") > compact.rfind(".") else "."
        thousands = "." if decimal_sep == "," else ","
        integer, _, fraction = compact.rpartition(decimal_sep)
        if not re.fullmatch(rf"\d{{1,3}}(?:\{thousands}\d{{3}})*", integer):
            raise DossierError(field, "invalid_number")
        compact = integer.replace(thousands, "") + "." + fraction
    elif compact.count(",") + compact.count(".") > 1:
        sep = "," if "," in compact else "."
        if not re.fullmatch(rf"\d{{1,3}}(?:\{sep}\d{{3}})+", compact):
            raise DossierError(field, "invalid_number")
        compact = compact.replace(sep, "")
    elif "," in compact or "." in compact:
        sep = "," if "," in compact else "."
        integer, fraction = compact.split(sep)
        if len(fraction) == 3 and 1 <= len(integer) <= 3:
            # "1,500" / "1.500" can mean 1.5 or 1500 (or 1.500 TND): ask the user.
            raise DossierError(field, "ambiguous_number")
        compact = f"{integer}.{fraction}"
    try:
        value = Decimal(compact)
    except InvalidOperation as exc:
        raise DossierError(field, "invalid_number") from exc
    if value < 0 or value > MAX_AMOUNT or (positive and value == 0):
        raise DossierError(field, "out_of_range")
    if value.as_tuple().exponent < -3:
        raise DossierError(field, "too_many_decimals")
    return format(value, "f")  # keeps the decimals as written: "12 500,00" -> "12500.00"


def parse_iso_date(raw: Any, field: str) -> str | None:
    if raw is None or str(raw).strip() == "":
        return None
    text = str(raw).strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        raise DossierError(field, "invalid_date")
    try:
        date.fromisoformat(text)
    except ValueError as exc:
        raise DossierError(field, "invalid_date") from exc
    return text


def clean_field(field: str, raw: Any) -> str | None:
    if field not in FIELDS:
        raise DossierError(field, "unknown_field")
    kind, max_len = FIELDS[field]
    if raw is not None and not isinstance(raw, (str, int, float)):
        raise DossierError(field, "invalid")
    if kind == "decimal":
        return parse_decimal(raw, field)
    if kind == "date":
        return parse_iso_date(raw, field)
    text = None if raw is None else " ".join(str(raw).split()) if field != "notes" else str(raw).strip()
    if not text:
        return None
    if len(text) > max_len:
        raise DossierError(field, "too_long")
    if kind == "incoterm":
        text = text.upper()
        if text not in INCOTERMS:
            raise DossierError(field, "unknown_incoterm")
    if kind == "currency":
        text = text.upper()
        if not re.fullmatch(r"[A-Z]{3}", text):
            raise DossierError(field, "invalid_currency")
    return text


def clean_items(raw: Any) -> list[dict[str, Any]]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise DossierError("items", "invalid")
    if len(raw) > MAX_ITEMS:
        raise DossierError("items", "too_many")
    items = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise DossierError(f"items.{index}", "invalid")
        product = " ".join(str(item.get("product") or "").split())
        if not product:
            raise DossierError(f"items.{index}.product", "required")
        if len(product) > 200:
            raise DossierError(f"items.{index}.product", "too_long")
        unit = " ".join(str(item.get("unit") or "").split()) or None
        if unit and len(unit) > 20:
            raise DossierError(f"items.{index}.unit", "too_long")
        items.append({
            "product": product,
            "quantity": parse_decimal(item.get("quantity"), f"items.{index}.quantity", positive=True),
            "unit": unit,
            "unit_price": parse_decimal(item.get("unit_price"), f"items.{index}.unit_price"),
        })
    return items


def _item_key(item: dict[str, Any]) -> tuple:
    return (item.get("product"), item.get("quantity"), item.get("unit"), item.get("unit_price"))


def merge_items(old: list[dict[str, Any]], new: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Unchanged lines keep their provenance; edited or added lines become manual entries."""
    previous = {_item_key(item): item for item in old}
    merged = []
    for item in new:
        before = previous.get(_item_key(item))
        if before:
            merged.append({**item, "source": before.get("source", "manual"), "needs_review": before.get("needs_review", False)})
        else:
            merged.append({**item, "source": "manual", "needs_review": False})
    return merged


def manual_meta(document_id: str | None = None) -> dict[str, Any]:
    return {
        "source": "document" if document_id else "manual",
        "document_id": document_id,
        "needs_review": False,
        "confirmed": True,
        "reason": None,
        "updated_at": now().isoformat(),
    }


# --------------------------------------------------------------------------- progress suggestion
def suggest_status(status: str, checklist: list[dict[str, Any]], fields_to_review: list[str], empty_fields: list[str]) -> str | None:
    """Suggest "to_complete" or "ready_for_review" while the order is still being put together.

    Only a hint shown to the user: statuses past that stage (waiting for the customer, shipped…)
    are decisions the application cannot infer, so nothing is suggested for them.
    """
    if status not in ("to_complete", "ready_for_review"):
        return None
    incomplete = (
        not checklist
        or any(item["status"] == "missing" for item in checklist)
        or any(field in empty_fields for field in ("reference", "client_name"))
    )
    suggestion = "to_complete" if incomplete else "ready_for_review"
    return suggestion if suggestion != status else None


# --------------------------------------------------------------------------- import from pasted text
TEXT_IMPORT_KEYS = ("order_number", "company", "contact_email", "products", "amounts", "incoterm", "destination", "deadline", "payment_terms")
MAX_PASTED_CHARS = 20_000


def analyse_pasted_text(text: str, lang: str) -> dict[str, Any]:
    """Same deterministic extraction as the order automation, applied to text pasted by the user.

    Nothing is called outside the server. Every value found is marked "to check": the user pasted
    it to save typing, not to have it trusted without a look.
    """
    fields = []
    for key in TEXT_IMPORT_KEYS:
        field = extract_field(key, text[:MAX_PASTED_CHARS], lang)
        fields.append({**field, "needs_review": True})
    return {"fields": fields}


# --------------------------------------------------------------------------- import from analysed text
NUMBER = r"\d{1,3}(?:[ .,]\d{3})+(?:[.,]\d{1,3})?|\d+(?:[.,]\d{1,3})?"
PRODUCT_RE = re.compile(rf"^\s*({NUMBER})\s*([^\W\d_][\w.]*)?\s*$")


def _text_meta(run_id: int | None, needs_review: bool, reason: str | None = None, candidates: list[str] | None = None) -> dict[str, Any]:
    meta = {
        "source": "text",
        "run_id": run_id,
        "needs_review": needs_review,
        "confirmed": False,
        "reason": reason,
        "updated_at": now().isoformat(),
    }
    if candidates:
        meta["candidates"] = candidates[:10]
    return meta


def _safe_decimal(raw: str) -> tuple[str | None, str | None]:
    try:
        return parse_decimal(raw, "value"), None
    except DossierError as error:
        return None, "ambiguous_number" if error.reason == "ambiguous_number" else "invalid_number"


def _date_from_text(raw: str) -> tuple[str | None, str | None]:
    status = assess_date(raw)
    if status != "clear":
        return None, f"{status}_date"
    iso = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", raw.strip())
    if iso:
        return raw.strip(), None
    numeric = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", raw.strip())
    if numeric:
        day, month, year = map(int, numeric.groups())
        if day > 12 or day == month:  # unambiguous day/month order
            return date(year, month, day).isoformat(), None
    # Written dates ("15 mars 2027") are kept as candidates: the user picks the ISO date.
    return None, "date_to_confirm"


def from_run_output(output: dict[str, Any], run_id: int | None) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    """Map an extraction result to (values, field_meta, items). Uncertain values become candidates."""
    values: dict[str, Any] = {}
    meta: dict[str, Any] = {}
    items: list[dict[str, Any]] = []
    for field in output.get("fields", []) or []:
        key, value = field.get("key"), field.get("value")
        review = bool(field.get("needs_review"))
        reason = field.get("review_reason")
        if value in (None, "", []):
            continue
        if key in ("order_number", "company", "contact_email", "destination", "payment_terms"):
            target = {"order_number": "reference", "company": "client_name", "contact_email": "client_contact"}.get(key, key)
            text = " ".join(str(value).split())[: FIELDS[target][1]]
            values[target] = text
            meta[target] = _text_meta(run_id, review, reason)
        elif key == "incoterm":
            code, _, place = str(value).partition(" ")
            if code.upper() in INCOTERMS:
                values["incoterm"] = code.upper()
                meta["incoterm"] = _text_meta(run_id, review, reason)
                if place.strip():
                    values["incoterm_place"] = place.strip()[:100]
                    meta["incoterm_place"] = _text_meta(run_id, review, reason)
        elif key == "deadline":
            iso, problem = _date_from_text(str(value))
            if iso and not reason:
                values["requested_date"] = iso
                meta["requested_date"] = _text_meta(run_id, review)
            else:
                meta["requested_date"] = _text_meta(run_id, True, reason or problem, [str(value)])
        elif key == "amounts":
            amounts = [str(v) for v in value] if isinstance(value, list) else [str(value)]
            if len(amounts) != 1:
                meta["total_amount"] = _text_meta(run_id, True, "multiple_values", amounts)
                continue
            number, _, currency = amounts[0].rpartition(" ")
            amount, problem = _safe_decimal(number)
            if amount and not reason:
                values["total_amount"] = amount
                meta["total_amount"] = _text_meta(run_id, review)
            else:
                meta["total_amount"] = _text_meta(run_id, True, reason or problem, amounts)
            if re.fullmatch(r"[A-Z]{3}", currency):
                values["currency"] = currency
                meta["currency"] = _text_meta(run_id, review)
            else:  # "$", "DINARS"…: several currencies are possible
                meta["currency"] = _text_meta(run_id, True, "ambiguous_currency", [currency])
        elif key == "products":
            for line in (value if isinstance(value, list) else [value])[:MAX_ITEMS]:
                quantity_part, sep, product = str(line).partition(" — ")
                match = PRODUCT_RE.match(quantity_part) if sep else None
                quantity = unit = None
                if match:
                    quantity, _ = _safe_decimal(match.group(1))
                    unit = (match.group(2) or None) and match.group(2)[:20]
                else:
                    product = str(line)
                items.append({
                    "product": " ".join(product.split())[:200],
                    "quantity": quantity,
                    "unit": unit,
                    "unit_price": None,  # prices are never taken from text
                    "source": "text",
                    "needs_review": True,
                })
    return values, meta, items


def label_to_doc_type() -> dict[str, str]:
    mapping = {}
    for doc_id, doc in EXPORT_DOCUMENTS.items():
        for label in doc["label"].values():
            mapping[label] = doc_id
    return mapping


def checklist_from_run_output(output: dict[str, Any]) -> list[tuple[str, str]]:
    """(doc_type, status) pairs from a missing-documents result. Indicative: based on text only."""
    documents = output.get("documents") or {}
    mapping = label_to_doc_type()
    found: dict[str, str] = {}
    for label in documents.get("present", []):
        if label in mapping:
            found[mapping[label]] = "present"
    for label in documents.get("to_verify", []):
        if label in mapping:
            found[mapping[label]] = "to_confirm"
    for label in documents.get("missing", []):
        if label in mapping and mapping[label] not in found:
            found[mapping[label]] = "missing"
    return list(found.items())


# --------------------------------------------------------------------------- drafts
DRAFT_KINDS = ("missing_documents", "clarification")
CLARIFY_FIELDS = ("items", "incoterm", "destination", "requested_date", "payment_terms")
DRAFT_TEXT = {
    "missing_documents": {
        "subject": L("Pièces manquantes — dossier {ref}", "Missing documents — file {ref}", "وثائق ناقصة — الملف {ref}"),
        "body": L(
            "Bonjour,\n\nPour finaliser le dossier {ref}{client}, il nous manque encore :\n{lines}\n\nPourriez-vous nous les transmettre dès que possible ?\n\nMerci et bonne journée,\n{signature}",
            "Hello,\n\nTo complete file {ref}{client}, we are still missing:\n{lines}\n\nCould you please send them as soon as possible?\n\nThank you,\n{signature}",
            "مرحبًا،\n\nلاستكمال الملف {ref}{client}، ما زالت تنقصنا الوثائق التالية:\n{lines}\n\nنرجو إرسالها في أقرب الآجال.\n\nشكرًا لكم،\n{signature}",
        ),
    },
    "clarification": {
        "subject": L("Précisions sur votre commande {ref}", "Details about your order {ref}", "توضيحات حول طلبيتكم {ref}"),
        "body": L(
            "Bonjour,\n\nNous avons bien reçu votre commande {ref}{client}. Afin de la traiter, pourriez-vous nous préciser ou confirmer :\n{lines}\n\nMerci par avance.\n\nCordialement,\n{signature}",
            "Hello,\n\nWe have received your order {ref}{client}. To process it, could you please specify or confirm:\n{lines}\n\nThank you in advance.\n\nKind regards,\n{signature}",
            "مرحبًا،\n\nتلقّينا طلبيتكم {ref}{client}. لمعالجتها، نرجو توضيح أو تأكيد ما يلي:\n{lines}\n\nشكرًا مسبقًا.\n\nمع التحية،\n{signature}",
        ),
    },
}
TO_CONFIRM = L(" (à confirmer)", " (to be confirmed)", " (يُرجى التأكيد)")
CLIENT_PART = L(" ({name})", " ({name})", " ({name})")
NO_REF = L("sans référence", "without reference", "دون مرجع")
SIGNATURE = L("[Votre nom et entreprise]", "[Your name and company]", "[اسمك واسم مؤسستك]")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")


def _item_label(item: dict[str, Any], lang: str) -> str:
    """Standard documents are named in the draft language unless the user renamed them."""
    doc = EXPORT_DOCUMENTS.get(item.get("doc_type") or "")
    if doc and item["label"] in doc["label"].values():
        return pick(doc["label"], lang)
    return item["label"]


def build_draft(kind: str, dossier: dict[str, Any], checklist: list[dict[str, Any]], lang: str) -> dict[str, Any] | None:
    """Deterministic draft built from the current (user-corrected) dossier data. None if nothing to ask."""
    if kind == "missing_documents":
        lines = [
            f"- {_item_label(item, lang)}{pick(TO_CONFIRM, lang) if item['status'] == 'to_confirm' else ''}"
            for item in checklist if item["status"] in ("missing", "to_confirm")
        ]
    else:
        fields = dossier["fields"]
        meta = dossier["field_meta"]
        lines = []
        for key in CLARIFY_FIELDS:
            empty = not dossier["items"] if key == "items" else not fields.get(key)
            uncertain = (
                any(item.get("needs_review") for item in dossier["items"]) if key == "items"
                else bool(meta.get(key, {}).get("needs_review"))
            )
            if empty or uncertain:
                lines.append(f"- {pick(FIELD_LABELS[key], lang)}")
    if not lines:
        return None
    ref = dossier["fields"].get("reference") or pick(NO_REF, lang)
    client = dossier["fields"].get("client_name")
    values = {
        "ref": ref,
        "client": pick(CLIENT_PART, lang).replace("{name}", client) if client else "",
        "lines": "\n".join(lines),
        "signature": pick(SIGNATURE, lang),
    }
    subject = pick(DRAFT_TEXT[kind]["subject"], lang)
    body = pick(DRAFT_TEXT[kind]["body"], lang)
    for name, value in values.items():
        subject = subject.replace("{" + name + "}", value)
        body = body.replace("{" + name + "}", value)
    contact = dossier["fields"].get("client_contact") or ""
    return {"kind": kind, "language": lang, "to": contact if EMAIL_RE.match(contact) else None, "subject": subject, "body": body}


# --------------------------------------------------------------------------- CSV export
EXPORT_COLUMNS = (
    "reference", "kind", "status", "client_name", "client_contact", "order_date", "requested_date",
    "destination", "incoterm", "incoterm_place", "currency", "total_amount", "payment_terms", "items",
    "checklist_missing", "documents_count", "fields_to_review", "notes", "archived", "created_at", "updated_at",
)
DEFAULT_EXPORT_COLUMNS = ("reference", "client_name", "status", "requested_date", "destination", "incoterm", "currency", "total_amount", "items", "checklist_missing")
EXPORT_LABELS = {
    **FIELD_LABELS,
    "checklist_missing": L("Pièces manquantes ou à confirmer", "Missing or unconfirmed documents", "الوثائق الناقصة أو غير المؤكدة"),
    "documents_count": L("Documents joints", "Attached documents", "الوثائق المرفقة"),
    "fields_to_review": L("Champs à vérifier", "Fields to check", "حقول يجب التحقق منها"),
    "archived": L("Archivé", "Archived", "مؤرشف"),
    "created_at": L("Créé le", "Created on", "تاريخ الإنشاء"),
    "updated_at": L("Mis à jour le", "Updated on", "تاريخ التحديث"),
}
STATUS_LABELS = {
    "to_complete": L("À compléter", "To complete", "يجب استكماله"),
    "ready_for_review": L("Prêt à vérifier", "Ready for review", "جاهز للتحقق"),
    "waiting_customer": L("En attente du client", "Waiting for customer", "في انتظار العميل"),
    "ready_to_ship": L("Prêt à expédier", "Ready to ship", "جاهز للشحن"),
    "shipped": L("Expédié", "Shipped", "تم الشحن"),
    "closed": L("Clôturé", "Closed", "مغلق"),
    "cancelled": L("Annulé", "Cancelled", "ملغى"),
}
KIND_LABELS = {"order": L("Commande", "Order", "طلبية"), "shipment": L("Expédition", "Shipment", "شحنة")}
YES_NO = {True: L("oui", "yes", "نعم"), False: L("non", "no", "لا")}


def parse_columns(raw: str | None) -> list[str]:
    if not raw:
        return list(DEFAULT_EXPORT_COLUMNS)
    columns = [c.strip() for c in raw.split(",") if c.strip()]
    if not columns or len(columns) > len(EXPORT_COLUMNS) or any(c not in EXPORT_COLUMNS for c in columns):
        raise DossierError("columns", "invalid_columns")
    return list(dict.fromkeys(columns))


def export_value(column: str, dossier: dict[str, Any], lang: str) -> str:
    fields = dossier["fields"]
    if column in FIELDS:
        return fields.get(column) or ""
    if column == "status":
        return pick(STATUS_LABELS[dossier["status"]], lang)
    if column == "kind":
        return pick(KIND_LABELS[dossier["kind"]], lang)
    if column == "items":
        return " | ".join(
            " ".join(part for part in (item.get("quantity"), item.get("unit"), item["product"]) if part)
            for item in dossier["items"]
        )
    if column == "checklist_missing":
        return " | ".join(item["label"] for item in dossier["checklist"] if item["status"] != "present")
    if column == "documents_count":
        return str(len(dossier["documents"]))
    if column == "fields_to_review":
        return " | ".join(pick(FIELD_LABELS[key], lang) for key in dossier["fields_to_review"])
    if column == "archived":
        return pick(YES_NO[bool(dossier["archived_at"])], lang)
    return dossier.get(column) or ""


def neutralize(value: str) -> str:
    """Stop spreadsheet formula injection (=, +, -, @, tab, CR at the start of a cell)."""
    return "'" + value if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


def export_rows(dossiers: list[dict[str, Any]], columns: list[str], lang: str) -> list[list[str]]:
    return [[neutralize(export_value(column, dossier, lang)) for column in columns] for dossier in dossiers]


def to_csv(dossiers: list[dict[str, Any]], columns: list[str], lang: str, separator: str) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=separator, quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
    writer.writerow([pick(EXPORT_LABELS[c], lang) for c in columns])
    writer.writerows(export_rows(dossiers, columns, lang))
    # UTF-8 with BOM so spreadsheet software reads accents and Arabic correctly.
    return ("\ufeff" + buffer.getvalue()).encode("utf-8")
