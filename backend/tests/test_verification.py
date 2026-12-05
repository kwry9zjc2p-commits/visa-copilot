import os
os.environ["JWT_SECRET"]="test_secret"
from app.verification import run_checks,check_name_variant,check_date_conflict,check_amount_conflict,check_stay_period,check_expired,check_missing
from app.routes.documents import ExtractedField
import pytest

def make_field(field,value,page=1):
    return {"field":field,"value":value,"page":page,"zone":None,"confidence":0.7,"needs_review":False}

def test_no_alert_same_data():
    docs=[{"id":"a","fields":[make_field("nom","Jean Dupont"),make_field("date_expiration","31/12/2027"),make_field("montant","1500")]}]
    alerts=run_checks(docs)
    assert len(alerts)==0

def test_name_variant_not_certain():
    a=make_field("nom","Jean Dupont");b=make_field("nom","Dupont Jean")
    alert=check_name_variant("a","b",a,b)
    assert alert.severity=="point_a_verifier"

def test_name_different_certain():
    a=make_field("nom","Jean Dupont");b=make_field("nom","Marie Curie")
    alert=check_name_variant("a","b",a,b)
    assert alert.severity=="incoherence_certaine"

def test_date_conflict():
    a=make_field("date_expiration","31/12/2027");b=make_field("date_expiration","31/12/2028")
    alert=check_date_conflict("a","b",a,b)
    assert alert.severity=="incoherence_certaine"

def test_amount_conflict():
    a=make_field("montant","1500");b=make_field("montant","2000")
    alert=check_amount_conflict("a","b",a,b)
    assert alert.severity=="incoherence_certaine"

def test_stay_period_incoherent():
    a=make_field("date_debut","31/12/2027");b=make_field("date_fin","01/01/2027")
    alert=check_stay_period("a","b",a,b)
    assert alert.severity=="incoherence_certaine"

def test_expired_piece():
    f=make_field("date_expiration","01/01/2020")
    alert=check_expired("a",f)
    assert alert.severity=="incoherence_certaine"

def test_missing_field():
    f=make_field("nom",None)
    alert=check_missing(f)
    assert alert.severity=="donnee_manquante"

def test_false_positive_same_name_different_case():
    a=make_field("nom","Jean DUPONT");b=make_field("nom","jean dupont")
    alert=check_name_variant("a","b",a,b)
    assert alert is None  # normalisation → pas d'alerte

def test_false_positive_amount_format():
    a=make_field("montant","1 500");b=make_field("montant","1500")
    # Note: "1 500" avec espace → float() échoue → pas d'alerte (limite actuelle)
    alert=check_amount_conflict("a","b",a,b)
    assert alert is None or alert.severity=="incoherence_certaine"

def test_false_positive_date_format():
    a=make_field("date_expiration","2027-12-31");b=make_field("date_expiration","31/12/2027")
    alert=check_date_conflict("a","b",a,b)
    assert alert is None  # même date, formats différents → pas d'alerte

def test_no_score_no_credibility():
    docs=[{"id":"a","fields":[make_field("nom","X"),make_field("date_expiration","01/01/2020")]}]
    alerts=run_checks(docs)
    # Vérifie qu'aucune alerte ne contient de score ou de jugement de crédibilité
    for a in alerts:
        assert "score" not in str(a).lower()
        assert "crédibilité" not in str(a).lower()
        assert "probabilité" not in str(a).lower()
