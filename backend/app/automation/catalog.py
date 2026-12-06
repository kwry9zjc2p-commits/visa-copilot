"""Static catalog of sectors, automation templates, questions, steps and connections.

Everything the product claims to automate is declared here. A request that does not match a
template is reported as out of scope instead of being "handled" by a generic agent.
All user-facing labels exist in French, English and Arabic.
"""

from __future__ import annotations

LANGS = ("fr", "en", "ar")


def L(fr: str, en: str, ar: str) -> dict[str, str]:
    return {"fr": fr, "en": en, "ar": ar}


def pick(labels: dict[str, str], lang: str) -> str:
    return labels.get(lang) or labels["fr"]


# --------------------------------------------------------------------------- sectors
# status: available (full launch target), limited (a few careful templates), coming_soon.
SECTORS: dict[str, dict] = {
    "exporter": {
        "status": "available",
        "label": L("Entreprise exportatrice", "Exporting business", "مؤسسة مصدّرة"),
    },
    "law_firm": {
        "status": "limited",
        "label": L("Cabinet juridique", "Law firm", "مكتب محاماة"),
        "note": L(
            "Tri, résumé et brouillons uniquement. L’outil ne remplace pas l’avocat et ne formule aucune conclusion juridique.",
            "Triage, summaries and drafts only. The tool does not replace a lawyer and never gives a legal conclusion.",
            "الفرز والتلخيص وإعداد المسودات فقط. لا تحلّ الأداة محلّ المحامي ولا تقدّم أي استنتاج قانوني.",
        ),
    },
    "agency": {
        "status": "coming_soon",
        "label": L("Agence (marketing, communication…)", "Agency (marketing, communications…)", "وكالة (تسويق، اتصال…)"),
    },
    "other": {
        "status": "coming_soon",
        "label": L("Autre activité", "Other business", "نشاط آخر"),
    },
}

# --------------------------------------------------------------------------- shared option lists
LANGUAGE_OPTIONS = {
    "fr": L("Français", "French", "الفرنسية"),
    "en": L("Anglais", "English", "الإنجليزية"),
    "ar": L("Arabe", "Arabic", "العربية"),
}

FIELD_LABELS: dict[str, dict[str, str]] = {
    "company": L("Société", "Company", "الشركة"),
    "contact_email": L("E-mail du contact", "Contact email", "البريد الإلكتروني لجهة الاتصال"),
    "products": L("Produits et quantités", "Products and quantities", "المنتجات والكميات"),
    "incoterm": L("Incoterm", "Incoterm", "شرط التسليم (Incoterm)"),
    "destination": L("Destination", "Destination", "الوجهة"),
    "deadline": L("Date souhaitée", "Requested date", "التاريخ المطلوب"),
    "order_number": L("Numéro de commande", "Order number", "رقم الطلبية"),
    "amounts": L("Montants et devise", "Amounts and currency", "المبالغ والعملة"),
    "payment_terms": L("Conditions de paiement", "Payment terms", "شروط الدفع"),
    "category": L("Catégorie suggérée", "Suggested category", "التصنيف المقترح"),
    "urgency": L("Urgence signalée", "Flagged urgency", "الاستعجال المرصود"),
    "dates": L("Dates mentionnées", "Dates mentioned", "التواريخ المذكورة"),
    "summary": L("Résumé factuel", "Factual summary", "ملخص وقائعي"),
}

EXPORT_DOCUMENTS: dict[str, dict] = {
    "commercial_invoice": {
        "label": L("Facture commerciale", "Commercial invoice", "الفاتورة التجارية"),
        "keywords": ["facture commerciale", "commercial invoice", "invoice", "facture", "فاتورة"],
    },
    "packing_list": {
        "label": L("Liste de colisage", "Packing list", "قائمة التعبئة"),
        "keywords": ["liste de colisage", "packing list", "colisage", "قائمة التعبئة"],
    },
    "certificate_of_origin": {
        "label": L("Certificat d’origine", "Certificate of origin", "شهادة المنشأ"),
        "keywords": ["certificat d'origine", "certificat d’origine", "certificate of origin", "شهادة المنشأ", "شهادة منشأ"],
    },
    "eur1": {
        "label": L("Certificat EUR.1", "EUR.1 certificate", "شهادة EUR.1"),
        "keywords": ["eur.1", "eur1", "eur 1"],
    },
    "bill_of_lading": {
        "label": L("Connaissement (B/L)", "Bill of lading (B/L)", "سند الشحن"),
        "keywords": ["connaissement", "bill of lading", "b/l", "bl n", "سند الشحن", "awb", "lettre de transport"],
    },
    "phytosanitary_certificate": {
        "label": L("Certificat phytosanitaire", "Phytosanitary certificate", "الشهادة الصحية النباتية"),
        "keywords": ["phytosanitaire", "phytosanitary", "صحية نباتية"],
    },
    "insurance_certificate": {
        "label": L("Certificat d’assurance", "Insurance certificate", "شهادة التأمين"),
        "keywords": ["assurance", "insurance", "تأمين"],
    },
    "export_declaration": {
        "label": L("Déclaration d’exportation", "Export declaration", "التصريح الجمركي بالتصدير"),
        "keywords": ["déclaration d'export", "déclaration d’export", "export declaration", "dae", "تصريح", "déclaration en douane"],
    },
}

LEGAL_CATEGORIES: dict[str, dict] = {
    "commercial": {
        "label": L("Droit commercial", "Commercial law", "القانون التجاري"),
        "keywords": ["contrat", "fournisseur", "client", "facture", "société", "contract", "supplier", "invoice", "عقد", "شركة"],
    },
    "employment": {
        "label": L("Droit du travail", "Employment law", "قانون الشغل"),
        "keywords": ["licenciement", "salarié", "employeur", "travail", "dismissal", "employee", "employer", "شغل", "عامل", "طرد"],
    },
    "family": {
        "label": L("Droit de la famille", "Family law", "قانون الأسرة"),
        "keywords": ["divorce", "garde", "pension", "succession", "custody", "inheritance", "طلاق", "حضانة", "ميراث"],
    },
    "real_estate": {
        "label": L("Immobilier", "Real estate", "العقارات"),
        "keywords": ["bail", "loyer", "propriétaire", "locataire", "lease", "rent", "landlord", "tenant", "كراء", "عقار"],
    },
}

# --------------------------------------------------------------------------- connections
# "internal" connections are provided by the product itself; others need a real integration
# with the customer's application, which this version does not provide yet.
CONNECTIONS: dict[str, dict] = {
    "email": {
        "kind": "external",
        "label": L("Messagerie (ex. Gmail, Outlook)", "Mailbox (e.g. Gmail, Outlook)", "البريد الإلكتروني (مثل Gmail أو Outlook)"),
    },
    "spreadsheet": {
        "kind": "external",
        "label": L("Tableur de suivi", "Tracking spreadsheet", "جدول المتابعة"),
    },
    "crm": {
        "kind": "external",
        "label": L("CRM", "CRM", "نظام إدارة العملاء (CRM)"),
    },
    "documents": {
        "kind": "internal",
        "label": L("Bibliothèque de documents de l’application", "In-app document library", "مكتبة المستندات داخل التطبيق"),
    },
}

STEP_LABELS: dict[str, dict[str, str]] = {
    "receive_request": L("Recevoir la demande (texte collé ou courriel)", "Receive the request (pasted text or email)", "استلام الطلب (نص منسوخ أو بريد إلكتروني)"),
    "receive_order": L("Recevoir la commande (texte collé ou courriel)", "Receive the order (pasted text or email)", "استلام الطلبية (نص منسوخ أو بريد إلكتروني)"),
    "receive_documents": L("Recevoir la liste des pièces reçues", "Receive the list of documents received", "استلام قائمة الوثائق الواردة"),
    "receive_message": L("Recevoir le message entrant", "Receive the incoming message", "استلام الرسالة الواردة"),
    "extract_fields": L("Extraire les informations demandées", "Extract the requested information", "استخراج المعلومات المطلوبة"),
    "check_missing": L("Signaler les informations manquantes ou incertaines", "Flag missing or uncertain information", "الإشارة إلى المعلومات الناقصة أو غير المؤكدة"),
    "use_reference": L(
        "Mentionner le document de référence choisi (son contenu et ses prix ne sont pas lus)",
        "Mention the chosen reference document (its content and prices are not read)",
        "الإشارة إلى المستند المرجعي المختار (لا يُقرأ محتواه ولا أسعاره)",
    ),
    "draft_reply": L("Préparer un brouillon de réponse (prix à compléter par vous)", "Prepare a draft reply (prices completed by you)", "إعداد مسودة رد (تُكمل الأسعار بنفسك)"),
    "organize_record": L("Organiser les informations dans une fiche structurée", "Organize the information into a structured record", "تنظيم المعلومات في بطاقة منظّمة"),
    "compare_documents": L(
        "Comparer les pièces mentionnées dans le texte avec la liste attendue (aide indicative, aucun fichier vérifié)",
        "Compare the documents mentioned in the text with the expected list (indicative help, no file checked)",
        "مقارنة الوثائق المذكورة في النص مع القائمة المنتظرة (مساعدة إرشادية، دون فحص أي ملف)",
    ),
    "draft_followup": L("Préparer un brouillon de relance", "Prepare a follow-up draft", "إعداد مسودة تذكير"),
    "draft_missing_info": L("Préparer une demande de précisions au client", "Prepare a request for clarification to the customer", "إعداد طلب توضيح للعميل"),
    "classify": L("Suggérer une catégorie et signaler l’urgence", "Suggest a category and flag urgency", "اقتراح تصنيف ورصد الاستعجال"),
    "summarize": L("Rédiger un résumé factuel (sans avis juridique)", "Write a factual summary (no legal opinion)", "كتابة ملخص وقائعي (دون رأي قانوني)"),
    "draft_ack": L("Préparer un accusé de réception neutre", "Prepare a neutral acknowledgement", "إعداد إشعار استلام محايد"),
    "approve_send": L("Validation humaine avant tout envoi", "Human approval before anything is sent", "مصادقة بشرية قبل أي إرسال"),
    "approve_update": L("Validation humaine avant la mise à jour du suivi", "Human approval before updating the tracker", "مصادقة بشرية قبل تحديث المتابعة"),
}

ACTION_LABELS: dict[str, dict[str, str]] = {
    "send_email": L("Envoyer un courriel", "Send an email", "إرسال بريد إلكتروني"),
    "update_record": L("Mettre à jour le suivi", "Update the tracker", "تحديث المتابعة"),
}

PERMISSION_LABELS: dict[str, dict[str, str]] = {
    "read_input": L("Lire le texte ou le message que vous lui fournissez", "Read the text or message you provide", "قراءة النص أو الرسالة التي تقدّمها"),
    "read_documents": L(
        "Associer le document de référence choisi (nom du fichier uniquement)",
        "Link the reference document you chose (file name only)",
        "ربط المستند المرجعي الذي اخترته (اسم الملف فقط)",
    ),
    "prepare_drafts": L("Préparer des brouillons", "Prepare drafts", "إعداد المسودات"),
    "propose_updates": L("Proposer une mise à jour du suivi", "Propose a tracker update", "اقتراح تحديث للمتابعة"),
}

FORBIDDEN_LABELS: list[dict[str, str]] = [
    L("Envoyer un courriel sans votre validation", "Send an email without your approval", "إرسال بريد دون مصادقتك"),
    L("Modifier ou supprimer un fichier ou un dossier", "Change or delete a file or record", "تعديل أو حذف ملف أو سجل"),
    L("Fixer un prix ou engager votre entreprise", "Set a price or commit your business", "تحديد سعر أو إلزام مؤسستك"),
    L("Agir dans vos applications sans connexion autorisée", "Act in your apps without an authorized connection", "التصرّف في تطبيقاتك دون ربط مُرخّص"),
]


def _language_question() -> dict:
    return {
        "id": "reply_language",
        "type": "choice",
        "required": True,
        "default": "fr",
        "label": L("Langue du brouillon", "Draft language", "لغة المسودة"),
        "options": [{"value": key, "label": label} for key, label in LANGUAGE_OPTIONS.items()],
    }


def _signature_question() -> dict:
    return {
        "id": "signature",
        "type": "text",
        "required": False,
        "max_length": 120,
        "label": L("Signature du brouillon", "Draft signature", "توقيع المسودة"),
        "hint": L("Ex. le nom de votre entreprise. Laissez vide pour un espace à compléter.", "E.g. your company name. Leave empty for a placeholder.", "مثلًا اسم مؤسستك. اتركه فارغًا ليظهر مكان للإكمال."),
    }


def _tracker_question(default: str = "spreadsheet") -> dict:
    return {
        "id": "tracker",
        "type": "choice",
        "required": True,
        "default": default,
        "label": L("Quelle application de suivi mettre à jour ?", "Which tracking app should be updated?", "أي تطبيق متابعة يجب تحديثه؟"),
        "options": [
            {"value": "spreadsheet", "label": CONNECTIONS["spreadsheet"]["label"]},
            {"value": "crm", "label": CONNECTIONS["crm"]["label"]},
            {"value": "none", "label": L("Aucune — fiche affichée seulement", "None — record shown only", "لا شيء — تُعرض البطاقة فقط")},
        ],
    }


# --------------------------------------------------------------------------- templates
TEMPLATES: dict[str, dict] = {
    "quote_reply": {
        "sector": "exporter",
        "title": L(
            "Préparer un brouillon de réponse ou de devis",
            "Prepare a draft reply or quote",
            "إعداد مسودة رد أو عرض سعر",
        ),
        "description": L(
            "À partir d’une demande de devis reçue, extrait les informations utiles et prépare une réponse que vous complétez et validez.",
            "From a quote request, extracts the useful information and prepares a reply that you complete and approve.",
            "انطلاقًا من طلب عرض سعر، يستخرج المعلومات المفيدة ويُعدّ ردًّا تُكمله وتصادق عليه.",
        ),
        "example": L(
            "Quand je reçois une demande de devis, prépare une réponse et mets à jour mon suivi.",
            "When I receive a quote request, prepare a reply and update my tracker.",
            "عندما أتلقى طلب عرض سعر، حضّر ردًّا وحدّث متابعتي.",
        ),
        "keywords": [
            "devis", "cotation", "offre de prix", "demande de prix", "proforma", "pro forma", "répondre", "réponse",
            "quote", "quotation", "rfq", "price request", "reply",
            "عرض سعر", "عرض أسعار", "تسعيرة", "رد",
        ],
        "questions": [
            {
                "id": "fields",
                "type": "multi",
                "required": True,
                "default": ["company", "contact_email", "products", "incoterm", "destination", "deadline"],
                "label": L("Quelles informations extraire de la demande ?", "Which information should be extracted?", "ما المعلومات التي يجب استخراجها من الطلب؟"),
                "options": [{"value": key, "label": FIELD_LABELS[key]} for key in ("company", "contact_email", "products", "incoterm", "destination", "deadline")],
            },
            {
                "id": "pricing",
                "type": "choice",
                "required": True,
                "default": "manual",
                "label": L("Comment les prix sont-ils renseignés ?", "How are prices filled in?", "كيف تُحدَّد الأسعار؟"),
                "hint": L("L’outil n’invente jamais de prix : il laisse un espace à compléter.", "The tool never invents prices: it leaves a placeholder.", "لا تخترع الأداة أي سعر: تترك مكانًا للإكمال."),
                "options": [
                    {"value": "manual", "label": L("Je complète les prix moi-même", "I fill in prices myself", "أُكمل الأسعار بنفسي")},
                    {"value": "reference_document", "label": L("Je joins une grille tarifaire de référence", "I attach a reference price list", "أرفق قائمة أسعار مرجعية")},
                ],
            },
            {
                "id": "reference_document",
                "type": "document",
                "required": False,
                "show_if": {"pricing": "reference_document"},
                "label": L("Document de référence", "Reference document", "المستند المرجعي"),
                "hint": L(
                    "Choisissez un document déjà ajouté dans « Documents ». Seul son nom est repris dans le brouillon : son contenu et ses prix ne sont pas lus.",
                    "Choose a document already added in “Documents”. Only its name is used in the draft: its content and prices are not read.",
                    "اختر مستندًا أُضيف مسبقًا في «المستندات». يُذكر اسمه فقط في المسودة: لا يُقرأ محتواه ولا أسعاره.",
                ),
            },
            _tracker_question(),
            _language_question(),
            _signature_question(),
        ],
    },
    "order_extraction": {
        "sector": "exporter",
        "title": L(
            "Extraire et organiser les informations d’une commande",
            "Extract and organize order information",
            "استخراج معلومات الطلبية وتنظيمها",
        ),
        "description": L(
            "Lit une commande reçue, en extrait les données clés dans une fiche structurée et signale ce qui manque.",
            "Reads an incoming order, extracts the key data into a structured record and flags what is missing.",
            "يقرأ الطلبية الواردة ويستخرج بياناتها الأساسية في بطاقة منظّمة ويُشير إلى النواقص.",
        ),
        "example": L(
            "Quand une commande arrive, extrais le numéro, les produits, les quantités et l’Incoterm et range-les dans mon tableau.",
            "When an order arrives, extract the number, products, quantities and Incoterm and put them in my sheet.",
            "عندما تصل طلبية، استخرج الرقم والمنتجات والكميات وشرط التسليم وضعها في جدولي.",
        ),
        "keywords": [
            "commande", "bon de commande", "extraire", "extraction", "organiser", "tableau", "saisie",
            "order", "purchase order", "po", "extract", "organize", "spreadsheet",
            "طلبية", "طلب شراء", "استخراج", "تنظيم", "جدول",
        ],
        "questions": [
            {
                "id": "fields",
                "type": "multi",
                "required": True,
                "default": ["order_number", "company", "products", "amounts", "incoterm", "destination", "deadline", "payment_terms"],
                "label": L("Quelles informations extraire de la commande ?", "Which order information should be extracted?", "ما معلومات الطلبية التي يجب استخراجها؟"),
                "options": [{"value": key, "label": FIELD_LABELS[key]} for key in ("order_number", "company", "contact_email", "products", "amounts", "incoterm", "destination", "deadline", "payment_terms")],
            },
            _tracker_question(),
            {
                "id": "on_missing",
                "type": "choice",
                "required": True,
                "default": "flag",
                "label": L("Si une information manque…", "If information is missing…", "إذا كانت هناك معلومة ناقصة…"),
                "options": [
                    {"value": "flag", "label": L("La signaler seulement", "Only flag it", "الإشارة إليها فقط")},
                    {"value": "ask_customer", "label": L("Préparer aussi une demande de précisions", "Also prepare a clarification request", "إعداد طلب توضيح أيضًا")},
                ],
            },
            _language_question(),
        ],
    },
    "missing_documents": {
        "sector": "exporter",
        "title": L(
            "Repérer les pièces manquantes et préparer une relance",
            "Spot missing documents and prepare a follow-up",
            "رصد الوثائق الناقصة وإعداد تذكير",
        ),
        "description": L(
            "Repère, dans le texte que vous fournissez, les pièces mentionnées pour une expédition et les compare à votre liste attendue, puis prépare une relance. Aide indicative : les fichiers eux-mêmes et leur conformité ne sont pas vérifiés.",
            "Spots, in the text you provide, the documents mentioned for a shipment and compares them with your expected list, then prepares a follow-up. Indicative help: the files themselves and their compliance are not checked.",
            "يرصد في النص الذي تقدّمه الوثائق المذكورة لشحنة ما ويقارنها بقائمتك المنتظرة ثم يُعدّ تذكيرًا. مساعدة إرشادية: لا تُفحص الملفات نفسها ولا مطابقتها.",
        ),
        "example": L(
            "Vérifie quelles pièces manquent pour une expédition et prépare une relance au transitaire.",
            "Check which documents are missing for a shipment and prepare a follow-up to the forwarder.",
            "تحقّق من الوثائق الناقصة لشحنة وحضّر تذكيرًا لوكيل العبور.",
        ),
        "keywords": [
            "pièces manquantes", "documents manquants", "manquant", "relance", "relancer", "rappel", "pièces",
            "missing documents", "missing", "follow up", "follow-up", "reminder", "chase",
            "وثائق ناقصة", "ناقصة", "تذكير", "متابعة", "وثائق",
        ],
        "questions": [
            {
                "id": "required_documents",
                "type": "multi",
                "required": True,
                "default": ["commercial_invoice", "packing_list", "certificate_of_origin", "bill_of_lading"],
                "label": L("Quelles pièces attendez-vous pour chaque expédition ?", "Which documents do you expect for each shipment?", "ما الوثائق التي تنتظرها لكل شحنة؟"),
                "hint": L("Liste interne à votre entreprise : elle ne remplace pas les exigences officielles du pays de destination.", "Your internal list: it does not replace the destination country’s official requirements.", "قائمتك الداخلية: لا تعوّض المتطلبات الرسمية لبلد الوجهة."),
                "options": [{"value": key, "label": doc["label"]} for key, doc in EXPORT_DOCUMENTS.items()],
            },
            {
                "id": "recipient",
                "type": "choice",
                "required": True,
                "default": "forwarder",
                "label": L("À qui s’adresse la relance ?", "Who is the follow-up for?", "إلى من يُوجَّه التذكير؟"),
                "options": [
                    {"value": "customer", "label": L("Client", "Customer", "العميل")},
                    {"value": "supplier", "label": L("Fournisseur", "Supplier", "المزوّد")},
                    {"value": "forwarder", "label": L("Transitaire", "Freight forwarder", "وكيل العبور")},
                ],
            },
            _language_question(),
            _signature_question(),
        ],
    },
    "legal_intake_triage": {
        "sector": "law_firm",
        "title": L(
            "Trier et résumer une demande entrante",
            "Triage and summarize an incoming request",
            "فرز طلب وارد وتلخيصه",
        ),
        "description": L(
            "Suggère une catégorie, signale les dates et l’urgence, résume les faits et prépare un accusé de réception neutre. Aucune analyse ni conclusion juridique.",
            "Suggests a category, flags dates and urgency, summarizes the facts and drafts a neutral acknowledgement. No legal analysis or conclusion.",
            "يقترح تصنيفًا ويرصد التواريخ والاستعجال ويلخّص الوقائع ويُعدّ إشعار استلام محايدًا. دون أي تحليل أو استنتاج قانوني.",
        ),
        "example": L(
            "Quand un client écrit, trie sa demande, résume-la et prépare un accusé de réception.",
            "When a client writes, triage the request, summarize it and prepare an acknowledgement.",
            "عندما يكتب عميل، افرز طلبه ولخّصه وحضّر إشعار استلام.",
        ),
        "keywords": [
            "trier", "tri", "résumer", "résumé", "accusé de réception", "demande client", "courrier",
            "triage", "sort", "summarize", "summary", "acknowledgement", "intake",
            "فرز", "تلخيص", "ملخص", "إشعار استلام",
        ],
        "questions": [
            {
                "id": "categories",
                "type": "multi",
                "required": True,
                "default": list(LEGAL_CATEGORIES.keys()),
                "label": L("Catégories utilisées par le cabinet", "Categories used by the firm", "التصنيفات المعتمدة في المكتب"),
                "options": [{"value": key, "label": cat["label"]} for key, cat in LEGAL_CATEGORIES.items()],
            },
            _language_question(),
            _signature_question(),
        ],
    },
}

# Requests mentioning these actions are refused: the product does not do them, even with approval.
UNSUPPORTED_ACTIONS: dict[str, list[str]] = {
    "payments": ["paiement", "payer", "virement", "transfert d'argent", "payment", "pay ", "wire transfer", "دفع", "تحويل مالي"],
    "legal_opinion": ["avis juridique", "conclusion juridique", "conseil juridique", "plaider", "legal advice", "legal opinion", "استشارة قانونية", "رأي قانوني"],
    "signature": ["signer", "signature électronique", "sign the contract", "e-sign", "توقيع العقد"],
}

TRIGGER_MODES = ("on_demand", "scheduled", "event")
SCHEDULE_FREQUENCIES = ("daily", "weekdays", "weekly")
EVENT_SOURCES = {"new_email": "email"}


def localized_sector(key: str, lang: str) -> dict:
    sector = SECTORS[key]
    data = {"id": key, "status": sector["status"], "label": pick(sector["label"], lang)}
    if "note" in sector:
        data["note"] = pick(sector["note"], lang)
    data["templates"] = [localized_template_summary(tid, lang) for tid, tpl in TEMPLATES.items() if tpl["sector"] == key]
    return data


def localized_template_summary(template_id: str, lang: str) -> dict:
    tpl = TEMPLATES[template_id]
    return {
        "id": template_id,
        "sector": tpl["sector"],
        "title": pick(tpl["title"], lang),
        "description": pick(tpl["description"], lang),
        "example": pick(tpl["example"], lang),
    }


def localized_questions(template_id: str, lang: str) -> list[dict]:
    result = []
    for question in TEMPLATES[template_id]["questions"]:
        item = {
            "id": question["id"],
            "type": question["type"],
            "required": question["required"],
            "label": pick(question["label"], lang),
        }
        if "default" in question:
            item["default"] = question["default"]
        if "hint" in question:
            item["hint"] = pick(question["hint"], lang)
        if "show_if" in question:
            item["show_if"] = question["show_if"]
        if "max_length" in question:
            item["max_length"] = question["max_length"]
        if "options" in question:
            item["options"] = [{"value": o["value"], "label": pick(o["label"], lang)} for o in question["options"]]
        result.append(item)
    return result
