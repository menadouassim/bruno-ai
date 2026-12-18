"""Natural-language Q&A over the knowledge graph (ticket API-03), backed by /ask.

Unlike every other module in this project, this one makes live network calls
to Groq -- there is no way to answer free-form French questions
deterministically. Groq is used for exactly two jobs, kept strictly separate:

1. Retrieval (no AI): figure out which known client/devis/produit the
   question is actually about, by substring-matching the question against
   the live graph's own node labels/ids/references (see _find_entities), then
   walk a bounded neighborhood of each match (see _gather_facts) to collect
   the graph's own edges -- each with its relation, confidence and source --
   as the only facts the model is allowed to use.
2. Generation (_call_groq): Groq is given the numbered fact list and told,
   strictly, to answer only from those facts and to cite fact numbers.

A separate, smaller class of question ("which client paid the most", "how
many clients") names no entity at all -- it's a whole-dataset aggregate, and
no amount of entity-anchored graph walking can ever answer it. Each one is
answered entirely in Python (AGGREGATE_HANDLERS: real arithmetic over the
graph's own data, never a model's guess). Routing to the right handler is
tried two ways, in order: first a fixed set of French phrasings
(AGGREGATE_PATTERNS, instant, no network call); if that finds nothing AND no
entity matched either, a third, much smaller Groq call
(_classify_aggregate_intent) picks which of the known handlers (if any) the
question maps to, to catch a paraphrase the fixed patterns don't happen to
cover. That call only ever returns a label from a closed set -- it never
sees the graph's data and never computes the answer; the number reported
still comes from the same deterministic handler either way.

If nothing in the question matches a known entity or aggregate question
(fixed pattern or LLM-classified) at all, this never calls the answer-
generation LLM with an empty/fabricated context -- see repondre()'s
final return.
"""

import json
import os
import re
import ssl
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from pydantic import BaseModel

from api.graph import normalize

ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = ROOT / ".env"

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = "openai/gpt-oss-120b"
# This is a reasoning model: it spends tokens on a separate "reasoning" field
# before "content". A small budget can come back with empty content because
# the reasoning used it all -- confirmed by a live test call during build.
GROQ_MAX_TOKENS = 1600

# Minimum normalized length for a candidate string before it's eligible to
# match as a substring of the question -- guards against a stray short/empty
# field matching almost anything.
MIN_MATCH_LEN = 3

# Reference-data node types that many unrelated clients/devis/produits all
# point to (e.g. dozens of window products share the one RGE-FEN-01 rule).
# They're recorded as facts when reached, but never used as a hop onward --
# expanding from one would pull in every other product/note that happens to
# share the same rule or supplier, which is noise for the one question asked.
HUB_TYPES = {"RegleTva", "Fournisseur", "AccordCadre"}

# CONTIENT_PROBABLEMENT is always stored as devis -> produit. Walking it
# *forward* from a matched/discovered Devis is exactly how a product (and
# from there its TVA rule) is found -- wanted. Walking it from the produit
# side, though, is pure fan-in: every other devis in the whole business that
# happens to cite the same catalog reference, unrelated to the question
# asked. Skip it only on that reverse side.
_PRODUIT_FANIN_RELATIONS = {"CONTIENT_PROBABLEMENT"}

# Caps how many links_for() results a single node contributes per hop. Some
# real entities in this dataset (e.g. the one client used as the flagship
# example across every source file) legitimately have dozens of devis/
# chantiers/factures -- without a cap, that fan-out alone can exceed Groq's
# per-request token budget before traversal ever reaches the rule two hops
# further out. Deterministic (stable sort, not random), so the same question
# always keeps the same subset.
MAX_LINKS_PER_NODE = 8

# How many hops of graph.links_for() to follow from each kind of matched
# entity, chosen from the graph's own real edge distances (see api/graph.py's
# build_graph): a product is linked to its TVA rule by one direct edge
# (SOUMIS_A_LA_REGLE); a devis reaches that same rule two edges out
# (CONTIENT_PROBABLEMENT to the produit, then SOUMIS_A_LA_REGLE); a client
# reaches it three edges out (CONCERNE to the devis, then the same two). Each
# budget is set to the exact distance the business question this route exists
# for ("why this TVA rate") needs -- not more, so unrelated clients/devis
# never get pulled in by over-traversing.
HOPS_BY_TYPE = {"Client": 3, "Devis": 2, "ProduitCatalogue": 1}

NO_ENTITY_MESSAGE = (
    "Aucune entité connue (client, devis, produit) n'a été reconnue dans la question."
)
NO_FACTS_MESSAGE = (
    "Une entité a été reconnue dans la question, mais aucun fait exploitable "
    "n'a été trouvé dans le graphe pour y répondre."
)

SYSTEM_PROMPT = (
    "Tu es l'assistant du gérant d'une entreprise de menuiserie (Ateliers Michel). "
    "Réponds UNIQUEMENT à partir des faits numérotés fournis ci-dessous, extraits du "
    "graphe de connaissances de l'entreprise -- jamais à partir de connaissances "
    "générales ou supposées. Pour chaque affirmation, cite entre crochets le ou les "
    "numéros de fait qui la justifient, par exemple [2] ou [1,3]. Si l'information "
    "nécessaire n'est pas présente dans les faits fournis, dis-le explicitement "
    "plutôt que d'inventer une réponse. N'indique JAMAIS un code de règle, un taux "
    "ou un chiffre qui n'apparaît pas littéralement dans les faits fournis. "
    "Si un fait signale qu'une liste de liens est incomplète (lien(s) omis pour une "
    "entité), ne donne JAMAIS le décompte des faits fournis comme un total exact ou "
    "complet pour cette entité -- dis plutôt « au moins N » et précise que d'autres "
    "éléments existent peut-être. N'affirme un total exact (nombre de devis, de "
    "produits, etc.) que si ce total exact apparaît littéralement dans les faits "
    "fournis, jamais en comptant simplement les faits listés. "
    "Réponds en français, de façon concise."
)


class DemandeQuestion(BaseModel):
    question: str


def _ensure_env_loaded(_state={"done": False}):
    """Reads GROQ_API_KEY (and anything else) from the repo's .env into the
    process environment, without ever printing/logging its value. No new pip
    dependency: a minimal KEY=VALUE parser, same idea as python-dotenv."""
    if _state["done"]:
        return
    _state["done"] = True
    if not ENV_PATH.exists():
        return
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _groq_api_key():
    _ensure_env_loaded()
    return os.getenv("GROQ_API_KEY")


def _devis_amount_cents(data):
    """Same two-schema resolution as api/main.py's list_devis -- devis_2026
    uses amount_cents, anciens_devis uses total_ttc_centimes. Kept local
    (not imported from api.main) since api.main already imports this
    module -- importing back would be circular."""
    for field in ("amount_cents", "total_ttc_centimes"):
        value = data.get(field)
        if value is not None:
            return value
    return None


def _client_of_devis(graph, devis_node):
    for link in graph.links_for(devis_node.id):
        other = link["other_node"]
        if link["edge"].relation == "CONCERNE" and other and other.type == "Client":
            return other
    return None


def _montant_fmt(cents):
    return f"{cents / 100:,.2f} €".replace(",", " ").replace(".", ",")


def _agg_client_paie_plus(graph):
    """'Paid the most' means real money received, not a quote amount -- a
    devis can be large and never signed or paid. Sums each Facture's own
    credit_centimes (sales-journal entries only -- see build_graph's VE
    filter, so a supplier invoice's unrelated numbers never get mixed in),
    grouped by the client that invoice's CONCERNE_PROBABLEMENT edge names.
    That edge is a_verifier (matched by name in the accounting label, not an
    exact id) -- the computed total inherits that same uncertainty, and the
    answer says so rather than presenting it as a settled fact."""
    totals = {}
    faits = []
    for node in graph.nodes.values():
        if node.type != "Facture":
            continue
        credit = node.data.get("credit_centimes") if isinstance(node.data, dict) else None
        if credit is None:
            continue
        for link in graph.links_for(node.id):
            other = link["other_node"]
            if link["edge"].relation == "CONCERNE_PROBABLEMENT" and other and other.type == "Client":
                totals[other.id] = totals.get(other.id, 0) + credit
                faits.append({
                    "sujet": node.data.get("ecriture_libelle") or node.id,
                    "relation": "CONCERNE_PROBABLEMENT",
                    "element": f"{other.label} (+{_montant_fmt(credit)})",
                    "confiance": link["edge"].confidence,
                    "source": link["edge"].source_file,
                    "note": link["edge"].note,
                })
    if not totals:
        return None
    top_client_id, top_total = max(totals.items(), key=lambda kv: kv[1])
    top_client = graph.node(top_client_id)
    contributing = [f for f in faits if top_client.label in f["element"]]
    reponse = (
        f"D'après les factures dont le client a pu être identifié (confiance à "
        f"vérifier, car basé sur une correspondance de nom dans le libellé "
        f"comptable, pas un identifiant exact) : {top_client.label} a payé le "
        f"plus, avec un total facturé de {_montant_fmt(top_total)}."
    )
    return {"reponse": reponse, "faits_utilises": contributing}


def _agg_client_plus_devis(graph):
    """Count of devis per client via the CONCERNE edge (certain -- this one
    is a direct, deterministic link, unlike the facture attribution above)."""
    counts = {}
    devis_by_client = {}
    for node in graph.nodes.values():
        if node.type != "Devis":
            continue
        client = _client_of_devis(graph, node)
        if client is None:
            continue
        counts[client.id] = counts.get(client.id, 0) + 1
        devis_by_client.setdefault(client.id, []).append(node)
    if not counts:
        return None
    top_client_id, top_count = max(counts.items(), key=lambda kv: kv[1])
    top_client = graph.node(top_client_id)
    faits = [
        {
            "sujet": top_client.label,
            "relation": "CONCERNE",
            "element": f"devis {d.id.split(':', 1)[1]}",
            "confiance": "certain",
            "source": d.source_file,
            "note": "",
        }
        for d in devis_by_client[top_client_id]
    ]
    reponse = f"{top_client.label} a le plus de devis, avec {top_count} devis."
    return {"reponse": reponse, "faits_utilises": faits}


def _agg_nombre_clients(graph):
    clients = [n for n in graph.nodes.values() if n.type == "Client"]
    reponse = f"Il y a {len(clients)} clients connus dans le graphe."
    fait = {
        "sujet": "graphe entier", "relation": "COMPTE", "element": f"{len(clients)} clients",
        "confiance": "certain", "source": "api/ask.py (comptage direct des nœuds Client)", "note": "",
    }
    return {"reponse": reponse, "faits_utilises": [fait]}


def _agg_devis_plus_cher(graph):
    devis_nodes = [n for n in graph.nodes.values() if n.type == "Devis"]
    priced = [(n, _devis_amount_cents(n.data)) for n in devis_nodes]
    priced = [(n, c) for n, c in priced if c is not None]
    if not priced:
        return None
    unresolved = len(devis_nodes) - len(priced)
    top_node, top_cents = max(priced, key=lambda nc: nc[1])
    devis_num = top_node.id.split(":", 1)[1]
    reponse = (
        f"Le devis le plus cher est {devis_num} ({top_node.label}), "
        f"pour un montant de {_montant_fmt(top_cents)}."
    )
    if unresolved:
        reponse += (
            f" ({unresolved} devis sur {len(devis_nodes)} n'ont pas de montant "
            "exploitable dans les données et ont été exclus de cette comparaison.)"
        )
    fait = {
        "sujet": f"devis {devis_num}", "relation": "MONTANT", "element": _montant_fmt(top_cents),
        "confiance": "certain", "source": top_node.source_file, "note": "",
    }
    return {"reponse": reponse, "faits_utilises": [fait]}


def _agg_devis_signes(graph):
    """anciens_devis.json has no status field at all (genuinely unknown, not
    "not signed") -- counted as unknown here rather than guessed either way,
    same honesty rule as everywhere else in this codebase."""
    devis_nodes = [n for n in graph.nodes.values() if n.type == "Devis"]
    signed = [n for n in devis_nodes if n.data.get("status") == "signed"]
    unknown = [n for n in devis_nodes if n.data.get("status") is None]
    reponse = (
        f"{len(signed)} devis sont signés, sur un total de {len(devis_nodes)}. "
        f"Le statut est inconnu pour {len(unknown)} autres devis (non deviné)."
    )
    fait = {
        "sujet": "graphe entier", "relation": "COMPTE",
        "element": f"{len(signed)} devis signés / {len(devis_nodes)} au total ({len(unknown)} statut inconnu)",
        "confiance": "certain", "source": "api/ask.py (comptage direct sur le champ status)", "note": "",
    }
    return {"reponse": reponse, "faits_utilises": [fait]}


def _agg_montant_total_facture(graph):
    """Sums every Facture node's credit_centimes -- only ever present on
    comptabilite.json-sourced (VE/sales-journal) entries, never on a
    factures_fournisseurs.json (supplier purchase) entry, so this can never
    accidentally mix in money paid *out* to suppliers as if it were revenue."""
    total = 0
    count = 0
    for node in graph.nodes.values():
        if node.type != "Facture":
            continue
        credit = node.data.get("credit_centimes") if isinstance(node.data, dict) else None
        if credit is not None:
            total += credit
            count += 1
    if count == 0:
        return None
    reponse = (
        f"Le montant total facturé (écritures de vente, {count} entrées) "
        f"est de {_montant_fmt(total)}."
    )
    fait = {
        "sujet": "graphe entier", "relation": "SOMME",
        "element": f"{_montant_fmt(total)} sur {count} entrées de facturation",
        "confiance": "certain",
        "source": "data/prepared/comptabilite.json", "note": "",
    }
    return {"reponse": reponse, "faits_utilises": [fait]}


def _agg_facture_plus_grosse(graph):
    """Distinct from both _agg_devis_plus_cher (a devis is a quote, not
    money received) and _agg_montant_total_facture (the sum of every
    invoice, not any single one). Same credit_centimes field and VE-only
    scoping as the total-revenue handler, so a supplier purchase can never
    surface here either -- but reports the single largest entry, not a sum."""
    factures = [
        n for n in graph.nodes.values()
        if n.type == "Facture" and isinstance(n.data, dict) and n.data.get("credit_centimes") is not None
    ]
    if not factures:
        return None
    top = max(factures, key=lambda n: n.data["credit_centimes"])
    piece_ref = top.data.get("piece_ref") or top.id
    reponse = (
        f"La facture la plus importante est {piece_ref} ({top.label}), "
        f"pour un montant de {_montant_fmt(top.data['credit_centimes'])}."
    )
    fait = {
        "sujet": piece_ref, "relation": "MONTANT",
        "element": _montant_fmt(top.data["credit_centimes"]),
        "confiance": "certain", "source": top.source_file, "note": "",
    }
    return {"reponse": reponse, "faits_utilises": [fait]}


# A small, deliberately bounded set of whole-dataset questions a business
# owner would actually ask ("who paid the most", "how many clients") that no
# amount of entity-anchored graph walking (_find_entities + _gather_facts)
# can ever answer, because they don't name any single entity at all. Each
# handler computes its answer directly in Python -- arithmetic, never a
# model's guess, same principle as every other number in this codebase.
# Keyed by a stable id (not just a handler function) because the LLM
# classification fallback below (_classify_aggregate_intent) needs a fixed,
# closed set of names it's allowed to return -- it picks *which* of these
# questions was asked, it never computes the answer itself.
AGGREGATE_HANDLERS = {
    "client_paie_plus": _agg_client_paie_plus,
    "client_plus_devis": _agg_client_plus_devis,
    "nombre_clients": _agg_nombre_clients,
    "devis_plus_cher": _agg_devis_plus_cher,
    "devis_signes": _agg_devis_signes,
    "montant_total_facture": _agg_montant_total_facture,
    "facture_plus_grosse": _agg_facture_plus_grosse,
}

# Fast path: exact-ish French phrasings, checked before entity-matching (a
# different *kind* of question, not a fallback for when entity-matching
# fails) and before any network call -- instant, free, and covers how these
# questions are phrased in this project's own examples/tests. Longer/more
# specific patterns listed first so e.g. "combien de devis sont signes"
# isn't shadowed by a shorter overlap.
AGGREGATE_PATTERNS = [
    ("paye le plus", "client_paie_plus"),
    ("paie le plus", "client_paie_plus"),
    ("meilleur client", "client_paie_plus"),
    ("le plus de devis", "client_plus_devis"),
    ("combien de clients", "nombre_clients"),
    ("nombre de clients", "nombre_clients"),
    ("devis le plus cher", "devis_plus_cher"),
    ("devis le plus eleve", "devis_plus_cher"),
    ("plus gros devis", "devis_plus_cher"),
    ("plus grand devis", "devis_plus_cher"),
    ("devis sont signes", "devis_signes"),
    ("devis signes", "devis_signes"),
    ("combien de devis sont signes", "devis_signes"),
    ("chiffre d'affaires", "montant_total_facture"),
    ("montant total facture", "montant_total_facture"),
    ("total des factures", "montant_total_facture"),
    ("facture la plus grosse", "facture_plus_grosse"),
    ("facture la plus importante", "facture_plus_grosse"),
    ("facture la plus elevee", "facture_plus_grosse"),
    ("plus grosse facture", "facture_plus_grosse"),
]

AGGREGATE_CLASSIFIER_PROMPT = (
    "Tu classes une question posée à l'assistant d'une entreprise de menuiserie, "
    "qu'elle soit en français ou dans une autre langue (ex. l'anglais : "
    "invoice/bill = facture (argent déjà encaissé), quote/estimate = devis (un "
    "chiffrage, pas forcément payé), client/customer = client), même si elle est "
    "courte ou informelle (ex. \"biggest invoice\"), dans EXACTEMENT une de ces "
    "catégories :\n"
    "client_paie_plus -- quel client a le plus payé/facturé (montant réel payé)\n"
    "client_plus_devis -- quel client a le plus de devis (nombre de devis, pas un montant)\n"
    "nombre_clients -- combien de clients existent au total\n"
    "devis_plus_cher -- quel devis (DEVIS = un chiffrage/une proposition, pas encore "
    "forcément payé) a le montant le plus élevé\n"
    "devis_signes -- combien de devis sont signés\n"
    "montant_total_facture -- le chiffre d'affaires / montant total facturé, en "
    "additionnant TOUTES les factures ensemble\n"
    "facture_plus_grosse -- quelle est LA facture (FACTURE = de l'argent déjà "
    "encaissé) la plus grosse/importante, une seule facture, pas une somme\n"
    "aucune -- si la question ne correspond à AUCUNE de ces catégories (y compris si "
    "elle porte sur une entité précise -- un client, un devis ou un produit nommé -- "
    "ou sur autre chose entièrement)\n\n"
    "Exemples :\n"
    "\"biggest invoice\" -> facture_plus_grosse\n"
    "\"who's our top client by revenue\" -> client_paie_plus\n"
    "\"pourquoi le devis D2026-001 a un taux reduit\" -> aucune (porte sur un devis "
    "précis, pas une question globale)\n"
    "\"quel temps fait-il\" -> aucune (hors sujet)\n\n"
    "Si la question est courte ou vague mais correspond clairement, par son sens, à "
    "une de ces catégories, choisis-la plutôt que \"aucune\" par excès de prudence -- "
    "mais choisis \"aucune\" si elle nomme une entité précise ou n'a vraiment aucun "
    "rapport.\n\n"
    "Réponds UNIQUEMENT avec l'identifiant de catégorie exact ci-dessus (un seul mot, "
    "en minuscules, rien d'autre -- pas de ponctuation, pas d'explication)."
)


def _classify_aggregate_intent(question):
    """Last-resort fallback, used only when both the fast patterns above and
    entity-matching (_find_entities) find nothing: asks the LLM which, if
    any, of the known AGGREGATE_HANDLERS keys this question maps to --
    catching a paraphrase the fixed pattern list doesn't happen to cover
    (e.g. "qui est notre client le plus rentable ?" instead of "qui paie le
    plus ?"). The model only ever picks a *label* from the closed set below;
    it never sees or touches the actual data, and the number reported is
    still computed by the same deterministic handler as the fast path --
    this changes how the question is *routed*, never how it's *answered*.
    Returns None (not a crash) on any network failure, an unrecognized
    label, or "aucune" -- the caller falls through to the honest
    "nothing recognized" response exactly as if this function didn't exist."""
    try:
        label = _call_groq_classify(question, AGGREGATE_CLASSIFIER_PROMPT)
    except RuntimeError:
        return None
    label = normalize(label).strip()
    return label if label in AGGREGATE_HANDLERS else None


def _match_aggregate_query(graph, question_norm):
    """Fast deterministic pattern match -- see _match_aggregate_query_via_llm
    for the LLM-classification fallback repondre() tries if this finds
    nothing. Returns a full repondre()-shaped dict, or None (not a 404 --
    just "try something else")."""
    for pattern, handler_id in AGGREGATE_PATTERNS:
        if pattern in question_norm:
            result = AGGREGATE_HANDLERS[handler_id](graph)
            if result is not None:
                return result
    return None


def _match_aggregate_query_via_llm(graph, question_raw):
    handler_id = _classify_aggregate_intent(question_raw)
    if handler_id is None:
        return None
    return AGGREGATE_HANDLERS[handler_id](graph)


def _find_entities(graph, question_norm):
    """Known clients/devis/produits whose identifying text is a substring of
    the (already normalized) question. Derived from the live graph's own
    nodes -- never a hardcoded name list -- so it stays correct as the
    underlying data changes."""
    matches = []
    for node in graph.nodes.values():
        if node.type == "Client":
            candidates = (node.label,)
        elif node.type == "Devis":
            candidates = (node.id.split(":", 1)[1],)
        elif node.type == "ProduitCatalogue":
            data = node.data if isinstance(node.data, dict) else {}
            candidates = (data.get("reference"), data.get("designation"))
        else:
            continue
        for candidate in candidates:
            if not candidate:
                continue
            candidate_norm = normalize(candidate)
            if len(candidate_norm) >= MIN_MATCH_LEN and candidate_norm in question_norm:
                matches.append(node)
                break
    return matches


def _node_text(node):
    """A node's own .label is sometimes not enough to let the model connect
    a fact back to the question: a Devis's label (per api/graph.py's
    _LABEL_FIELDS_BY_TYPE) is its *client's* name, never its own devis id --
    so if the question names a devis id, that id must never appear only in
    _find_entities's matching and nowhere in the facts text themselves. And a
    RegleTva's label is just a category name (e.g. "Eligibilité RGE
    Fenêtres"), never the numeric rate/code the whole point of this route is
    to surface. Both are spelled out explicitly here so the model has an
    actual id/figure to cite instead of only a name it would otherwise have
    to -- correctly -- refuse to connect or turn into a number."""
    if node is None:
        return None
    if node.type == "Devis":
        return f"devis {node.id.split(':', 1)[1]} ({node.label})"
    if node.type == "RegleTva":
        data = node.data if isinstance(node.data, dict) else {}
        details = []
        if data.get("code"):
            details.append(f"code {data['code']}")
        if data.get("taux_tva_pct") is not None:
            details.append(f"taux de TVA {data['taux_tva_pct']}%")
        if details:
            return f"{node.label} ({', '.join(details)})"
    return node.label


def _fact(self_node, edge, other_node):
    return {
        "sujet": _node_text(self_node) or "?",
        "relation": edge.relation,
        "element": _node_text(other_node),
        "confiance": edge.confidence,
        "source": edge.source_file,
        "note": edge.note,
    }


def _gather_facts(graph, start_id, max_hops, seen_edges):
    """Breadth-first walk of graph.links_for(), max_hops edges deep from
    start_id. seen_edges is shared across every entity in the question so an
    edge reached from two different matched entities is only reported once."""
    facts = []
    visited_nodes = {start_id}
    frontier = {start_id}
    for _ in range(max_hops):
        next_frontier = set()
        for node_id in frontier:
            self_node = graph.node(node_id)
            links = graph.links_for(node_id)
            if self_node and self_node.type == "ProduitCatalogue":
                links = [
                    l for l in links
                    if not (l["edge"].relation in _PRODUIT_FANIN_RELATIONS and l["edge"].to_id == node_id)
                ]
            # The fan-in filter above must run before this generic cap: it
            # drops the (often numerous) irrelevant links first, so the cap
            # only ever trims genuinely-plentiful, genuinely-relevant links
            # (e.g. a client's own many devis) -- never silently hides a
            # produit's one SOUMIS_A_LA_REGLE/FOURNI_PAR edge behind a pile
            # of other devis that happen to sort earlier alphabetically.
            omitted_count = len(links) - MAX_LINKS_PER_NODE
            if omitted_count > 0:
                links = sorted(
                    links,
                    key=lambda l: (l["edge"].relation, l["edge"].from_id, l["edge"].to_id),
                )[:MAX_LINKS_PER_NODE]
                # The cap above must never be invisible to the model: without
                # this marker fact, a truncated list reads as a complete one,
                # and a counting/listing question ("combien de devis a-t-il ?")
                # gets answered with the truncated count stated as a fact.
                facts.append({
                    "sujet": _node_text(self_node) or "?",
                    "relation": "LISTE_INCOMPLETE",
                    "element": (
                        f"{omitted_count} autre(s) lien(s) existe(nt) pour cette "
                        "entité mais ne sont pas inclus ci-dessus (limite technique)"
                    ),
                    "confiance": "certain",
                    "source": "api/ask.py",
                    "note": (
                        f"seuls les {MAX_LINKS_PER_NODE} premiers liens sont transmis "
                        "au modèle -- ne jamais présenter ce sous-ensemble comme un total complet"
                    ),
                })
            for link in links:
                edge = link["edge"]
                other_node = link["other_node"]
                key = (edge.from_id, edge.to_id, edge.relation, edge.source_file)
                if key not in seen_edges:
                    seen_edges.add(key)
                    facts.append(_fact(self_node, edge, other_node))
                if (
                    other_node
                    and other_node.id not in visited_nodes
                    and other_node.type not in HUB_TYPES
                ):
                    visited_nodes.add(other_node.id)
                    next_frontier.add(other_node.id)
        frontier = next_frontier
        if not frontier:
            break
    return facts


def _contexte_pour_question(graph, question):
    """Returns (entites_trouvees, faits) for a question: which known graph
    entities it's about, and the deduplicated facts gathered from their
    neighborhoods."""
    question_norm = normalize(question)
    entites = _find_entities(graph, question_norm)
    seen_edges = set()
    faits = []
    for entite in entites:
        max_hops = HOPS_BY_TYPE.get(entite.type, 1)
        faits.extend(_gather_facts(graph, entite.id, max_hops, seen_edges))
    return entites, faits


def _format_facts_for_prompt(faits):
    lines = []
    for i, fait in enumerate(faits, start=1):
        element = fait["element"] or "?"
        line = (
            f"{i}. {fait['sujet']} -[{fait['relation']}]-> {element} "
            f"(confiance: {fait['confiance']}, source: {fait['source']})"
        )
        if fait.get("note"):
            line += f" -- {fait['note']}"
        lines.append(line)
    return "\n".join(lines)


def _post_with_retry(request, context, max_attempts=3):
    """POSTs to Groq, retrying a 429 (rate limit) a couple of times with the
    delay it asks for -- same idea as groq_invoice_ocr.py's _post, but
    bounded much shorter since this runs synchronously inside a user-facing
    request instead of an offline batch job. Any other HTTP/network failure
    becomes a RuntimeError so the /ask route can turn it into a JSON error
    instead of crashing."""
    for attempt in range(max_attempts):
        try:
            with urlopen(request, timeout=60, context=context) as response:
                return json.load(response)
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
            if exc.code == 429 and attempt < max_attempts - 1:
                retry_after = exc.headers.get("Retry-After")
                match = re.search(r"try again in ([\d.]+)s", detail, re.I)
                delay = float(retry_after) if retry_after else float(match.group(1)) if match else 5.0
                delay = min(max(delay + 1, 1), 20)
                time.sleep(delay)
                continue
            raise RuntimeError(f"Groq a renvoyé HTTP {exc.code} : {detail}") from exc
        except URLError as exc:
            raise RuntimeError(f"Impossible de contacter Groq : {exc.reason}") from exc
    raise RuntimeError("Groq reste indisponible (limite de débit atteinte) après plusieurs tentatives")


def _groq_chat(messages, max_tokens, temperature=None):
    """Shared HTTP mechanics for every Groq call in this module: plain
    urllib (same as pipeline/extraction/groq_invoice_ocr.py), the SSL cert
    workaround, and critically the curl User-Agent (Groq's Cloudflare front
    returns 403 without it). Returns the raw message content string."""
    api_key = _groq_api_key()
    if not api_key:
        raise RuntimeError("GROQ_API_KEY n'est pas définie")

    payload = {"model": GROQ_MODEL, "max_tokens": max_tokens, "messages": messages}
    if temperature is not None:
        payload["temperature"] = temperature
    request = Request(
        GROQ_API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "curl/8.7.1",
        },
        method="POST",
    )
    ca_file = Path("/etc/ssl/cert.pem")
    context = (
        ssl.create_default_context(cafile=str(ca_file))
        if ca_file.is_file()
        else ssl.create_default_context()
    )
    body = _post_with_retry(request, context)
    return (body["choices"][0]["message"].get("content") or "").strip()


def _call_groq_classify(question, classifier_prompt):
    """A short, label-only Groq call (see _classify_aggregate_intent) --
    same mechanics as _call_groq but a tiny max_tokens budget and no facts
    in the prompt, since the model is picking a word from a closed list, not
    writing a cited answer. temperature=0: confirmed live that the default
    temperature made this genuinely non-deterministic -- the exact same
    question ("biggest invoice") classified correctly once and fell through
    to "nothing recognized" on a separate call. A categorical pick from a
    fixed list should be as stable as this model allows; 0 doesn't
    guarantee perfect determinism (Groq's own docs note sampling can still
    vary slightly at the floor), but it's the most stable setting available
    and markedly better than the unset default."""
    content = _groq_chat(
        [
            {"role": "system", "content": classifier_prompt},
            {"role": "user", "content": question},
        ],
        max_tokens=300,
        temperature=0,
    )
    if not content:
        raise RuntimeError(
            "Réponse vide de Groq lors de la classification (budget de tokens "
            "peut-être consommé par le raisonnement du modèle)"
        )
    return content


def _call_groq(question, faits):
    """The one live network call in the main answer-generation path (see
    _call_groq_classify for the separate, smaller aggregate-routing call)."""
    content = _groq_chat(
        [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"Faits disponibles :\n{_format_facts_for_prompt(faits)}\n\n"
                    f"Question : {question}"
                ),
            },
        ],
        max_tokens=GROQ_MAX_TOKENS,
    )
    if not content:
        raise RuntimeError(
            "Réponse vide de Groq (le budget de tokens a peut-être été "
            "consommé par le raisonnement du modèle)"
        )
    return content


def repondre(question, graph):
    """Full /ask pipeline: fast aggregate pattern match, then entity-anchored
    retrieval, then -- only if neither found anything -- one last attempt at
    classifying the question as a paraphrased aggregate query before giving
    up. The LLM is used twice in this module, for two different jobs that
    must never blur together: _call_groq generates the final cited prose
    answer from facts already gathered deterministically; _classify_aggregate
    _intent only ever picks a label from a closed set, and the number
    actually reported still comes from the same Python handler either way."""
    aggregate = _match_aggregate_query(graph, normalize(question))
    if aggregate is not None:
        return {"question": question, **aggregate}
    entites, faits = _contexte_pour_question(graph, question)
    if entites:
        if not faits:
            return {"question": question, "reponse": NO_FACTS_MESSAGE, "faits_utilises": []}
        reponse = _call_groq(question, faits)
        return {"question": question, "reponse": reponse, "faits_utilises": faits}
    aggregate_via_llm = _match_aggregate_query_via_llm(graph, question)
    if aggregate_via_llm is not None:
        return {"question": question, **aggregate_via_llm}
    return {"question": question, "reponse": NO_ENTITY_MESSAGE, "faits_utilises": []}
