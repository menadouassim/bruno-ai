"""The knowledge graph (ticket API-02): links clients, chantiers, devis, produits,
fournisseurs, regles and factures with explicit ids and source files.

Deterministic and basic on purpose: exact-key matches (client_key, reference) are
marked "certain"; anything found only by matching free text is marked
"a_verifier" -- never silently treated as equally reliable. No AI, no network.

Call build_graph(prepared_dir, referential_path) to get a populated KnowledgeGraph.
Nothing here runs at import time.
"""

import json
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from api.pricing import regle_tva_pour
from api.referential import load_referential


_APOSTROPHE_VARIANTS = "\u2019\u2018\u02bc\u00b4\u0060"  # ' ' ʼ ´ `


def normalize(text):
    """Casefolds and strips accents, for loose matching only (never for ids).
    Also folds every apostrophe-like character to a plain straight quote --
    many phone keyboards/autocorrect default to a curly '’' in French (e.g.
    "chiffre d’affaires"), and a pattern or stored string written with a
    straight "'" would otherwise silently fail to match it."""
    text = unicodedata.normalize("NFKD", str(text or "").lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    for variant in _APOSTROPHE_VARIANTS:
        text = text.replace(variant, "'")
    return text


@dataclass
class Node:
    id: str
    type: str
    data: dict
    source_file: str
    label: str = ""


@dataclass
class Edge:
    from_id: str
    to_id: str
    relation: str
    confidence: str  # "certain" or "a_verifier"
    source_file: str
    note: str = ""


# Which field actually carries a human-readable name, per node type -- the
# same data this module's callers (and any future one, e.g. a graph viewer)
# would otherwise have to re-guess themselves. A type can list more than one
# candidate field because it's built from more than one source with
# different schemas (Facture from comptabilite.json has "ecriture_libelle";
# from factures_fournisseurs.json it has "fournisseur" instead).
_LABEL_FIELDS_BY_TYPE = {
    "Client": ("nom",), "Devis": ("client",), "Chantier": ("client",),
    "ProduitCatalogue": ("designation",), "Fournisseur": ("nom",),
    "RegleTva": ("categorie_regle",), "AccordCadre": ("fournisseur",),
    "NoteChantier": ("dossier",), "Facture": ("ecriture_libelle", "fournisseur"),
    "Anomalie": ("motif",),
}


def _node_label(type_, data, node_id):
    """A short, human-readable display name for a node. Falls back to the
    node's own id when no candidate field is present or the type is
    unrecognized -- never crashes on an unexpected shape."""
    for field in _LABEL_FIELDS_BY_TYPE.get(type_, ()):
        value = data.get(field) if isinstance(data, dict) else None
        if value:
            return str(value)
    return node_id


class KnowledgeGraph:
    """Plain in-memory graph: a dict of nodes and a list of edges."""

    def __init__(self):
        self.nodes = {}
        self.edges = []

    def add_node(self, node_id, type_, data, source_file):
        if node_id in self.nodes:
            return self.nodes[node_id]
        node = Node(id=node_id, type=type_, data=data, source_file=source_file,
                    label=_node_label(type_, data, node_id))
        self.nodes[node_id] = node
        return node

    def add_edge(self, from_id, to_id, relation, confidence, source_file, note=""):
        self.edges.append(Edge(from_id, to_id, relation, confidence, source_file, note))

    def node(self, node_id):
        return self.nodes.get(node_id)

    def links_for(self, node_id):
        """Every edge touching node_id, with the other node and its source."""
        results = []
        for edge in self.edges:
            if edge.from_id == node_id:
                other = self.nodes.get(edge.to_id)
            elif edge.to_id == node_id:
                other = self.nodes.get(edge.from_id)
            else:
                continue
            results.append({"edge": edge, "other_node": other})
        return results

    def counts(self):
        by_type = {}
        for node in self.nodes.values():
            by_type[node.type] = by_type.get(node.type, 0) + 1
        return by_type


def _load_json(path):
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _add_client(graph, client_key, display_name, source_file):
    if not client_key:
        return None
    node_id = f"client:{client_key}"
    graph.add_node(node_id, "Client", {"nom": display_name}, source_file)
    return node_id


# Maps a catalog "Categorie" cell to the keyword(s) that would name it in free
# text (devis descriptions say "fenetre"/"porte"/etc, never the catalog's own
# category label, and never consistently singular or plural).
CATEGORY_KEYWORDS = {
    "Fenêtres Alu": "fenetre", "Fenêtres PVC": "fenetre", "Fenêtres Bois": "fenetre",
    "Baies Vitrées": "baie", "Portes d'entrée": "porte", "Volets Roulants": "volet",
}
MATERIAL_KEYWORDS = ("alu", "pvc", "bois")


ITEM_SPLIT_RE = re.compile(r"\s*[,;]\s*|\s+et\s+")


def _split_description_items(description):
    """Splits a devis description into its individual item phrases. Devis
    descriptions commonly list several distinct items in one string (e.g.
    "Porte d'entrée alu, Fenêtre alu 1 vantail, Volet battant bois" is three
    separate items), so each item must be matched against the catalog on its
    own -- otherwise one item's material keyword can wrongly tip the
    disambiguation of a different item's candidates."""
    return [part.strip() for part in ITEM_SPLIT_RE.split(description) if part.strip()]


def _match_item_to_products(item_text, produits):
    """Matches a single already-split item phrase to catalog products: first
    by category keyword, then narrows by material. Material is checked
    against the product's own categorie/designation fields -- never against
    the devis text's wording -- since a category like "Fenêtres Alu" doesn't
    necessarily repeat "alu" in its free-text designation. If the item names a
    material that no category-matched candidate's categorie or designation
    contains, those candidates are dropped rather than returned unfiltered:
    an unfiltered guess across different materials would be more likely wrong
    than no guess at all."""
    item_norm = normalize(item_text)
    candidates = [
        p for p in produits
        if CATEGORY_KEYWORDS.get(p.categorie) and CATEGORY_KEYWORDS[p.categorie] in item_norm
    ]
    materials_in_text = [m for m in MATERIAL_KEYWORDS if m in item_norm]
    if materials_in_text:
        candidates = [
            p for p in candidates
            if any(m in normalize(p.categorie) or m in normalize(p.designation)
                   for m in materials_in_text)
        ]
    return candidates


def _match_client_for_libelle(libelle, client_keys_connus):
    """Finds which known client an accounting entry's label names (e.g.
    "Fact Mme Pasquier"), by checking which client key is a substring of the
    normalized label. Returns the client key only if exactly one matches --
    zero or multiple stay unresolved rather than guessing."""
    libelle_norm = normalize(libelle)
    matches = [ck for ck in client_keys_connus if ck and ck in libelle_norm]
    return matches[0] if len(matches) == 1 else None


def _match_client_by_tokens(name, client_keys_connus):
    """Finds which known client a short name (e.g. a chantier note's "dossier"
    field, "SCI Tilleuls") refers to, by word-token subset rather than plain
    substring -- a note's short name can omit a word the client's full key
    has ("SCI Tilleuls" vs. the real "sci les tilleuls"). Returns the client
    key only if exactly one known client's tokens are a superset of the
    name's tokens."""
    name_tokens = set(re.findall(r"[a-z]+", normalize(name)))
    matches = [
        ck for ck in client_keys_connus
        if name_tokens and name_tokens <= set(re.findall(r"[a-z]+", normalize(ck)))
    ]
    return matches[0] if len(matches) == 1 else None


def _link_devis_to_product(graph, devis_id, description, produits, source_file):
    """Loose keyword match from free-text devis description to catalog products.
    Always marked a_verifier: a text match is never treated as a confirmed id.

    The description is split into individual item phrases (see
    _split_description_items) and each is matched independently (see
    _match_item_to_products), producing its own edge(s) noting which specific
    item phrase it came from. An item with no matching candidate (e.g. a
    manual "volet battant" when the catalog only has "Volets Roulants") is
    left with no edge -- that is a real catalog gap, not something to guess
    around."""
    for item_text in _split_description_items(description):
        for produit in _match_item_to_products(item_text, produits):
            graph.add_edge(
                devis_id, f"produit:{produit.reference}", "CONTIENT_PROBABLEMENT",
                "a_verifier", source_file,
                note=f"correspondance mot-clé sur l'item '{item_text}'",
            )


def _link_devis_to_product_llm(graph, devis_id, match_entry, default_source_file):
    """Uses pipeline/extraction/llm_match_devis_products.py's own item-level
    matches for this devis, in place of the keyword heuristic. Still always
    a_verifier -- an LLM guess is a better guess than CATEGORY_KEYWORDS, but
    it is still a guess, never a confirmed id. A missing/invalid field in an
    item (stale cache from an older catalog, reference no longer in it) is
    skipped rather than trusted or crashed on."""
    for item in match_entry.get("items", []):
        reference = item.get("produit_reference")
        if not reference:
            continue
        produit_id = f"produit:{reference}"
        if produit_id not in graph.nodes:
            continue
        graph.add_edge(
            devis_id, produit_id, "CONTIENT_PROBABLEMENT", "a_verifier",
            item.get("source_file") or default_source_file,
            note=f"LLM: {item.get('raison', '')}",
        )


def build_graph(prepared_dir, referential_path):
    prepared_dir = Path(prepared_dir)
    graph = KnowledgeGraph()

    referentiel = load_referential(referential_path)

    for regle in referentiel.regles:
        graph.add_node(f"regle:{regle.code}", "RegleTva", regle.__dict__, regle.source_fichier)
    regles_par_code = {r.code: r for r in referentiel.regles}

    fournisseurs_vus = set()
    for produit in referentiel.produits:
        graph.add_node(f"produit:{produit.reference}", "ProduitCatalogue",
                        produit.__dict__, produit.source_fichier)
        if produit.fournisseur not in fournisseurs_vus:
            graph.add_node(f"fournisseur:{produit.fournisseur}", "Fournisseur",
                            {"nom": produit.fournisseur}, produit.source_fichier)
            fournisseurs_vus.add(produit.fournisseur)
        graph.add_edge(f"produit:{produit.reference}", f"fournisseur:{produit.fournisseur}",
                        "FOURNI_PAR", "certain", produit.source_fichier)
        # Same deterministic Uw-threshold lookup api/pricing.py uses for /prix
        # (api.pricing.regle_tva_pour) -- a pure function of the product's own
        # data, not a text guess, so it's "certain" like FOURNI_PAR above.
        # Without this edge the RGE/TVA rule nodes exist with no way to reach
        # them from a product, so nothing can ever explain *why* a rate applies.
        regle = regle_tva_pour(produit, regles_par_code)
        if regle:
            graph.add_edge(f"produit:{produit.reference}", f"regle:{regle.code}",
                            "SOUMIS_A_LA_REGLE", "certain", produit.source_fichier)

    for accord in referentiel.accords:
        node_id = f"accord:{accord.fournisseur}"
        graph.add_node(node_id, "AccordCadre", accord.__dict__, accord.source_fichier)
        fournisseur_id = f"fournisseur:{accord.fournisseur}"
        if fournisseur_id in graph.nodes:
            graph.add_edge(fournisseur_id, node_id, "A_NEGOCIE", "certain", accord.source_fichier)

    # LLM-based devis->product matches (pipeline/extraction/llm_match_devis_products.py),
    # keyed by devis id -- needs a Groq API key to regenerate -- absent here is a
    # normal state, not an error: build_graph() just falls back to the
    # keyword heuristic below for every devis, like before this existed.
    llm_matches = _load_json(prepared_dir / "llm_devis_matches.json") or {}

    devis_data = _load_json(prepared_dir / "devis_2026.json")
    if devis_data:
        for quote in devis_data["quotes"]:
            devis_id = f"devis:{quote['quote_id']}"
            graph.add_node(devis_id, "Devis", quote, quote["source_file"])
            client_id = _add_client(graph, quote["client_key"], quote["client"], quote["source_file"])
            if client_id:
                graph.add_edge(devis_id, client_id, "CONCERNE", "certain", quote["source_file"])
            match_entry = llm_matches.get(quote["quote_id"])
            if match_entry:
                _link_devis_to_product_llm(graph, devis_id, match_entry, quote["source_file"])
            else:
                _link_devis_to_product(graph, devis_id, quote["description"],
                                        referentiel.produits, quote["source_file"])

    planning_data = _load_json(prepared_dir / "planning_poses_2026.json")
    if planning_data:
        for pose in planning_data["poses"]:
            chantier_id = f"chantier:{pose['pose_id']}"
            graph.add_node(chantier_id, "Chantier", pose, pose["source_file"])
            client_id = _add_client(graph, pose["client_key"], pose["client"], pose["source_file"])
            if client_id:
                graph.add_edge(chantier_id, client_id, "POUR", "certain", pose["source_file"])

    notes_chantier = _load_json(prepared_dir / "notes_chantier.json")
    # data/mutable/notes_chantier_web.json (api/field_visits.py): visits
    # submitted through the app's own field-visit form, shaped identically
    # to a static notes_chantier.json entry -- merged in here as a second
    # source rather than a separate code path, so every rule-detection check
    # below applies to both the same way. Absent is a normal state (no web
    # submissions yet), not an error, same as every other optional file in
    # this function.
    web_notes = _load_json(prepared_dir.parent / "mutable" / "notes_chantier_web.json") or []
    all_chantier_notes = (notes_chantier["chantiers"] if notes_chantier else []) + web_notes
    if all_chantier_notes:
        client_keys_connus = {
            node.id.split(":", 1)[1] for node in graph.nodes.values() if node.type == "Client"
        }
        for chantier_note in all_chantier_notes:
            note_id = f"note_chantier:{Path(chantier_note['source']).stem}"
            graph.add_node(note_id, "NoteChantier", chantier_note, chantier_note["source"])

            client_key = _match_client_by_tokens(chantier_note["dossier"], client_keys_connus)
            if client_key:
                graph.add_edge(
                    note_id, f"client:{client_key}", "CONCERNE_PROBABLEMENT",
                    "a_verifier", chantier_note["source"],
                    note=f"nom de dossier '{chantier_note['dossier']}' rapproché du client",
                )

            # These fields are chantier/job-level facts (floor, commercial use,
            # old-frame removal) -- never a product's -- which is why no
            # produit->regle edge (see SOUMIS_A_LA_REGLE above) could ever
            # reach the RGE rules that depend on them.
            if chantier_note.get("etage") is not None and chantier_note["etage"] >= 2 \
                    and chantier_note.get("ascenseur") is False:
                graph.add_edge(
                    note_id, "regle:MAJ-CHNT-ACCES-08", "DECLENCHE_LA_REGLE",
                    "certain", chantier_note["source"],
                    note=f"étage {chantier_note['etage']}, ascenseur: non",
                )

            if chantier_note.get("local_commercial_au_rez_de_chaussee") is True:
                graph.add_edge(
                    note_id, "regle:TVA-NEUF-AGENC-06", "DECLENCHE_LA_REGLE",
                    "certain", chantier_note["source"],
                    note="local commercial au rez-de-chaussée",
                )

            for menuiserie in chantier_note.get("menuiseries", []):
                depose_note_norm = normalize(menuiserie.get("depose_note_source") or "")
                if menuiserie.get("materiau_existant") and "depose" in depose_note_norm:
                    # Confirms an old material being removed and a "dépose"
                    # note, but not the rule's full written condition ("ancien
                    # dormant ... scellé dans la maçonnerie") -- a_verifier,
                    # not certain, since that part is never confirmed here.
                    graph.add_edge(
                        note_id, "regle:MAJ-CHNT-DEPOSE-07", "DECLENCHE_PROBABLEMENT_LA_REGLE",
                        "a_verifier", chantier_note["source"],
                        note=(f"ancien matériau '{menuiserie['materiau_existant']}' + note "
                              f"'{menuiserie.get('depose_note_source')}' -- condition complète "
                              "(scellé dans la maçonnerie) non confirmée ici"),
                    )
                    break  # one trigger per note is enough

    anciens_devis = _load_json(prepared_dir / "anciens_devis.json")
    if anciens_devis:
        for quote in anciens_devis["devis"]:
            devis_id = f"devis:{quote['numero_devis']}"
            graph.add_node(devis_id, "Devis", quote, quote["fichier_source"])
            # Old PDF client names are known-messy (filenames don't match the client
            # inside) -- never treated as a confirmed id, always a_verifier.
            client_key = normalize(quote["client"])
            client_id = f"client:{client_key}"
            graph.add_node(client_id, "Client", {"nom": quote["client"]}, quote["fichier_source"])
            graph.add_edge(devis_id, client_id, "CONCERNE", "a_verifier", quote["fichier_source"],
                            note="nom extrait du PDF, jamais du nom de fichier")
        # The LLM file groups matches per devis id, aggregating every one of
        # that devis's lignes into one items list (see the pipeline script) --
        # so the LLM edges are added once per numero_devis, not once per
        # ligne, to avoid adding the same edges again for every other ligne
        # of the same devis.
        numeros_avec_llm_deja_lies = set()
        for ligne in anciens_devis["lignes"]:
            devis_id = f"devis:{ligne['numero_devis']}"
            match_entry = llm_matches.get(ligne["numero_devis"])
            if match_entry:
                if ligne["numero_devis"] not in numeros_avec_llm_deja_lies:
                    _link_devis_to_product_llm(graph, devis_id, match_entry, ligne["fichier_source"])
                    numeros_avec_llm_deja_lies.add(ligne["numero_devis"])
            else:
                _link_devis_to_product(graph, devis_id, ligne["designation"],
                                        referentiel.produits, ligne["fichier_source"])

    comptabilite = _load_json(prepared_dir / "comptabilite.json")
    if comptabilite:
        client_keys_connus = {
            node.id.split(":", 1)[1] for node in graph.nodes.values() if node.type == "Client"
        }
        for ecriture in comptabilite["ecritures"]:
            if ecriture["journal_code"] != "VE":
                continue  # only sales entries can possibly match a devis/client
            facture_id = f"facture:{ecriture['piece_ref']}:{ecriture['ligne_source']}"
            graph.add_node(facture_id, "Facture", ecriture, "data/prepared/comptabilite.json")
            # The entry's own piece reference (e.g. "F2026-001") uses a separate
            # numbering scheme from devis numbers ("D2026-001") -- checked
            # against all real data, it is NEVER a substring match, so matching
            # on it (as an earlier version of this code tried) always finds
            # nothing. The real clue is the client's name embedded in the
            # entry's label (e.g. "Fact Mme Pasquier"): checked against all 85
            # real VE entries, that resolves to exactly one known client every
            # time, never zero, never two. It does not resolve which specific
            # devis, though -- a client can have several, and invoice amounts
            # never equal any single devis total (these look like staged/
            # partial payments, not full settlements) -- so this stops at the
            # client, honestly, rather than guessing a devis.
            client_key = _match_client_for_libelle(ecriture["ecriture_libelle"], client_keys_connus)
            if client_key:
                graph.add_edge(
                    facture_id, f"client:{client_key}", "CONCERNE_PROBABLEMENT",
                    "a_verifier", "data/prepared/comptabilite.json",
                    note=f"nom client repéré dans le libellé '{ecriture['ecriture_libelle']}'",
                )

    # Supplier invoices (needs a Groq API key to regenerate -- absent here is a
    # normal state, not an error: just fewer Facture nodes, nothing crashes).
    factures_fournisseurs = _load_json(prepared_dir / "factures_fournisseurs.json")
    if factures_fournisseurs:
        for facture in factures_fournisseurs["factures"]:
            graph.add_node(f"facture:{facture['numero_facture']}", "Facture",
                            facture, facture["fichier_source"])
        correspondances = _load_json(prepared_dir / "correspondances_factures_produits.json")
        if correspondances:
            for match in correspondances["correspondances"]:
                facture_id = f"facture:{match['numero_facture']}"
                if match["statut"] == "confirme" and match["reference_catalogue_confirmee"]:
                    graph.add_edge(
                        facture_id, f"produit:{match['reference_catalogue_confirmee']}",
                        "CORRESPOND_A", "certain", match["source_facture"],
                    )
                else:
                    # No confirmed product: record the uncertainty as its own node
                    # instead of guessing a product id that may not exist.
                    anomalie_id = f"anomalie:{facture_id}:{match['ligne_facture']}"
                    graph.add_node(anomalie_id, "Anomalie", {
                        "statut": match["statut"], "motif": match["motif"],
                        "reference_facture": match["reference_facture"],
                        "candidats": match["candidats"],
                    }, match["source_facture"])
                    graph.add_edge(facture_id, anomalie_id, "A_VERIFIER",
                                    "a_verifier", match["source_facture"], note=match["motif"])

    return graph
