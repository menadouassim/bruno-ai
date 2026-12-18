from pathlib import Path

from api.graph import KnowledgeGraph, build_graph

ROOT = Path(__file__).resolve().parents[1]
PREPARED_DIR = ROOT / "data" / "prepared"
REFERENTIAL_PATH = ROOT / "data" / "raw" / "2-Referentiels-Ateliers-Michel.xlsx"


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
