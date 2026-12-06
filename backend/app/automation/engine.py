"""Deterministic automation engine.

The engine only does what the catalog declares. It extracts information with transparent rules,
marks every uncertain value for review, never invents prices or legal conclusions, and turns
consequential operations (sending an email, updating a tracker) into *proposed* actions that a
human must approve. It has no access to external applications.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from typing import Any

from .catalog import (
    ACTION_LABELS,
    CONNECTIONS,
    EVENT_SOURCES,
    EXPORT_DOCUMENTS,
    FIELD_LABELS,
    FORBIDDEN_LABELS,
    LEGAL_CATEGORIES,
    PERMISSION_LABELS,
    SCHEDULE_FREQUENCIES,
    SECTORS,
    STEP_LABELS,
    TEMPLATES,
    TRIGGER_MODES,
    UNSUPPORTED_ACTIONS,
    pick,
)

MAX_INPUT_CHARS = 20_000
MAX_DESCRIPTION_CHARS = 2_000


class AnswerError(ValueError):
    def __init__(self, question_id: str, code: str):
        super().__init__(f"{question_id}:{code}")
        self.question_id = question_id
        self.code = code


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "").lower()
    return text.replace("’", "'")


def _contains(haystack: str, needle: str) -> bool:
    needle = _normalize(needle)
    if re.fullmatch(r"[a-z0-9 .'/-]+", needle):
        # Allow a simple plural ("virement" also matches "virements", "invoice" → "invoices").
        return re.search(rf"(?<![a-z0-9]){re.escape(needle.strip())}(?:s|x)?(?![a-z0-9])", haystack) is not None
    return needle in haystack


# --------------------------------------------------------------------------- matching
def match_request(description: str, sector: str | None) -> dict[str, Any]:
    """Map a free-text task description to a supported template, or explain why it cannot."""
    text = _normalize(description)[:MAX_DESCRIPTION_CHARS]
    if len(text.strip()) < 10:
        return {"status": "too_short"}

    for reason, words in UNSUPPORTED_ACTIONS.items():
        if any(_contains(text, word) for word in words):
            return {"status": "out_of_scope", "reason": reason}

    if sector and sector in SECTORS and SECTORS[sector]["status"] == "coming_soon":
        return {"status": "sector_unavailable", "sector": sector}

    scores: list[tuple[int, str]] = []
    for template_id, template in TEMPLATES.items():
        if sector and template["sector"] != sector:
            continue
        score = sum(2 if " " in kw else 1 for kw in template["keywords"] if _contains(text, kw))
        if score:
            scores.append((score, template_id))
    if not scores:
        return {"status": "out_of_scope", "reason": "no_template"}
    scores.sort(reverse=True)
    best_score, best = scores[0]
    alternatives = [tid for score, tid in scores[1:] if score >= max(1, best_score - 1)]
    return {"status": "matched", "template_id": best, "alternatives": alternatives}


# --------------------------------------------------------------------------- answers
def default_answers(template_id: str) -> dict[str, Any]:
    return {q["id"]: q["default"] for q in TEMPLATES[template_id]["questions"] if "default" in q}


def _visible(question: dict, answers: dict[str, Any]) -> bool:
    condition = question.get("show_if")
    if not condition:
        return True
    return all(answers.get(key) == value for key, value in condition.items())


def validate_answers(template_id: str, answers: dict[str, Any], document_ids: set[str]) -> dict[str, Any]:
    """Return a cleaned copy of the answers or raise AnswerError for the first invalid one."""
    if not isinstance(answers, dict):
        raise AnswerError("answers", "invalid")
    cleaned: dict[str, Any] = {}
    for question in TEMPLATES[template_id]["questions"]:
        qid = question["id"]
        value = answers.get(qid)
        if not _visible(question, {**answers, **cleaned}):
            continue
        allowed = {o["value"] for o in question.get("options", [])}
        if question["type"] == "choice":
            if value in (None, ""):
                if question["required"]:
                    raise AnswerError(qid, "required")
                continue
            if value not in allowed:
                raise AnswerError(qid, "invalid")
            cleaned[qid] = value
        elif question["type"] == "multi":
            if not isinstance(value, list) or not value:
                if question["required"]:
                    raise AnswerError(qid, "required")
                continue
            if any(item not in allowed for item in value) or len(set(value)) != len(value):
                raise AnswerError(qid, "invalid")
            cleaned[qid] = [o["value"] for o in question["options"] if o["value"] in value]
        elif question["type"] == "text":
            value = (value or "").strip() if isinstance(value, str) or value is None else None
            if value is None:
                raise AnswerError(qid, "invalid")
            if not value:
                if question["required"]:
                    raise AnswerError(qid, "required")
                continue
            if len(value) > question.get("max_length", 200):
                raise AnswerError(qid, "too_long")
            cleaned[qid] = value
        elif question["type"] == "document":
            if value in (None, ""):
                if question["required"]:
                    raise AnswerError(qid, "required")
                continue
            if value not in document_ids:
                raise AnswerError(qid, "invalid")
            cleaned[qid] = value
    return cleaned


# --------------------------------------------------------------------------- proposal
def _tracker(answers: dict[str, Any]) -> str | None:
    tracker = answers.get("tracker")
    return tracker if tracker in ("spreadsheet", "crm") else None


def build_proposal(template_id: str, answers: dict[str, Any], lang: str) -> dict[str, Any]:
    steps: list[tuple[str, str, str | None]] = []  # (step id, kind, connection)
    connections: list[str] = []
    permissions = ["read_input", "prepare_drafts"]
    actions: list[str] = []

    if template_id == "quote_reply":
        steps += [("receive_request", "input", "email"), ("extract_fields", "auto", None), ("check_missing", "auto", None)]
        if answers.get("pricing") == "reference_document" and answers.get("reference_document"):
            steps.append(("use_reference", "auto", "documents"))
            permissions.append("read_documents")
            connections.append("documents")
        steps += [("draft_reply", "auto", None), ("approve_send", "approval", "email")]
        actions.append("send_email")
        connections.append("email")
        if _tracker(answers):
            steps.append(("approve_update", "approval", _tracker(answers)))
            connections.append(_tracker(answers))
            permissions.append("propose_updates")
            actions.append("update_record")
    elif template_id == "order_extraction":
        steps += [("receive_order", "input", "email"), ("extract_fields", "auto", None), ("check_missing", "auto", None), ("organize_record", "auto", None)]
        connections.append("email")
        if answers.get("on_missing") == "ask_customer":
            steps += [("draft_missing_info", "auto", None), ("approve_send", "approval", "email")]
            actions.append("send_email")
        if _tracker(answers):
            steps.append(("approve_update", "approval", _tracker(answers)))
            connections.append(_tracker(answers))
            permissions.append("propose_updates")
            actions.append("update_record")
    elif template_id == "missing_documents":
        steps += [("receive_documents", "input", "email"), ("compare_documents", "auto", None), ("draft_followup", "auto", None), ("approve_send", "approval", "email")]
        connections.append("email")
        actions.append("send_email")
    elif template_id == "legal_intake_triage":
        steps += [("receive_message", "input", "email"), ("classify", "auto", None), ("summarize", "auto", None), ("draft_ack", "auto", None), ("approve_send", "approval", "email")]
        connections.append("email")
        actions.append("send_email")

    unique_connections = list(dict.fromkeys(connections))
    return {
        "steps": [
            {"id": sid, "kind": kind, "label": pick(STEP_LABELS[sid], lang), "connection": conn}
            for sid, kind, conn in steps
        ],
        "connections": [
            {
                "id": cid,
                "label": pick(CONNECTIONS[cid]["label"], lang),
                "kind": CONNECTIONS[cid]["kind"],
                "status": "available" if CONNECTIONS[cid]["kind"] == "internal" else "not_available",
            }
            for cid in unique_connections
        ],
        "permissions": [pick(PERMISSION_LABELS[p], lang) for p in dict.fromkeys(permissions)],
        "forbidden": [pick(label, lang) for label in FORBIDDEN_LABELS],
        "approvals": [pick(ACTION_LABELS[a], lang) for a in dict.fromkeys(actions)],
    }


# --------------------------------------------------------------------------- triggers
TIME_PATTERN = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")


def validate_trigger(mode: str, schedule: dict | None, event: str | None) -> dict[str, Any]:
    if mode not in TRIGGER_MODES:
        raise AnswerError("mode", "invalid")
    config: dict[str, Any] = {"mode": mode}
    if mode == "scheduled":
        schedule = schedule or {}
        if schedule.get("frequency") not in SCHEDULE_FREQUENCIES:
            raise AnswerError("frequency", "invalid")
        if not isinstance(schedule.get("time"), str) or not TIME_PATTERN.match(schedule["time"]):
            raise AnswerError("time", "invalid")
        config["schedule"] = {"frequency": schedule["frequency"], "time": schedule["time"]}
        if schedule["frequency"] == "weekly":
            weekday = schedule.get("weekday")
            if not isinstance(weekday, int) or not 0 <= weekday <= 6:
                raise AnswerError("weekday", "invalid")
            config["schedule"]["weekday"] = weekday
    elif mode == "event":
        if event not in EVENT_SOURCES:
            raise AnswerError("event", "invalid")
        config["event"] = event
    return config


def missing_integrations(mode: str, event: str | None = None) -> list[str]:
    """Connections that must work before the mode can run unattended.

    On-demand runs use text the user pastes, so they need nothing. Scheduled and event-driven
    runs must read the customer's mailbox by themselves, which requires a real integration.
    """
    if mode == "on_demand":
        return []
    needed = EVENT_SOURCES.get(event or "", "email") if mode == "event" else "email"
    return [needed] if CONNECTIONS[needed]["kind"] == "external" else []


# --------------------------------------------------------------------------- extraction helpers
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
INCOTERM_RE = re.compile(r"\b(EXW|FCA|FAS|FOB|CFR|CIF|CPT|CIP|DAP|DPU|DDP)\b(?:\s+([A-Z][\w'’-]+(?:\s[A-Z][\w'’-]+)?))?")
DATE_RE = re.compile(r"\b(\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|\d{4}-\d{2}-\d{2})\b")
DATE_WORDS_RE = re.compile(
    r"\b(\d{1,2}\s+(?:janvier|février|fevrier|mars|avril|mai|juin|juillet|août|aout|septembre|octobre|novembre|décembre|decembre|"
    r"january|february|march|april|may|june|july|august|september|october|november|december)(?:\s+\d{4})?)\b",
    re.IGNORECASE,
)
UNIT = r"(?:kg|kgs|tonnes?|tons?|t|pcs|pi[eè]ces?|pieces?|unit[ée]s?|units?|cartons?|boxes|caisses?|palettes?|pallets?|litres?|liters?|l|m3|conteneurs?|containers?|sacs?|bags?)"
PRODUCT_RE = re.compile(rf"(\d[\d\s.,]*\d|\d)\s*({UNIT})\b\.?\s*(?:de |d'|d’|of )?([^\n,;:.()]{{2,60}}?)(?=\s+(?:et|and|ainsi que)\s+\d|\s+(?:et|and)\s*$|[\n,;:.()]|$)", re.IGNORECASE | re.MULTILINE)
# A number is either digits with an optional decimal part, or groups of three digits separated by a
# single space / non-breaking space / dot / comma. Line breaks never join two numbers together.
NUMBER = r"(?<![\d.,])(?:\d{1,3}(?:[ \u00a0\u202f.,]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d+)?)(?![\d])"
CURRENCY = r"EUR|USD|TND|GBP|MAD|DZD|LYD|CHF|CAD|€|\$|£|euros?|dollars?|dinars?|د\.ت"
AMOUNT_RE = re.compile(rf"(?:({CURRENCY})[ \u00a0]?({NUMBER}))|(?:({NUMBER})[ \u00a0]?({CURRENCY}))(?![A-Za-z])", re.IGNORECASE)
# "$", "dollar" and "dinar" are kept as written: they do not identify one currency on their own.
CURRENCY_CODES = {"€": "EUR", "EURO": "EUR", "EUROS": "EUR", "£": "GBP", "د.ت": "TND"}
ORDER_RE = re.compile(r"(?<![\w])(?:bon de commande|commande|purchase order|order|po|طلبية)\s*(n°|no\.?|nº|#|number|num[ée]ro|رقم)?\s*([:#-])?\s*([A-Z0-9][A-Z0-9/-]{2,})(?![\w])", re.IGNORECASE)
PAYMENT_RE = re.compile(r"((?:paiement|payment|règlement|reglement)[^\n.]{0,60}|\b\d{1,3}\s*(?:jours|days)\b[^\n.]{0,30}|lettre de crédit|letter of credit|\bL/C\b|crédit documentaire|virement[^\n.]{0,40})", re.IGNORECASE)
DESTINATION_RE = re.compile(r"(?:à destination de|a destination de|destination\s*:?|livraison à|livrer à|vers|delivered to|delivery to|shipped to|ship to|to the port of|إلى)\s+(?:le |la |l'|l’|les |the )?([A-ZÀ-Ý\u0600-\u06FF][\w\u0600-\u06FF'’-]+(?:\s[A-ZÀ-Ý][\w'’-]+)?)")
COMPANY_RE = re.compile(r"(?:[Ss]oci[ée]t[ée]|SOCI[ÉE]T[ÉE]|[Cc]ompany|[Ee]ntreprise|[Ee]ts\.?|[ÉéEe]tablissements|شركة)\s*:?\s+([A-ZÀ-Ý\u0600-\u06FF][\w&.'’\u0600-\u06FF-]*(?:\s+[A-ZÀ-Ý\u0600-\u06FF&][\w&.'’\u0600-\u06FF-]*){0,4})")
LEGAL_FORM_RE = re.compile(r"\b([A-Z][\w&'’-]*(?:\s+[A-Z][\w&'’-]*){0,3}\s+(?:SARL|SA|SAS|SUARL|Ltd|LLC|GmbH|Inc|SRL|BV))\b")
URGENT_WORDS = ["urgent", "urgence", "au plus vite", "délai", "delai", "audience", "mise en demeure", "assignation", "deadline", "asap", "hearing", "summons", "عاجل", "جلسة", "أجل"]


def _field(key: str, value: Any, confidence: float, lang: str, reason: str | None = None) -> dict[str, Any]:
    has_value = value not in (None, "", [])
    data = {
        "key": key,
        "label": pick(FIELD_LABELS[key], lang),
        "value": value if has_value else None,
        "confidence": round(confidence if has_value else 0.0, 2),
        "needs_review": (not has_value) or confidence < 0.75 or reason is not None,
    }
    if reason or not has_value:
        data["review_reason"] = reason or "not_found"
    return data


MONTHS = {
    "janvier": 1, "février": 2, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6, "juillet": 7,
    "août": 8, "aout": 8, "septembre": 9, "octobre": 10, "novembre": 11, "décembre": 12, "decembre": 12,
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7, "august": 8,
    "september": 9, "october": 10, "november": 11, "december": 12,
}


def _valid(year: int, month: int, day: int) -> bool:
    try:
        date(year, month, day)
        return True
    except ValueError:
        return False


def assess_date(raw: str) -> str:
    """Return "clear", "ambiguous" or "invalid". Ambiguous dates are never silently interpreted."""
    raw = raw.strip()
    iso = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", raw)
    if iso:
        return "clear" if _valid(*map(int, iso.groups())) else "invalid"
    numeric = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})", raw)
    if numeric:
        first, second, year = map(int, numeric.groups())
        if len(numeric.group(3)) == 3:
            return "invalid"
        two_digit_year = len(numeric.group(3)) == 2
        year = year + 2000 if two_digit_year else year
        day_month = _valid(year, second, first)  # 03/04/2027 read as 3 April
        month_day = _valid(year, first, second)  # 03/04/2027 read as 4 March
        if not day_month and not month_day:
            return "invalid"
        if (day_month and month_day and first != second) or two_digit_year:
            return "ambiguous"
        return "clear"
    words = re.fullmatch(r"(\d{1,2})\s+(\w+)(?:\s+(\d{4}))?", raw, re.IGNORECASE)
    if words:
        month = MONTHS.get(words.group(2).lower())
        if not month or not _valid(int(words.group(3) or 2000), month, int(words.group(1))):
            return "invalid"
        return "clear" if words.group(3) else "ambiguous"  # year missing
    return "invalid"


def _amount_parts(raw: str) -> str | None:
    """Flag amounts whose separators can be read two ways (1,500 = 1.5 or 1500?)."""
    if re.fullmatch(r"\d{1,3}[.,]\d{3}", raw):
        return "ambiguous_separator"
    if "," in raw and "." in raw:
        return None
    return None


def _clean_number(raw: str) -> str:
    return re.sub(r"[\s\u00a0\u202f]+", " ", raw.strip())


def _order_number(text: str) -> tuple[str | None, float, str | None]:
    candidates: list[tuple[str, float]] = []
    for match in ORDER_RE.finditer(text):
        marker, colon, code = match.groups()
        if not re.search(r"\d", code):
            continue
        if re.match(rf"\s*{UNIT}\b", text[match.end():], re.IGNORECASE):
            continue  # "commande 500 kg" is a quantity, not an order number
        explicit = bool(marker or colon) or bool(re.search(r"[A-Za-z]", code)) or "-" in code or "/" in code
        candidates.append((code, 0.8 if explicit else 0.4))
    distinct = list(dict.fromkeys(code for code, _ in candidates))
    if not distinct:
        return None, 0.0, None
    if len(distinct) > 1:
        return distinct[0], 0.5, "multiple_values"
    best = max(conf for code, conf in candidates if code == distinct[0])
    return distinct[0], best, None if best >= 0.75 else "no_explicit_marker"


def extract_field(key: str, text: str, lang: str) -> dict[str, Any]:
    if key == "contact_email":
        emails = list(dict.fromkeys(EMAIL_RE.findall(text)))
        return _field(key, emails[0] if emails else None, 0.9 if len(emails) == 1 else 0.6, lang)
    if key == "company":
        match = COMPANY_RE.search(text) or LEGAL_FORM_RE.search(text)
        return _field(key, match.group(1).strip() if match else None, 0.7, lang)
    if key == "products":
        lines = []
        for qty, unit, product in PRODUCT_RE.findall(text):
            product = product.strip(" -–")
            if product and not product.lower().startswith(("jours", "days")):
                lines.append(f"{_clean_number(qty)} {unit} — {product}")
        lines = list(dict.fromkeys(lines))[:10]
        return _field(key, lines, 0.7, lang)
    if key == "incoterm":
        matches = list(INCOTERM_RE.finditer(text))
        value = " ".join(part for part in matches[0].groups() if part) if matches else None
        if len({m.group(1) for m in matches}) > 1:
            return _field(key, value, 0.5, lang, "multiple_values")
        return _field(key, value, 0.9, lang)
    if key == "destination":
        match = DESTINATION_RE.search(text)
        return _field(key, match.group(1).strip() if match else None, 0.6, lang)
    if key == "deadline" or key == "dates":
        dates = list(dict.fromkeys(DATE_RE.findall(text) + DATE_WORDS_RE.findall(text)))
        assessments = {assess_date(d) for d in dates}
        reason = "invalid_date" if "invalid" in assessments else "ambiguous_date" if "ambiguous" in assessments else None
        if key == "dates":
            return _field(key, dates[:10], 0.8 if reason is None else 0.5, lang, reason)
        if len(dates) > 1:
            return _field(key, dates[0], 0.5, lang, reason or "multiple_values")
        return _field(key, dates[0] if dates else None, 0.8 if reason is None else 0.4, lang, reason)
    if key == "order_number":
        value, confidence, reason = _order_number(text)
        return _field(key, value, confidence, lang, reason)
    if key == "amounts":
        values, reason = [], None
        for cur1, amt1, amt2, cur2 in AMOUNT_RE.findall(text):
            amount, currency = (amt1, cur1) if amt1 else (amt2, cur2)
            currency = currency.upper() if currency.isascii() else currency
            currency = CURRENCY_CODES.get(currency, currency)
            if currency in ("$", "DOLLAR", "DOLLARS", "DINAR", "DINARS"):
                reason = "ambiguous_currency"
            reason = reason or _amount_parts(amount.strip())
            values.append(f"{_clean_number(amount)} {currency}")
        values = list(dict.fromkeys(values))[:10]
        return _field(key, values, 0.6, lang, reason if values else None)
    if key == "payment_terms":
        match = PAYMENT_RE.search(text)
        return _field(key, match.group(0).strip() if match else None, 0.6, lang)
    raise KeyError(key)


# --------------------------------------------------------------------------- drafts
DRAFTS: dict[str, dict[str, str]] = {
    "quote_reply": {
        "fr": "Bonjour,\n\nMerci pour votre demande{company}. Nous avons bien noté les éléments suivants :\n{lines}\n\nPrix et délais : [À COMPLÉTER PAR VOS SOINS]\n{reference}{questions}\nNous restons à votre disposition pour toute précision.\n\nCordialement,\n{signature}",
        "en": "Hello,\n\nThank you for your request{company}. We have noted the following:\n{lines}\n\nPrices and lead times: [TO BE COMPLETED BY YOU]\n{reference}{questions}\nPlease let us know if you need any further detail.\n\nKind regards,\n{signature}",
        "ar": "مرحبًا،\n\nشكرًا على طلبكم{company}. لقد سجّلنا العناصر التالية:\n{lines}\n\nالأسعار والآجال: [يُكمَل من قِبلكم]\n{reference}{questions}\nنبقى على ذمّتكم لأي توضيح.\n\nمع التحية،\n{signature}",
    },
    "ask_customer": {
        "fr": "Bonjour,\n\nNous avons bien reçu votre commande{order}. Afin de la traiter, pourriez-vous nous préciser :\n{lines}\n\nMerci par avance.\n\nCordialement,\n{signature}",
        "en": "Hello,\n\nWe have received your order{order}. To process it, could you please confirm:\n{lines}\n\nThank you in advance.\n\nKind regards,\n{signature}",
        "ar": "مرحبًا،\n\nتلقّينا طلبيتكم{order}. لمعالجتها، نرجو توضيح ما يلي:\n{lines}\n\nشكرًا مسبقًا.\n\nمع التحية،\n{signature}",
    },
    "missing_documents": {
        "fr": "Bonjour,\n\nPour finaliser le dossier de l’expédition{reference}, il nous manque encore :\n{lines}\n\nPourriez-vous nous les transmettre dès que possible ?\n\nMerci et bonne journée,\n{signature}",
        "en": "Hello,\n\nTo complete the shipment file{reference}, we are still missing:\n{lines}\n\nCould you please send them as soon as possible?\n\nThank you,\n{signature}",
        "ar": "مرحبًا،\n\nلاستكمال ملف الشحنة{reference}، ما زالت تنقصنا الوثائق التالية:\n{lines}\n\nنرجو إرسالها في أقرب الآجال.\n\nشكرًا لكم،\n{signature}",
    },
    "legal_ack": {
        "fr": "Bonjour,\n\nNous accusons réception de votre message. Il sera examiné par un membre du cabinet, qui reviendra vers vous. Ce message ne constitue ni un avis juridique ni une acceptation de mandat.\n\nCordialement,\n{signature}",
        "en": "Hello,\n\nWe acknowledge receipt of your message. A member of the firm will review it and get back to you. This message is neither legal advice nor an acceptance of engagement.\n\nKind regards,\n{signature}",
        "ar": "مرحبًا،\n\nنُعلمكم باستلام رسالتكم. سيطّلع عليها أحد أعضاء المكتب ويعود إليكم. لا تُعدّ هذه الرسالة رأيًا قانونيًا ولا قبولًا للتكليف.\n\nمع التحية،\n{signature}",
    },
}

SUBJECTS: dict[str, dict[str, str]] = {
    "quote_reply": {"fr": "Votre demande de devis", "en": "Your quote request", "ar": "طلب عرض السعر"},
    "ask_customer": {"fr": "Précisions sur votre commande", "en": "Details about your order", "ar": "توضيحات حول طلبيتكم"},
    "missing_documents": {"fr": "Pièces manquantes — expédition", "en": "Missing documents — shipment", "ar": "وثائق ناقصة — شحنة"},
    "legal_ack": {"fr": "Accusé de réception", "en": "Acknowledgement of receipt", "ar": "إشعار استلام"},
}

PLACEHOLDER_SIGNATURE = {"fr": "[Votre nom et entreprise]", "en": "[Your name and company]", "ar": "[اسمك واسم مؤسستك]"}
# Only the file name of the reference document is known to the engine: its content and prices are
# never read, so the draft tells the user to look the prices up themselves.
REFERENCE_LINE = {
    "fr": "Grille tarifaire à appliquer (à consulter par vos soins) : {name}\n",
    "en": "Price list to apply (to be checked by you): {name}\n",
    "ar": "قائمة الأسعار المعتمدة (يُرجى الرجوع إليها بنفسك): {name}\n",
}
QUESTIONS_LINE = {"fr": "\nPourriez-vous préciser : {items} ?\n", "en": "\nCould you please specify: {items}?\n", "ar": "\nنرجو توضيح: {items}\n"}


def _draft(kind: str, lang: str, **values: str) -> dict[str, str]:
    body = DRAFTS[kind][lang]
    for name, value in values.items():
        body = body.replace("{" + name + "}", value)
    return {"subject": SUBJECTS[kind][lang], "body": body, "language": lang}


def _bullets(items: list[str]) -> str:
    return "\n".join(f"- {item}" for item in items)


def _format_value(value: Any) -> str:
    return ", ".join(value) if isinstance(value, list) else str(value)


# --------------------------------------------------------------------------- document mentions
# Words that, in the same sentence, mean the document is NOT (yet) there.
ABSENCE_CUES = [
    "manque", "manquent", "manquant", "manquante", "pas reçu", "pas recu", "pas encore", "absent", "absente",
    "n'avons pas", "attendons", "en attente", "à fournir", "a fournir", "à envoyer", "à transmettre", "sans ",
    "missing", "not received", "not yet", "without", "pending", "awaiting", "still need", "to be sent", "lacking",
    "ينقص", "تنقص", "ناقص", "ناقصة", "لم ", "بدون", "غير متوفر", "في انتظار",
]
# Mentions that look like a document but are a different one (a pro forma is not a commercial invoice).
LOOKALIKES = {"commercial_invoice": ["proforma", "pro forma", "pro-forma"]}
TO_VERIFY_SUFFIX = {"fr": " (mention ambiguë, à vérifier)", "en": " (unclear mention, to check)", "ar": " (إشارة غير واضحة، يجب التحقق)"}
SENTENCE_SPLIT = re.compile(r"(?<=[.!?؟؛;])\s+|\n+")


def classify_mention(text: str, doc_id: str) -> str:
    """"mentioned", "absent" or "unclear" for one expected document, from the text only."""
    keywords = EXPORT_DOCUMENTS[doc_id]["keywords"]
    clean = absent = unclear = 0
    for sentence in SENTENCE_SPLIT.split(_normalize(text)):
        if not any(_contains(sentence, kw) for kw in keywords):
            continue
        if any(cue in sentence for cue in ABSENCE_CUES):
            absent += 1
        elif any(word in sentence for word in LOOKALIKES.get(doc_id, [])):
            unclear += 1
        else:
            clean += 1
    if clean and not absent and not unclear:
        return "mentioned"
    if absent and not clean and not unclear:
        return "absent"
    if not (clean or absent or unclear):
        return "absent"
    return "unclear"


# --------------------------------------------------------------------------- run
def run_template(
    template_id: str,
    answers: dict[str, Any],
    input_text: str,
    lang: str,
    reference_name: str | None = None,
) -> dict[str, Any]:
    """Execute a template on an input text. Pure function: no I/O, no external call."""
    text = (input_text or "")[:MAX_INPUT_CHARS]
    draft_lang = answers.get("reply_language", "fr")
    signature = answers.get("signature") or PLACEHOLDER_SIGNATURE[draft_lang]
    output: dict[str, Any] = {
        "fields": [],
        "missing": [],
        "record": None,
        "draft": None,
        "documents": None,
        "category": None,
        "warnings": [],
        "proposed_actions": [],
    }

    if template_id in ("quote_reply", "order_extraction"):
        fields = [extract_field(key, text, lang) for key in answers.get("fields", [])]
        output["fields"] = fields
        output["missing"] = [f["label"] for f in fields if f["value"] is None]
        if any(f["needs_review"] and f["value"] is not None for f in fields):
            output["warnings"].append("uncertain_values")

        if template_id == "quote_reply":
            found = [f for f in fields if f["value"] is not None and f["key"] != "contact_email"]
            lines = _bullets([f"{pick(FIELD_LABELS[f['key']], draft_lang)} : {_format_value(f['value'])}" for f in found]) or "-"
            company = next((f["value"] for f in fields if f["key"] == "company" and f["value"]), None)
            missing_labels = [pick(FIELD_LABELS[f["key"]], draft_lang).lower() for f in fields if f["value"] is None and f["key"] in ("products", "incoterm", "destination", "deadline")]
            reference = REFERENCE_LINE[draft_lang].replace("{name}", reference_name) if reference_name else ""
            questions = QUESTIONS_LINE[draft_lang].replace("{items}", ", ".join(missing_labels)) if missing_labels else ""
            company_part = {"fr": f" au nom de {company}", "en": f" on behalf of {company}", "ar": f" باسم {company}"}[draft_lang] if company else ""
            output["draft"] = _draft("quote_reply", draft_lang, lines=lines, company=company_part, reference=reference, questions=questions, signature=signature)
            output["warnings"].append("prices_not_filled")
            if reference_name:
                output["warnings"].append("reference_not_read")
            recipient = next((f["value"] for f in fields if f["key"] == "contact_email" and f["value"]), None)
            output["proposed_actions"].append({"type": "send_email", "payload": {"to": recipient, **output["draft"]}})
            if not recipient:
                output["warnings"].append("recipient_unknown")
        else:
            output["record"] = {f["label"]: f["value"] for f in fields}
            if answers.get("on_missing") == "ask_customer" and output["missing"]:
                order = next((f["value"] for f in fields if f["key"] == "order_number" and f["value"]), None)
                order_part = f" {order}" if order else ""
                missing_draft = [pick(FIELD_LABELS[f["key"]], draft_lang) for f in fields if f["value"] is None]
                output["draft"] = _draft("ask_customer", draft_lang, order=order_part, lines=_bullets(missing_draft), signature=signature)
                recipient = extract_field("contact_email", text, lang)["value"]
                output["proposed_actions"].append({"type": "send_email", "payload": {"to": recipient, **output["draft"]}})
                if not recipient:
                    output["warnings"].append("recipient_unknown")

        if _tracker(answers):
            output["proposed_actions"].append({
                "type": "update_record",
                "payload": {
                    "target": _tracker(answers),
                    "values": {f["key"]: f["value"] for f in fields},
                    "labels": {f["key"]: f["label"] for f in fields},
                },
            })

    elif template_id == "missing_documents":
        # Indicative help only: the engine reads the text provided, never the files themselves,
        # and does not check whether a document is valid, complete or compliant.
        expected = answers.get("required_documents", [])
        present, missing, to_verify = [], [], []
        for doc_id in expected:
            mention = classify_mention(text, doc_id)
            {"mentioned": present, "absent": missing, "unclear": to_verify}[mention].append(doc_id)
        suffix = TO_VERIFY_SUFFIX[lang]
        output["documents"] = {
            "present": [pick(EXPORT_DOCUMENTS[d]["label"], lang) for d in present],
            # Unclear mentions are never shown as received: they are listed with the missing ones.
            "missing": [pick(EXPORT_DOCUMENTS[d]["label"], lang) for d in missing]
            + [pick(EXPORT_DOCUMENTS[d]["label"], lang) + suffix for d in to_verify],
            "to_verify": [pick(EXPORT_DOCUMENTS[d]["label"], lang) for d in to_verify],
            "method": "text_keywords",
        }
        output["missing"] = output["documents"]["missing"]
        output["warnings"].append("keyword_detection")
        if to_verify:
            output["warnings"].append("documents_to_verify")
        missing = missing + to_verify
        if missing:
            order = extract_field("order_number", text, lang)["value"]
            reference = f" {order}" if order else ""
            output["draft"] = _draft(
                "missing_documents", draft_lang,
                reference=reference,
                lines=_bullets([
                    pick(EXPORT_DOCUMENTS[d]["label"], draft_lang) + (TO_VERIFY_SUFFIX[draft_lang] if d in to_verify else "")
                    for d in missing
                ]),
                signature=signature,
            )
            recipient = extract_field("contact_email", text, lang)["value"]
            output["proposed_actions"].append({"type": "send_email", "payload": {"to": recipient, "recipient_role": answers.get("recipient"), **output["draft"]}})
            if not recipient:
                output["warnings"].append("recipient_unknown")

    elif template_id == "legal_intake_triage":
        normalized = _normalize(text)
        scores = []
        for cat_id in answers.get("categories", []):
            hits = sum(1 for kw in LEGAL_CATEGORIES[cat_id]["keywords"] if _contains(normalized, kw))
            if hits:
                scores.append((hits, cat_id))
        scores.sort(reverse=True)
        category = pick(LEGAL_CATEGORIES[scores[0][1]]["label"], lang) if scores else None
        urgent = [word for word in URGENT_WORDS if _contains(normalized, word)]
        sentences = [s.strip() for s in re.split(r"(?<=[.!?؟])\s+|\n+", text) if len(s.strip()) > 20]
        summary = " ".join(sentences[:3])[:600] or None
        output["fields"] = [
            _field("category", category, 0.6, lang),
            _field("urgency", ", ".join(urgent) if urgent else None, 0.7, lang),
            extract_field("dates", text, lang),
            _field("summary", summary, 0.5, lang),
        ]
        output["category"] = category
        output["warnings"] += ["legal_no_conclusion", "uncertain_values"]
        if urgent:
            output["warnings"].append("urgent_review")
        output["draft"] = _draft("legal_ack", draft_lang, signature=signature)
        recipient = extract_field("contact_email", text, lang)["value"]
        output["proposed_actions"].append({"type": "send_email", "payload": {"to": recipient, **output["draft"]}})
        if not recipient:
            output["warnings"].append("recipient_unknown")

    for action in output["proposed_actions"]:
        action["label"] = pick(ACTION_LABELS[action["type"]], lang)
        action["requires_approval"] = True
    return output
