import pytest

from app.automation.catalog import LANGS, SECTORS, TEMPLATES, STEP_LABELS, FIELD_LABELS
from app.automation.engine import (
    AnswerError,
    build_proposal,
    default_answers,
    match_request,
    missing_integrations,
    run_template,
    validate_answers,
    validate_trigger,
)

# Clearly fictitious sample data (reserved example.com domain, placeholder company).
QUOTE_REQUEST = """Bonjour,
Société Exemple Import souhaite recevoir un devis pour 500 kg de dattes Deglet Nour
et 200 cartons d'huile d'olive, livraison CIF Marseille, à destination de France.
Merci de répondre avant le 15/03/2027.
Contact : achats@example.com"""

ORDER = """Bon de commande n° PO-2027-014
Société Exemple Trading
1 000 kg de dattes, 40 cartons de harissa. Total 12 500 EUR. Incoterm FOB Rades.
Paiement à 30 jours fin de mois. Livraison souhaitée le 20/04/2027."""


def test_catalog_is_fully_translated():
    def check(labels):
        assert set(labels) == set(LANGS) and all(value.strip() for value in labels.values())
    for sector in SECTORS.values():
        check(sector["label"])
    for template in TEMPLATES.values():
        check(template["title"]); check(template["description"]); check(template["example"])
        for question in template["questions"]:
            check(question["label"])
            for option in question.get("options", []):
                check(option["label"])
    for labels in list(STEP_LABELS.values()) + list(FIELD_LABELS.values()):
        check(labels)


def test_only_exporters_have_the_three_launch_templates():
    exporter = [tid for tid, t in TEMPLATES.items() if t["sector"] == "exporter"]
    assert sorted(exporter) == ["missing_documents", "order_extraction", "quote_reply"]
    assert SECTORS["exporter"]["status"] == "available"
    assert SECTORS["agency"]["status"] == "coming_soon"


@pytest.mark.parametrize("text,expected", [
    ("Quand je reçois une demande de devis, prépare une réponse et mets à jour mon suivi.", "quote_reply"),
    ("When an order arrives, extract the PO number and quantities into my spreadsheet", "order_extraction"),
    ("Repère les pièces manquantes de l'expédition et prépare une relance", "missing_documents"),
    ("عندما أتلقى طلب عرض سعر حضّر ردًّا", "quote_reply"),
])
def test_match_supported_requests(text, expected):
    result = match_request(text, "exporter")
    assert result["status"] == "matched"
    assert result["template_id"] == expected


def test_match_reports_out_of_scope_instead_of_pretending():
    assert match_request("Publie automatiquement des vidéos sur les réseaux sociaux", "exporter") == {"status": "out_of_scope", "reason": "no_template"}
    assert match_request("Fais le virement au fournisseur chaque lundi", "exporter")["reason"] == "payments"
    assert match_request("Donne un avis juridique sur ce contrat", "law_firm")["reason"] == "legal_opinion"
    assert match_request("Fais les virements à mes fournisseurs chaque fin de mois", "exporter")["reason"] == "payments"
    assert match_request("court", "exporter")["status"] == "too_short"
    assert match_request("Prépare un devis pour chaque demande", "agency")["status"] == "sector_unavailable"
    # A lawyer cannot use exporter templates.
    assert match_request("Prépare un devis pour chaque demande", "law_firm")["status"] == "out_of_scope"


def test_validate_answers_defaults_and_errors():
    assert validate_answers("quote_reply", default_answers("quote_reply"), set())["pricing"] == "manual"
    with pytest.raises(AnswerError) as error:
        validate_answers("quote_reply", {**default_answers("quote_reply"), "fields": []}, set())
    assert error.value.question_id == "fields"
    with pytest.raises(AnswerError):
        validate_answers("quote_reply", {**default_answers("quote_reply"), "tracker": "dropbox"}, set())
    with pytest.raises(AnswerError):  # reference document must belong to the user
        validate_answers("quote_reply", {**default_answers("quote_reply"), "pricing": "reference_document", "reference_document": "other"}, {"mine"})
    # Hidden questions are dropped.
    cleaned = validate_answers("quote_reply", {**default_answers("quote_reply"), "reference_document": "mine"}, {"mine"})
    assert "reference_document" not in cleaned


def test_proposal_lists_approvals_and_connections():
    proposal = build_proposal("quote_reply", default_answers("quote_reply"), "fr")
    kinds = [step["kind"] for step in proposal["steps"]]
    assert kinds.count("approval") == 2
    assert {c["id"] for c in proposal["connections"]} == {"email", "spreadsheet"}
    assert all(c["status"] == "not_available" for c in proposal["connections"])
    assert proposal["forbidden"]


def test_quote_run_extracts_and_never_invents_prices():
    output = run_template("quote_reply", default_answers("quote_reply"), QUOTE_REQUEST, "fr")
    values = {f["key"]: f["value"] for f in output["fields"]}
    assert values["contact_email"] == "achats@example.com"
    assert values["incoterm"].startswith("CIF")
    assert values["deadline"] == "15/03/2027"
    assert values["company"] == "Exemple Import"
    assert any("dattes" in line for line in values["products"])
    assert "[À COMPLÉTER PAR VOS SOINS]" in output["draft"]["body"]
    assert "prices_not_filled" in output["warnings"]
    assert [a["type"] for a in output["proposed_actions"]] == ["send_email", "update_record"]
    assert all(a["requires_approval"] for a in output["proposed_actions"])


def test_quote_run_flags_missing_information():
    output = run_template("quote_reply", default_answers("quote_reply"), "Bonjour, pouvez-vous m'envoyer un devis ?", "en")
    assert output["missing"]
    assert "recipient_unknown" in output["warnings"]
    assert all(f["needs_review"] for f in output["fields"] if f["value"] is None)


def test_order_extraction_builds_record():
    output = run_template("order_extraction", {**default_answers("order_extraction"), "on_missing": "ask_customer"}, ORDER, "fr")
    values = {f["key"]: f["value"] for f in output["fields"]}
    assert values["order_number"] == "PO-2027-014"
    assert "12 500 EUR" in values["amounts"]
    assert values["incoterm"] == "FOB Rades"
    assert "30 jours" in values["payment_terms"]
    assert output["record"]


def test_missing_documents_detection_and_followup():
    text = "Ci-joint la facture commerciale et la packing list pour la commande PO-77. Contact: transit@example.com"
    output = run_template("missing_documents", default_answers("missing_documents"), text, "fr")
    assert "Facture commerciale" in output["documents"]["present"]
    assert "Certificat d’origine" in output["documents"]["missing"]
    assert "Connaissement (B/L)" in output["draft"]["body"]
    assert output["proposed_actions"][0]["payload"]["to"] == "transit@example.com"


def test_legal_triage_never_concludes():
    text = "Mon employeur m'a notifié un licenciement le 02/02/2027. C'est urgent, l'audience est bientôt."
    output = run_template("legal_intake_triage", default_answers("legal_intake_triage"), text, "fr")
    assert output["category"] == "Droit du travail"
    assert "legal_no_conclusion" in output["warnings"]
    assert "urgent_review" in output["warnings"]
    assert "ne constitue ni un avis juridique" in output["draft"]["body"]


def test_triggers_and_integrations():
    assert validate_trigger("on_demand", None, None) == {"mode": "on_demand"}
    assert validate_trigger("scheduled", {"frequency": "daily", "time": "08:30"}, None)["schedule"]["time"] == "08:30"
    with pytest.raises(AnswerError):
        validate_trigger("scheduled", {"frequency": "daily", "time": "25:00"}, None)
    with pytest.raises(AnswerError):
        validate_trigger("scheduled", {"frequency": "weekly", "time": "08:00"}, None)
    with pytest.raises(AnswerError):
        validate_trigger("event", None, "new_sms")
    assert missing_integrations("on_demand") == []
    assert missing_integrations("scheduled") == ["email"]
    assert missing_integrations("event", "new_email") == ["email"]
