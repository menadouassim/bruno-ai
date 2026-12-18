from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import api.ask as ask_module
import api.main as main_module
from api.client_links import ACCEPTATIONS_PATH
from api.field_visits import FIELD_VISITS_PATH
from api.leads import LEADS_PATH
from api.main import app

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(
    not (ROOT / "data" / "prepared" / "devis_2026.json").exists(),
    reason="data/prepared not generated in this environment (run the pipeline scripts first)",
)

client = TestClient(app)


@pytest.fixture(autouse=True)
def _clean_acceptations_state():
    """Every /client/.../accepter test writes real (gitignored) state to
    disk -- never leave that lying around for a later test run or a human
    opening the dashboard fresh to be confused by.

    Also isolates the START of the test, not just its end: this file holds
    genuine application data once the real app has been used for real (a
    real acceptance, not a fixture) -- a test must never assume it starts
    from an empty file just because no test has touched it yet this run.
    Real pre-existing data is captured in `before` and restored after,
    never discarded."""
    before = ACCEPTATIONS_PATH.read_text() if ACCEPTATIONS_PATH.exists() else None
    ACCEPTATIONS_PATH.unlink(missing_ok=True)
    yield
    if before is None:
        ACCEPTATIONS_PATH.unlink(missing_ok=True)
    else:
        ACCEPTATIONS_PATH.write_text(before)


@pytest.fixture(autouse=True)
def _clean_leads_state():
    """Same reason as _clean_acceptations_state above, start-of-test
    isolation included: every /leads test writes real state to a
    gitignored file that must not leak between test runs or into what a
    human sees when opening the dashboard -- and must not assume it starts
    empty just because no *test* has run yet, since a real lead (e.g. a
    real person using the real form) is exactly as real as any other
    pre-existing data and must never be silently lost by a test run."""
    before = LEADS_PATH.read_text() if LEADS_PATH.exists() else None
    LEADS_PATH.unlink(missing_ok=True)
    yield
    if before is None:
        LEADS_PATH.unlink(missing_ok=True)
    else:
        LEADS_PATH.write_text(before)


@pytest.fixture(autouse=True)
def _clean_field_visits_state():
    """Same reason as the fixtures above, plus one more: unlike leads,
    a field visit genuinely feeds build_graph() (see api/graph.py), and
    /field-visits invalidates the process-wide cached graph on success --
    so a test that creates one must also force a fresh rebuild afterward,
    or a later test reading _get_graph() through the API would see a
    graph built while this test's now-deleted visit still existed. Also
    isolates the START of the test, same reasoning as the other two
    fixtures: real pre-existing data is captured and restored, never
    discarded just because a test happens to run."""
    before = FIELD_VISITS_PATH.read_text() if FIELD_VISITS_PATH.exists() else None
    FIELD_VISITS_PATH.unlink(missing_ok=True)
    main_module._state["graph"] = None  # deleted the file above; don't serve a stale cached graph
    yield
    if before is None:
        FIELD_VISITS_PATH.unlink(missing_ok=True)
    else:
        FIELD_VISITS_PATH.write_text(before)
    main_module._state["graph"] = None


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


def _client_token_for(devis_id):
    response = client.get(f"/devis/{devis_id}")
    return response.json()["client_link_token"]


def test_devis_responses_expose_a_stable_client_link_token():
    response = client.get("/devis/D2026-001")
    token_a = response.json()["client_link_token"]
    token_b = client.get("/devis/D2026-001").json()["client_link_token"]
    assert token_a == token_b  # deterministic across calls, not stored/random
    assert len(token_a) == 16
    # Same id shown in the admin list view too, for Bruno to copy from there.
    list_body = client.get("/devis").json()
    listed = next(d for d in list_body["devis"] if d["id"] == "D2026-001")
    assert listed["client_link_token"] == token_a


def test_client_devis_view_only_exposes_safe_fields():
    """The client-facing route must never leak internal commercial-tracking
    fields (client_key, raw_status, follow_up, note, issues, source_file) --
    an allowlist, not a blocklist, so a new internal field added later is
    excluded by default."""
    token = _client_token_for("D2026-001")
    response = client.get(f"/client/devis/{token}")
    assert response.status_code == 200
    body = response.json()
    assert body["devis_id"] == "D2026-001"
    leaked_fields = {"client_key", "raw_status", "follow_up", "note", "issues", "source_file", "raw_id"}
    assert leaked_fields.isdisjoint(body["data"].keys())
    assert body["data"]["amount_cents"] == 792000
    assert any(l["relation"] == "SOUMIS_A_LA_REGLE" for l in body["liens"])  # the "why", same as admin
    assert body["deja_accepte"] is False
    assert body["accepte_le"] is None


def test_client_devis_view_with_bad_token_is_a_generic_404():
    response = client.get("/client/devis/0000000000000000")
    assert response.status_code == 404
    assert response.json()["erreur"] == "Lien invalide ou introuvable"


def test_client_devis_accept_is_idempotent():
    token = _client_token_for("D2026-001")
    first = client.post(f"/client/devis/{token}/accepter")
    assert first.status_code == 200
    horodatage = first.json()["accepte_le"]

    second = client.post(f"/client/devis/{token}/accepter")
    assert second.json()["accepte_le"] == horodatage  # not overwritten

    view = client.get(f"/client/devis/{token}").json()
    assert view["deja_accepte"] is True
    assert view["accepte_le"] == horodatage


def test_client_devis_accept_with_bad_token_is_a_generic_404():
    response = client.post("/client/devis/0000000000000000/accepter")
    assert response.status_code == 404


def test_admin_stats_numbers_match_independently_known_values():
    """These exact numbers were independently re-derived and reviewed
    several times earlier for the /ask aggregate-query feature -- this
    route must report the same real values, not a different computation
    that happens to look plausible."""
    response = client.get("/admin/stats")
    assert response.status_code == 200
    body = response.json()
    assert body["nombre_clients"] == 12
    assert body["devis_signes"] == 21
    assert body["devis_plus_cher"]["id"] == "DV31"
    assert body["facture_plus_grosse"]["piece_ref"] == "F2026-090"
    assert body["client_paie_plus"]["confiance"] == "a_verifier"


def test_admin_pipeline_accounts_for_every_devis_exactly_once():
    """Every real Devis node (99, after the graph's own id-collision
    dedup -- devis_2026.json documents 3 internal duplicate quote_ids plus
    1 cross-dataset collision with anciens_devis.json, a pre-existing known
    data quirk, not something this route introduces) must appear in exactly
    one column -- never dropped, never double-counted."""
    response = client.get("/admin/pipeline")
    assert response.status_code == 200
    colonnes = response.json()["colonnes"]
    all_ids = [d["id"] for col in colonnes for d in col["devis"]]
    assert len(all_ids) == len(set(all_ids))  # no devis counted twice
    assert len(all_ids) == 99
    assert not any(c["statut"] == "autre" for c in colonnes)  # no unrecognized status today


def test_admin_pipeline_client_signals_are_client_level_not_devis_level():
    """Mme Pasquier's D2026-001 devis doesn't itself have a Facture edge
    (only her Client node does) -- confirms the signal genuinely walks the
    client, not some shortcut that would silently always read false."""
    response = client.get("/admin/pipeline")
    colonnes = response.json()["colonnes"]
    d2026_001 = next(
        d for col in colonnes for d in col["devis"] if d["id"] == "D2026-001"
    )
    assert d2026_001["a_une_facture"] is True  # Mme Pasquier has 11 real invoices


def test_lead_submission_valid_is_stored_and_listed():
    response = client.post("/leads", json={
        "nom": "M. Durand", "ville": "Angers",
        "description": "Je voudrais changer mes fenêtres du salon, elles sont très vieilles.",
        "telephone": "06 12 34 56 78",
    })
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == "LEAD-0001"
    assert body["statut"] == "nouveau"

    admin_view = client.get("/admin/leads").json()
    assert len(admin_view["leads"]) == 1
    assert admin_view["leads"][0]["id"] == "LEAD-0001"


def test_lead_submission_without_any_contact_info_is_rejected():
    """The one public write path in this project -- must reject a request
    with no way to call the prospect back, not silently store it."""
    response = client.post("/leads", json={
        "nom": "M. Sans Contact", "ville": "Nantes",
        "description": "Un projet quelconque assez long pour passer la validation",
    })
    assert response.status_code == 400
    assert "contact" in response.json()["erreur"]
    assert client.get("/admin/leads").json()["leads"] == []  # never stored


def test_lead_submission_with_short_description_is_rejected():
    response = client.post("/leads", json={
        "nom": "M. Court", "ville": "Angers", "description": "oui",
        "email": "test@example.com",
    })
    assert response.status_code == 400
    assert "description" in response.json()["erreur"]


def test_lead_can_be_marked_traite_and_bad_id_is_a_json_404():
    client.post("/leads", json={
        "nom": "Mme Test", "ville": "Angers", "description": "Un vrai projet de fenêtres",
        "email": "mme.test@example.com",
    })
    response = client.post("/admin/leads/LEAD-0001/traiter")
    assert response.status_code == 200
    assert response.json()["statut"] == "traite"

    bad = client.post("/admin/leads/LEAD-9999/traiter")
    assert bad.status_code == 404
    assert "erreur" in bad.json()


def test_field_visit_without_required_fields_is_rejected_and_not_stored():
    response = client.post("/field-visits", json={"dossier": "", "notes_libres": ""})
    assert response.status_code == 400
    assert client.get("/admin/field-visits").json()["visites"] == []


def test_field_visit_merges_into_the_graph_and_triggers_the_real_rule():
    """The actual point of this feature: a submitted visit must flow all
    the way through to the same NoteChantier processing the static source
    file uses -- not just get stored somewhere inert. Mme Pasquier is a
    real, known client; étage 4 + ascenseur false is the exact condition
    build_graph() already checks for the MAJ-CHNT-ACCES-08 rule."""
    response = client.post("/field-visits", json={
        "dossier": "Mme Pasquier",
        "notes_libres": "Accès difficile, pas d'ascenseur, 4e étage.",
        "etage": 4,
        "ascenseur": False,
    })
    assert response.status_code == 200

    # The route invalidates the cached graph on success -- this must be
    # visible through the live API, not just in a fresh build_graph() call.
    pipeline = client.get("/admin/pipeline").json()
    d2026_001 = next(
        d for col in pipeline["colonnes"] for d in col["devis"] if d["id"] == "D2026-001"
    )
    assert d2026_001["a_une_note_visite"] is True


def test_field_visit_without_rule_triggering_fields_still_stores_cleanly():
    """etage/ascenseur/local_commercial/materiau are all optional -- a
    visit with just a dossier and free-text notes must still work, and
    must not falsely trigger a rule it gave no evidence for."""
    response = client.post("/field-visits", json={
        "dossier": "M. Rouxel",
        "notes_libres": "Rien de particulier à signaler, accès facile.",
    })
    assert response.status_code == 200
    body = response.json()
    assert "etage" not in body
    assert "ascenseur" not in body


def test_admin_field_visits_lists_newest_first():
    client.post("/field-visits", json={"dossier": "Client A", "notes_libres": "Premher."})
    client.post("/field-visits", json={"dossier": "Client B", "notes_libres": "Second."})
    visites = client.get("/admin/field-visits").json()["visites"]
    assert len(visites) == 2
    assert visites[0]["dossier"] == "Client B"  # most recent first
