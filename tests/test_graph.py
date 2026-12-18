from pathlib import Path

from api.graph import KnowledgeGraph, build_graph, _link_devis_to_product, _split_description_items
from api.referential import load_referential

ROOT = Path(__file__).resolve().parents[1]
PREPARED_DIR = ROOT / "data" / "prepared"
REFERENTIAL_PATH = ROOT / "data" / "raw" / "2-Referentiels-Ateliers-Michel.xlsx"


def _produits():
    return load_referential(REFERENTIAL_PATH).produits


def test_knowledge_graph_add_node_is_idempotent():
    graph = KnowledgeGraph()
    graph.add_node("a", "Client", {"nom": "A"}, "src.json")
    graph.add_node("a", "Client", {"nom": "ignored, already exists"}, "src.json")
    assert len(graph.nodes) == 1
    assert graph.node("a").data["nom"] == "A"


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
