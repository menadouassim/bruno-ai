"""Natural-language Q&A over the knowledge graph (ticket API-03), backed by /ask.

Unlike every other module in this project, this one makes a live network call
(one Groq chat-completion request per /ask call) -- there is no way to answer
free-form French questions deterministically. Everything upstream of that one
call stays exactly as deterministic and sourced as the rest of the codebase:

1. Retrieval (this module, no AI): figure out which known client/devis/produit
   the question is actually about, by substring-matching the question against
   the live graph's own node labels/ids/references (see _find_entities), then
   walk a bounded neighborhood of each match (see _gather_facts) to collect
   the graph's own edges -- each with its relation, confidence and source --
   as the only facts the model is allowed to use.
2. Generation (the one LLM call): Groq is given the numbered fact list and
   told, strictly, to answer only from those facts and to cite fact numbers.

If nothing in the question matches a known entity, this never calls the LLM
with an empty/fabricated context -- see repondre()'s early return.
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


def _call_groq(question, faits):
    """The one live network call in this module. Same approach as
    pipeline/extraction/groq_invoice_ocr.py: plain urllib, the SSL cert
    workaround, and critically the curl User-Agent (Groq's Cloudflare front
    returns 403 without it)."""
    api_key = _groq_api_key()
    if not api_key:
        raise RuntimeError("GROQ_API_KEY n'est pas définie")

    payload = {
        "model": GROQ_MODEL,
        "max_tokens": GROQ_MAX_TOKENS,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"Faits disponibles :\n{_format_facts_for_prompt(faits)}\n\n"
                    f"Question : {question}"
                ),
            },
        ],
    }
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

    content = (body["choices"][0]["message"].get("content") or "").strip()
    if not content:
        raise RuntimeError(
            "Réponse vide de Groq (le budget de tokens a peut-être été "
            "consommé par le raisonnement du modèle)"
        )
    return content


def repondre(question, graph):
    """Full /ask pipeline: deterministic retrieval, then (only if there is
    something to ground an answer in) the one Groq call."""
    entites, faits = _contexte_pour_question(graph, question)
    if not entites:
        return {"question": question, "reponse": NO_ENTITY_MESSAGE, "faits_utilises": []}
    if not faits:
        return {"question": question, "reponse": NO_FACTS_MESSAGE, "faits_utilises": []}
    reponse = _call_groq(question, faits)
    return {"question": question, "reponse": reponse, "faits_utilises": faits}
