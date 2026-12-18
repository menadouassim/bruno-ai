from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import api.ask as ask_module
from api.main import app

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(
    not (ROOT / "data" / "prepared" / "devis_2026.json").exists(),
    reason="data/prepared not generated in this environment (run the pipeline scripts first)",
)

client = TestClient(app)


def test_openapi_schema_loads():
    response = client.get("/openapi.json")
    assert response.status_code == 200
    assert "/devis/{devis_id}" in response.json()["paths"]


def test_get_devis_returns_json():
    response = client.get("/devis/D2026-001")
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == "D2026-001"
    assert body["data"]["client"] == "Mme Pasquier"


def test_get_unknown_devis_returns_json_error_not_crash():
    response = client.get("/devis/does-not-exist")
    assert response.status_code == 404
    assert "erreur" in response.json()


def test_list_devis_includes_both_source_schemas():
    """devis_2026.json (amount_cents/vat_rate_pct/status) and anciens_devis.json
    (total_ttc_centimes/taux_tva_pct, no status) must both show a real amount
    and taux_tva_pct -- not silently blank just because the field name differs."""
    response = client.get("/devis")
    assert response.status_code == 200
    body = response.json()
    by_id = {d["id"]: d for d in body["devis"]}
    assert body["total"] == len(body["devis"]) > 0
    assert by_id["D2026-001"]["montant_cents"] == 792000
    assert by_id["D2026-001"]["taux_tva_pct"] == 5.5
    old_devis = next(d for d in body["devis"] if d["id"].startswith("D2026-09"))
    assert old_devis["montant_cents"] is not None
    assert old_devis["taux_tva_pct"] is not None


def test_devis_graph_exposes_links_with_sources():
    response = client.get("/devis/D2026-001/graph")
    assert response.status_code == 200
    liens = response.json()["liens"]
    assert len(liens) > 0
    for lien in liens:
        assert lien["source"]
        assert lien["confiance"] in ("certain", "a_verifier")


def test_devis_graph_expands_product_to_its_tva_rule():
    """A devis's own edges never include SOUMIS_A_LA_REGLE -- that edge is
    one hop further out, from the product to its rule. Without expanding it
    here, this route can show *which product* a devis contains but never
    *why* a given TVA rate applies, which is the whole point of the route."""
    response = client.get("/devis/D2026-001/graph")
    liens = response.json()["liens"]
    regle_liens = [l for l in liens if l["relation"] == "SOUMIS_A_LA_REGLE"]
    assert len(regle_liens) > 0
    for lien in regle_liens:
        assert lien["element_lie"]["type"] == "RegleTva"
        assert lien["confiance"] == "certain"
        assert lien["via"]["type"] == "ProduitCatalogue"


def test_prix_simulation_with_real_reference():
    response = client.post("/prix", json={"lignes": [{"reference": "KL-FEN-ALU-01", "quantite": 2}]})
    assert response.status_code == 200
    body = response.json()
    assert body["lignes"][0]["quantite"] == 2
    assert body["total_ht"] > 0
    assert body["validation_humaine_requise"] is True


def test_prix_with_unknown_reference_flags_it_not_crash():
    response = client.post("/prix", json={"lignes": [{"reference": "NOPE-404", "quantite": 1}]})
    assert response.status_code == 200
    assert "NOPE-404" in response.json()["references_inconnues"]


def test_prix_with_empty_lines_is_a_json_error():
    response = client.post("/prix", json={"lignes": []})
    assert response.status_code == 400
    assert "erreur" in response.json()


def test_factures_list_warns_when_groq_output_missing():
    response = client.get("/factures")
    assert response.status_code == 200
    body = response.json()
    if not (ROOT / "data" / "prepared" / "factures_fournisseurs.json").exists():
        assert "avertissement" in body


def test_factures_list_links_each_to_its_client_honestly():
    """A facture is only ever a_verifier-linkable to a client (name-matched
    in the accounting label), never to a specific devis -- this route must
    not imply a connection the data doesn't support, and must surface real
    amounts/labels, not just a bare id (the gap that originally made
    invoices invisible in the admin dashboard)."""
    response = client.get("/factures")
    body = response.json()
    assert body["total"] > 0
    comptabilite_sourced = [f for f in body["factures"] if f["montant_cents"] is not None]
    assert comptabilite_sourced
    for facture in comptabilite_sourced:
        assert facture["label"]
        assert facture["piece_ref"]
        if facture["client"] is not None:
            assert facture["client"]["confiance"] == "a_verifier"


def test_factures_list_resolves_supplier_schema_fields_too():
    """factures_fournisseurs.json (pipeline/extraction/groq_invoice_ocr.py's
    output) is absent in this environment, so the real /factures route can't
    be exercised end-to-end against it here -- this tests the field
    resolution directly against the real supplier schema's actual field
    names (numero_facture/date_facture/total_ttc_centimes, confirmed by
    reading groq_invoice_ocr.py itself), so a supplier invoice's date/montant
    don't silently come back None just because the field name differs from
    the comptabilite.json schema this route was originally written for."""
    from api.main import _first_present

    supplier_shaped = {
        "numero_facture": "FF-2026-042",
        "date_facture": "2026-05-01",
        "total_ttc_centimes": 0,  # a real (if unusual) amount -- must not be treated as missing
        "fournisseur": "Point P",
    }
    assert _first_present(supplier_shaped, "piece_ref", "numero_facture") == "FF-2026-042"
    assert _first_present(supplier_shaped, "date_ecriture", "date_facture") == "2026-05-01"
    assert _first_present(supplier_shaped, "credit_centimes", "total_ttc_centimes") == 0


def test_valider_pre_devis_rejects_bad_decision_as_json_error():
    response = client.post("/pre-devis/valider", json={"devis_id": "D2026-001", "decision": "sign"})
    assert response.status_code == 400
    assert "erreur" in response.json()


def test_valider_pre_devis_happy_path():
    response = client.post(
        "/pre-devis/valider",
        json={"devis_id": "D2026-001", "decision": "valide", "commentaire": "ok pour moi"},
    )
    assert response.status_code == 200
    assert response.json()["decision"] == "valide"


def test_ask_with_no_known_entity_is_honest_without_calling_llm(monkeypatch):
    """A genuinely unrelated question must still reach the honest
    NO_ENTITY_MESSAGE without ever calling the answer-generation LLM
    (_call_groq) -- that invariant holds. It DOES now legitimately reach the
    aggregate-classification LLM as a last-resort check (see
    _match_aggregate_query_via_llm) since no fast pattern or entity matched
    either -- mocked here to return "aucune" so this stays a fast,
    deterministic test instead of a real (and, confirmed live, sometimes
    slow/retried) network call."""
    def boom(*_args, **_kwargs):
        raise AssertionError("the answer-generation LLM must never be called here")
    monkeypatch.setattr(ask_module, "_call_groq", boom)
    monkeypatch.setattr(ask_module, "_call_groq_classify", lambda question, prompt: "aucune")
    response = client.post("/ask", json={"question": "Quelle est la météo à Paris demain ?"})
    assert response.status_code == 200
    body = response.json()
    assert body["faits_utilises"] == []
    assert "Aucune entité connue" in body["reponse"]


def test_ask_with_empty_question_is_a_json_error():
    response = client.post("/ask", json={"question": "   "})
    assert response.status_code == 400
    assert "erreur" in response.json()


def test_ask_aggregate_question_never_calls_llm(monkeypatch):
    """A whole-dataset question ('which client paid the most') names no
    entity at all -- it must be answered by real arithmetic over the graph,
    never Groq. Breaking _call_groq here proves no LLM call happens."""
    def boom(*_args, **_kwargs):
        raise AssertionError("aggregate questions must never call Groq")
    monkeypatch.setattr(ask_module, "_call_groq", boom)
    response = client.post("/ask", json={"question": "Quel client a payé le plus ?"})
    assert response.status_code == 200
    body = response.json()
    assert body["faits_utilises"]
    assert "payé le plus" in body["reponse"] or "total facturé" in body["reponse"]


def test_ask_aggregate_devis_signes_is_honest_about_unknown_status(monkeypatch):
    def boom(*_args, **_kwargs):
        raise AssertionError("aggregate questions must never call Groq")
    monkeypatch.setattr(ask_module, "_call_groq", boom)
    response = client.post("/ask", json={"question": "Combien de devis sont signés ?"})
    assert response.status_code == 200
    reponse = response.json()["reponse"]
    assert "signés" in reponse
    assert "inconnu" in reponse  # must not pretend every devis has a known status


def test_ask_biggest_invoice_is_distinct_from_biggest_devis_and_total_revenue(monkeypatch):
    """A devis is a quote (maybe never paid); the total-revenue handler sums
    every invoice; this one reports the single largest invoice -- all three
    must stay genuinely distinct, not silently answer the same question."""
    def boom(*_args, **_kwargs):
        raise AssertionError("aggregate questions must never call Groq")
    monkeypatch.setattr(ask_module, "_call_groq", boom)
    response = client.post("/ask", json={"question": "Quelle est la facture la plus importante ?"})
    assert response.status_code == 200
    body = response.json()
    assert "facture" in body["reponse"].lower()
    assert body["faits_utilises"]
    assert body["faits_utilises"][0]["confiance"] == "certain"


def test_ask_aggregate_in_english_routes_via_llm_classifier(monkeypatch):
    """The real bug report: 'biggest invoice' in English, with no fast
    pattern and no entity, must still resolve via the LLM classifier
    (AGGREGATE_CLASSIFIER_PROMPT explicitly handles non-French input).
    Mocked, not a live call -- a live Groq classification call turned out
    to be genuinely non-deterministic for this exact question (same input,
    different output on separate real calls, before temperature=0 was
    pinned) -- a test that can fail from model randomness doesn't belong in
    the automated suite; live behavior is verified manually instead."""
    monkeypatch.setattr(ask_module, "_call_groq_classify", lambda question, prompt: "facture_plus_grosse")
    response = client.post("/ask", json={"question": "biggest invoice"})
    assert response.status_code == 200
    body = response.json()
    assert "facture" in body["reponse"].lower()
    assert body["faits_utilises"]


def test_ask_paraphrased_aggregate_uses_llm_only_to_route_not_to_answer(monkeypatch):
    """A paraphrase the fixed AGGREGATE_PATTERNS don't cover ('client le plus
    rentable' instead of 'qui paie le plus') must still reach the real
    Python handler via the LLM classifier -- and the number must come from
    that handler, never from the classification model itself. Breaking
    _call_groq (the answer-generation call) proves it's never invoked for
    this path; the classifier is stubbed to return a fixed label."""
    def boom(*_args, **_kwargs):
        raise AssertionError("the generation LLM must never be called for an aggregate route")
    monkeypatch.setattr(ask_module, "_call_groq", boom)
    monkeypatch.setattr(ask_module, "_call_groq_classify", lambda question, prompt: "nombre_clients")
    response = client.post("/ask", json={"question": "On a combien de clients dans notre portefeuille ?"})
    assert response.status_code == 200
    body = response.json()
    assert "12 clients" in body["reponse"] or "clients connus" in body["reponse"]
    assert body["faits_utilises"]


def test_ask_classifier_returning_aucune_is_honest_not_a_crash(monkeypatch):
    monkeypatch.setattr(ask_module, "_call_groq_classify", lambda question, prompt: "aucune")
    response = client.post("/ask", json={"question": "Quelle est la météo à Paris demain ?"})
    assert response.status_code == 200
    body = response.json()
    assert body["faits_utilises"] == []
    assert "Aucune entité connue" in body["reponse"]


def test_ask_classifier_network_failure_falls_through_cleanly(monkeypatch):
    def boom(*_args, **_kwargs):
        raise RuntimeError("Groq indisponible")
    monkeypatch.setattr(ask_module, "_call_groq_classify", boom)
    response = client.post("/ask", json={"question": "Quelle est la météo à Paris demain ?"})
    assert response.status_code == 200
    assert "Aucune entité connue" in response.json()["reponse"]


def test_ask_with_known_client_grounds_answer_in_sourced_facts(monkeypatch):
    monkeypatch.setattr(ask_module, "_call_groq", lambda question, faits: "Réponse factice citant [1].")
    response = client.post("/ask", json={"question": "Que sait-on sur Mme Pasquier ?"})
    assert response.status_code == 200
    body = response.json()
    assert body["reponse"] == "Réponse factice citant [1]."
    assert len(body["faits_utilises"]) > 0
    for fait in body["faits_utilises"]:
        assert fait["confiance"] in ("certain", "a_verifier")
        assert fait["source"]


def test_ask_llm_failure_is_a_json_error_not_a_crash(monkeypatch):
    def _boom(question, faits):
        raise RuntimeError("Groq returned HTTP 503: service indisponible")

    monkeypatch.setattr(ask_module, "_call_groq", _boom)
    response = client.post("/ask", json={"question": "Que sait-on sur Mme Pasquier ?"})
    assert response.status_code == 502
    assert "erreur" in response.json()
