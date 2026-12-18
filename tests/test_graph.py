import json
from pathlib import Path

from api.graph import (
    KnowledgeGraph, build_graph, _link_devis_to_product, _split_description_items,
    _match_client_for_libelle, _match_client_by_tokens, normalize,
)
from api.referential import load_referential

ROOT = Path(__file__).resolve().parents[1]
PREPARED_DIR = ROOT / "data" / "prepared"
REFERENTIAL_PATH = ROOT / "data" / "raw" / "2-Referentiels-Ateliers-Michel.xlsx"


def _produits():
    return load_referential(REFERENTIAL_PATH).produits


def test_normalize_unifies_curly_and_straight_apostrophes():
    """Many phone keyboards/autocorrect default to a curly apostrophe in
    French (e.g. "chiffre d'affaires" with U+2019) -- a pattern or stored
    string written with a plain straight "'" must still match it, or
    anything matched by substring against normalize()'s output (entity
    lookup, aggregate-query patterns) silently fails on real user input."""
    assert normalize("chiffre d\u2019affaires") == normalize("chiffre d'affaires")
    assert normalize("d\u2018accord") == normalize("d'accord")


def test_knowledge_graph_add_node_is_idempotent():
    graph = KnowledgeGraph()
    graph.add_node("a", "Client", {"nom": "A"}, "src.json")
    graph.add_node("a", "Client", {"nom": "ignored, already exists"}, "src.json")
    assert len(graph.nodes) == 1
    assert graph.node("a").data["nom"] == "A"


def test_node_label_picks_the_right_field_per_type_and_falls_back_to_id():
    """Every node must have a human-readable label -- before this, every
    consumer (the /devis/{id}/graph route included) only ever got back a
    bare id/type, with no name, forcing callers to separately fetch and
    re-guess which field is the readable one per type."""
    graph = KnowledgeGraph()
    graph.add_node("client:x", "Client", {"nom": "Mme Pasquier"}, "s.json")
    assert graph.node("client:x").label == "Mme Pasquier"

    graph.add_node("produit:y", "ProduitCatalogue", {"designation": "Fenêtre alu"}, "s.json")
    assert graph.node("produit:y").label == "Fenêtre alu"

    # Facture can come from two different sources with different schemas --
    # must use whichever field is actually present.
    graph.add_node("facture:a", "Facture", {"ecriture_libelle": "Fact Pasquier"}, "s.json")
    assert graph.node("facture:a").label == "Fact Pasquier"
    graph.add_node("facture:b", "Facture", {"fournisseur": "Point P"}, "s.json")
    assert graph.node("facture:b").label == "Point P"

    # Unknown type or missing field: falls back to the node's own id, never
    # crashes and never silently returns an empty label.
    graph.add_node("mystere:z", "TypeInconnu", {}, "s.json")
    assert graph.node("mystere:z").label == "mystere:z"


def test_links_for_returns_edges_from_either_direction():
    graph = KnowledgeGraph()
    graph.add_node("a", "Devis", {}, "src.json")
    graph.add_node("b", "Client", {}, "src.json")
    graph.add_edge("a", "b", "CONCERNE", "certain", "src.json")
    links = graph.links_for("b")
    assert len(links) == 1
    assert links[0]["other_node"].id == "a"


def test_build_graph_against_real_prepared_data():
    if not PREPARED_DIR.exists() or not REFERENTIAL_PATH.exists():
        return  # data not generated in this environment -- not a graph-module failure
    graph = build_graph(PREPARED_DIR, REFERENTIAL_PATH)
    counts = graph.counts()
    assert counts.get("ProduitCatalogue") == 14
    assert counts.get("RegleTva") == 9
    assert counts.get("Fournisseur") >= 1
    assert counts.get("Client") >= 1
    assert len(graph.edges) > 0
    for edge in graph.edges:
        assert edge.confidence in ("certain", "a_verifier")
        assert edge.source_file  # every edge keeps its source file


def test_material_disambiguation_uses_category_not_designation_text():
    """KL-FEN-ALU-01 is categorized "Fenêtres Alu" but its designation never
    says "alu" ("Fenêtre 2 vantaux ouvrant caché KL-AIR") -- disambiguation
    must still resolve an alu window description to it alone, not to its PVC
    or Bois siblings."""
    if not REFERENTIAL_PATH.exists():
        return
    produits = _produits()
    graph = KnowledgeGraph()
    _link_devis_to_product(graph, "devis:test", "Fenêtre alu 1 vantail", produits, "test.json")
    produit_ids = {edge.to_id for edge in graph.edges}
    assert produit_ids == {"produit:KL-FEN-ALU-01"}
    assert graph.edges[0].confidence == "a_verifier"


def test_multi_item_description_splits_and_disambiguates_each_item():
    """A real multi-item devis description (Mme Pasquier, D2026-001) lists
    three distinct items in one string; each must be matched -- and
    disambiguated -- independently, not cross-contaminated by another item's
    material keyword."""
    if not REFERENTIAL_PATH.exists():
        return
    produits = _produits()
    description = "Porte d'entrée alu, Fenêtre alu 1 vantail, Volet battant bois"
    assert _split_description_items(description) == [
        "Porte d'entrée alu", "Fenêtre alu 1 vantail", "Volet battant bois",
    ]
    graph = KnowledgeGraph()
    _link_devis_to_product(graph, "devis:test", description, produits, "test.json")
    produit_ids = {edge.to_id for edge in graph.edges}
    # the door and the window each resolve to exactly one alu product;
    # "Volet battant" has no catalog match (see next test) so contributes none
    assert produit_ids == {"produit:KL-PORTE-ALU-03", "produit:KL-FEN-ALU-01"}
    for edge in graph.edges:
        assert edge.confidence == "a_verifier"
        assert edge.note  # cites the specific item, not the whole description


def test_unmatched_item_stays_unresolved_instead_of_forcing_a_guess():
    """The catalog's only Volets Roulants products are motorised/solar roller
    shutters; a devis asking for a manual "volet battant" (swing shutter) has
    no real match. That's a genuine catalog gap -- it must produce no edge,
    not a wrong guess at one of the roller-shutter products."""
    if not REFERENTIAL_PATH.exists():
        return
    produits = _produits()
    graph = KnowledgeGraph()
    _link_devis_to_product(graph, "devis:test", "Volet battant bois", produits, "test.json")
    assert graph.edges == []


def test_every_catalog_product_links_to_its_rge_tva_rule():
    """Every ProduitCatalogue must reach a RegleTva node: before this, the
    graph built RegleTva nodes but never linked a single product to one, so
    nothing could ever explain *why* a product's TVA rate is what it is. The
    lookup is the same deterministic Uw-threshold function api/pricing.py
    uses for /prix (api.pricing.regle_tva_pour) -- a pure function of the
    product's own data, so it's "certain" like the existing FOURNI_PAR edges,
    not a text guess."""
    if not PREPARED_DIR.exists() or not REFERENTIAL_PATH.exists():
        return
    graph = build_graph(PREPARED_DIR, REFERENTIAL_PATH)
    produits = _produits()
    regle_edges = {
        e.from_id: e for e in graph.edges if e.relation == "SOUMIS_A_LA_REGLE"
    }
    for p in produits:
        assert f"produit:{p.reference}" in regle_edges, f"{p.reference} has no rule edge"
        assert regle_edges[f"produit:{p.reference}"].confidence == "certain"
    # Spot-check one real, known case: KL-FEN-ALU-01 (Uw 1.3, Fenêtres Alu,
    # at the 1.30 RGE threshold, so it still qualifies) must land on
    # RGE-FEN-01 specifically.
    assert regle_edges["produit:KL-FEN-ALU-01"].to_id == "regle:RGE-FEN-01"


def test_match_client_for_libelle_resolves_the_real_invoice_pattern():
    """Accounting entries' own piece_ref ("F2026-001") uses a different
    numbering scheme from devis numbers ("D2026-001") and never matches as a
    substring -- the real signal is the client's name inside the entry's
    label ("Fact Mme Pasquier"). Must resolve to exactly one known client and
    stay unresolved (None) on a genuine conflict or unknown name."""
    client_keys = {"mme pasquier", "m. le goff"}
    assert _match_client_for_libelle("Fact Mme Pasquier", client_keys) == "mme pasquier"
    assert _match_client_for_libelle("Fact M. Le Goff", client_keys) == "m. le goff"
    assert _match_client_for_libelle("Fact Client Inconnu", client_keys) is None


def test_factures_link_to_a_client_against_real_comptabilite_data():
    """Before this fix, every single Facture node (85/85 in the real data)
    was completely isolated -- the old piece_ref-based match never fires on
    this dataset's actual numbering. After the fix, every VE (sales) entry
    must resolve to its client."""
    if not PREPARED_DIR.exists() or not REFERENTIAL_PATH.exists():
        return
    graph = build_graph(PREPARED_DIR, REFERENTIAL_PATH)
    facture_nodes = [n for n in graph.nodes.values() if n.type == "Facture"]
    assert facture_nodes, "expected real Facture nodes to be present"
    connected = {e.from_id for e in graph.edges if e.relation == "CONCERNE_PROBABLEMENT"}
    isolated = [n.id for n in facture_nodes if n.id not in connected]
    assert isolated == [], f"these Facture nodes have no client link: {isolated}"


def test_match_client_by_tokens_handles_a_missing_word():
    """A chantier note's short "dossier" name can omit a word the client's
    real key has (the real client is "sci les tilleuls", the note just says
    "SCI Tilleuls") -- a plain substring check fails here, token-subset
    must not."""
    client_keys = {"sci les tilleuls", "mme pasquier", "m. rouxel"}
    assert _match_client_by_tokens("SCI Tilleuls", client_keys) == "sci les tilleuls"
    assert _match_client_by_tokens("Pasquier", client_keys) == "mme pasquier"
    assert _match_client_by_tokens("Client Inconnu", client_keys) is None


def test_notes_chantier_connect_the_job_level_rge_rules():
    """data/prepared/notes_chantier.json was extracted by the pipeline but
    never loaded by build_graph() at all -- RegleTva nodes for job-level
    conditions (floor/elevator, commercial premises, old-frame removal)
    stayed isolated not because the data didn't exist, but because this
    file was never read. After the fix: the real "Pasquier" note (etage=3,
    ascenseur=false) must trigger MAJ-CHNT-ACCES-08 as "certain" (a direct
    structured-field match, not a guess), and the real "SCI Tilleuls" note
    (local_commercial_au_rez_de_chaussee=true) must trigger
    TVA-NEUF-AGENC-06, also "certain". MAJ-CHNT-CENTRE-09 (hyper-centre/ABF)
    has zero supporting evidence anywhere in these notes and must stay
    isolated -- not force-connected just to close the gap."""
    if not PREPARED_DIR.exists() or not REFERENTIAL_PATH.exists():
        return
    graph = build_graph(PREPARED_DIR, REFERENTIAL_PATH)
    note_chantier_nodes = [n for n in graph.nodes.values() if n.type == "NoteChantier"]
    assert len(note_chantier_nodes) == 4

    acces_edges = [e for e in graph.edges if e.to_id == "regle:MAJ-CHNT-ACCES-08"]
    assert len(acces_edges) == 1
    assert acces_edges[0].from_id == "note_chantier:note_02"
    assert acces_edges[0].confidence == "certain"

    agenc_edges = [e for e in graph.edges if e.to_id == "regle:TVA-NEUF-AGENC-06"]
    assert len(agenc_edges) == 1
    assert agenc_edges[0].from_id == "note_chantier:note_03"
    assert agenc_edges[0].confidence == "certain"

    connected = {e.from_id for e in graph.edges} | {e.to_id for e in graph.edges}
    assert "regle:MAJ-CHNT-CENTRE-09" not in connected


# --- pipeline/extraction/llm_match_devis_products.py wiring ----------------
#
# These tests never call Groq (pytest runs must not need network access);
# they only check how build_graph() loads and uses an already-produced
# llm_devis_matches.json, using small fixture dicts instead of the real
# (much bigger) file. A minimal devis_2026.json is written per test into
# tmp_path -- every other data/prepared/*.json is simply absent there, which
# build_graph() already treats as a normal optional-file case.

def _devis_2026_fixture(tmp_path, quote_id, description):
    (tmp_path / "devis_2026.json").write_text(json.dumps({
        "quotes": [{
            "quote_id": quote_id, "client": "Client Test", "client_key": "client test",
            "description": description, "source_file": "test_devis_2026.json",
        }]
    }), encoding="utf-8")


def test_llm_matches_file_absent_falls_back_to_keyword_matching(tmp_path):
    """No llm_devis_matches.json in prepared_dir: build_graph() must still
    work exactly as before this feature existed -- same optional-file
    pattern as factures_fournisseurs.json."""
    if not REFERENTIAL_PATH.exists():
        return
    _devis_2026_fixture(tmp_path, "D-TEST-1", "Fenêtre alu 1 vantail")
    graph = build_graph(tmp_path, REFERENTIAL_PATH)
    edges = [e for e in graph.edges if e.from_id == "devis:D-TEST-1" and e.relation == "CONTIENT_PROBABLEMENT"]
    assert {e.to_id for e in edges} == {"produit:KL-FEN-ALU-01"}
    assert edges[0].confidence == "a_verifier"


def test_llm_sourced_edge_is_always_a_verifier_never_certain(tmp_path):
    """The whole point of keeping LLM matches a_verifier: a more
    sophisticated source is still a guess, not a confirmed id -- this must
    never be marked "certain" just because an LLM produced it. Also checks
    the LLM match replaces the keyword heuristic for this devis rather than
    adding a second, redundant edge alongside it."""
    if not REFERENTIAL_PATH.exists():
        return
    _devis_2026_fixture(tmp_path, "D-TEST-2", "Baie à galandage alu 1 vantail")
    (tmp_path / "llm_devis_matches.json").write_text(json.dumps({
        "D-TEST-2": {"items": [
            {"item_text": "Baie à galandage alu 1 vantail",
             "produit_reference": "KL-BAIE-GALAND-14",
             "raison": "la désignation catalogue dit explicitement 'galandage'",
             "source_file": "test_llm.json"},
        ]}
    }), encoding="utf-8")
    graph = build_graph(tmp_path, REFERENTIAL_PATH)
    edges = [e for e in graph.edges if e.from_id == "devis:D-TEST-2" and e.relation == "CONTIENT_PROBABLEMENT"]
    assert len(edges) == 1
    assert edges[0].to_id == "produit:KL-BAIE-GALAND-14"
    assert edges[0].confidence == "a_verifier"
    assert edges[0].note.startswith("LLM:")
    assert edges[0].source_file == "test_llm.json"


def test_llm_matches_with_null_reference_produces_no_edge(tmp_path):
    """An item the LLM genuinely couldn't match (e.g. a service line like
    "pose et dépose") must stay unresolved -- no edge -- exactly like the
    keyword matcher's own unmatched-item behavior."""
    if not REFERENTIAL_PATH.exists():
        return
    _devis_2026_fixture(tmp_path, "D-TEST-3", "Pose et dépose")
    (tmp_path / "llm_devis_matches.json").write_text(json.dumps({
        "D-TEST-3": {"items": [
            {"item_text": "Pose et dépose", "produit_reference": None,
             "raison": "prestation, pas un produit du catalogue", "source_file": "test_llm.json"},
        ]}
    }), encoding="utf-8")
    graph = build_graph(tmp_path, REFERENTIAL_PATH)
    assert [e for e in graph.edges if e.from_id == "devis:D-TEST-3" and e.relation == "CONTIENT_PROBABLEMENT"] == []


def test_llm_matches_malformed_entries_do_not_crash(tmp_path):
    """A stale cache from an older catalog version, or any unexpected shape,
    must be skipped item by item rather than crashing the whole graph build:
    a reference no longer in the catalog, and an item missing fields
    entirely."""
    if not REFERENTIAL_PATH.exists():
        return
    _devis_2026_fixture(tmp_path, "D-TEST-4", "Fenêtre alu 1 vantail")
    (tmp_path / "llm_devis_matches.json").write_text(json.dumps({
        "D-TEST-4": {"items": [
            {"item_text": "Fenêtre alu 1 vantail"},  # missing produit_reference/raison
            {"produit_reference": "REFERENCE-INCONNUE-999", "raison": "cache obsolète"},
        ]}
    }), encoding="utf-8")
    graph = build_graph(tmp_path, REFERENTIAL_PATH)
    assert [e for e in graph.edges if e.from_id == "devis:D-TEST-4" and e.relation == "CONTIENT_PROBABLEMENT"] == []


def test_llm_matches_missing_file_entirely_also_does_not_crash(tmp_path):
    """A prepared_dir with nothing in it at all (not even devis_2026.json)
    must build an (empty-ish) graph without raising -- the loader for
    llm_devis_matches.json must never assume any other file's presence."""
    if not REFERENTIAL_PATH.exists():
        return
    graph = build_graph(tmp_path, REFERENTIAL_PATH)
    assert isinstance(graph, KnowledgeGraph)
