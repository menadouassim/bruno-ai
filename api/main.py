"""FastAPI app (ticket API-01): JSON routes for devis, factures, price
simulation, and pre-devis validation, on top of the knowledge graph (API-02).

Nothing heavy runs at import time (common rule from plan.md: "Importer un
module ne doit pas lancer un traitement ni appeler une API") -- the graph and
referential are built once, lazily, the first time a route needs them.

Run with: uvicorn api.main:app --reload
Then open http://127.0.0.1:8000/docs for the OpenAPI UI.
"""

import os
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api.ask import DemandeQuestion, repondre
from api.client_links import (
    accepted_at, devis_id_for_token, is_accepted, record_acceptance,
    token_for_devis, using_insecure_dev_secret,
)
from api.graph import build_graph
from api.field_visits import create_field_visit, list_field_visits, validate_field_visit
from api.leads import create_lead, list_leads, mark_lead_traite, validate_lead
from api.models import DecisionPreDevis, DemandeDevis, DemandePrix, LigneDevisDemande, VisiteTerrain
from api.pricing import LigneDemandee, SimulateurPrix
from api.referential import load_referential
from api.pipeline import compute_pipeline
from api.stats import compute_stats

ROOT = Path(__file__).resolve().parents[1]
PREPARED_DIR = ROOT / "data" / "prepared"
REFERENTIAL_PATH = ROOT / "data" / "raw" / "2-Referentiels-Ateliers-Michel.xlsx"

app = FastAPI(title="Ateliers Michel -- API copilote", version="0.1.0")

# The admin dashboard (web/, a separate Next.js dev server locally, a
# deployed Vercel site in production) calls this API from a different
# origin. Locally, `npm run dev` picks whatever port 3000+N is free, and on
# a dev machine running other projects that's rarely actually 3000 -- a
# fixed port here would silently break every call from the browser the
# moment something else is squatting it, so local dev always matches any
# localhost port via regex. In production, ALLOWED_ORIGIN (the real
# deployed frontend's fixed origin, e.g. https://foo.vercel.app) is added
# on top -- set via an env var, not hardcoded, since that URL doesn't exist
# until the frontend is actually deployed.
_allowed_origins = [os.environ["ALLOWED_ORIGIN"]] if os.getenv("ALLOWED_ORIGIN") else []
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",
    allow_methods=["*"],
    allow_headers=["*"],
)

_state = {"graph": None, "simulateur": None}


def _get_graph():
    if _state["graph"] is None:
        _state["graph"] = build_graph(PREPARED_DIR, REFERENTIAL_PATH)
    return _state["graph"]


def _get_simulateur():
    if _state["simulateur"] is None:
        referentiel = load_referential(REFERENTIAL_PATH)
        _state["simulateur"] = SimulateurPrix(referentiel)
    return _state["simulateur"]


@app.exception_handler(HTTPException)
async def json_http_exception_handler(request, exc):
    return JSONResponse(status_code=exc.status_code, content={"erreur": exc.detail})


def _first_present(data, *field_names):
    for field in field_names:
        value = data.get(field)
        if value is not None:
            return value
    return None


@app.get("/devis")
def list_devis():
    """Every devis known to the graph, summarized for a list view (the admin
    dashboard's /admin/devis page) -- full detail stays at GET /devis/{id}.

    Devis nodes come from two sources with different field names
    (devis_2026.json: amount_cents/vat_rate_pct/status/date;
    anciens_devis.json: total_ttc_centimes/taux_tva_pct, no status or date at
    all -- it's historical). Checking both names avoids silently blanking out
    every older devis instead of just the fields it genuinely doesn't have."""
    graph = _get_graph()
    devis = []
    for node in graph.nodes.values():
        if node.type != "Devis":
            continue
        data = node.data
        devis_num = node.id.split(":", 1)[1]
        devis.append({
            "id": devis_num,
            "client": node.label,
            "date": data.get("date"),
            "montant_cents": _first_present(data, "amount_cents", "total_ttc_centimes"),
            "taux_tva_pct": _first_present(data, "vat_rate_pct", "taux_tva_pct"),
            "statut": data.get("status"),
            # Admin-only visibility of the client's own share-link token, so
            # Bruno can copy/send it -- never computed or shown anywhere a
            # client-facing route would expose it to anyone else.
            "client_link_token": token_for_devis(devis_num),
        })
    devis.sort(key=lambda d: d["date"] or "", reverse=True)
    return {"devis": devis, "total": len(devis)}


@app.get("/devis/{devis_id}")
def get_devis(devis_id: str):
    """One devis's own data, as stored by the cleaning pipeline."""
    graph = _get_graph()
    node = graph.node(f"devis:{devis_id}")
    if node is None:
        raise HTTPException(status_code=404, detail=f"Devis '{devis_id}' introuvable")
    return {
        "id": devis_id, "type": node.type, "data": node.data, "source": node.source_file,
        "client_link_token": token_for_devis(devis_id),
    }


def _lien_dict(edge, other, via=None):
    lien = {
        "relation": edge.relation,
        "confiance": edge.confidence,
        "element_lie": {"id": other.id, "type": other.type, "label": other.label} if other else None,
        "source": edge.source_file,
        "note": edge.note,
    }
    if via is not None:
        lien["via"] = {"id": via.id, "type": via.type, "label": via.label}
    return lien


def _devis_liens(graph, devis_id):
    """Shared by the admin and client-facing graph routes: everything linked
    to this devis, and the source of each link -- the API-02 acceptance
    criterion.

    A devis's own edges never include SOUMIS_A_LA_REGLE -- that edge sits one
    hop further out, from the *product* to its TVA/RGE rule, not from the
    devis itself. Without expanding that second hop here, this could show
    *which product* a devis probably contains but never *why a given TVA
    rate applies* -- the actual point of this whole feature. So for every
    ProduitCatalogue this devis links to, its own SOUMIS_A_LA_REGLE edge(s)
    are included too, tagged with "via" naming the product they came
    through -- confidence and source stay the edge's own, nothing is
    upgraded just because it's a second hop."""
    node_id = f"devis:{devis_id}"
    liens = []
    for link in graph.links_for(node_id):
        edge, other = link["edge"], link["other_node"]
        liens.append(_lien_dict(edge, other))
        if other is not None and other.type == "ProduitCatalogue":
            for sub_link in graph.links_for(other.id):
                sub_edge, sub_other = sub_link["edge"], sub_link["other_node"]
                if sub_edge.relation == "SOUMIS_A_LA_REGLE":
                    liens.append(_lien_dict(sub_edge, sub_other, via=other))
    return liens


@app.get("/devis/{devis_id}/graph")
def get_devis_graph(devis_id: str):
    graph = _get_graph()
    if graph.node(f"devis:{devis_id}") is None:
        raise HTTPException(status_code=404, detail=f"Devis '{devis_id}' introuvable")
    return {"devis_id": devis_id, "liens": _devis_liens(graph, devis_id)}


# Allowlist, not a blocklist: a public-facing route should only ever expose
# a field someone deliberately decided is safe for the client to see, so a
# new internal field added later (another commercial note, another QA flag)
# is excluded by default instead of silently leaking. Union of both devis
# source schemas' genuinely client-relevant fields.
CLIENT_SAFE_DEVIS_FIELDS = (
    "date", "city", "ville", "description", "amount_cents", "total_ht_centimes",
    "montant_tva_centimes", "total_ttc_centimes", "vat_rate_pct", "taux_tva_pct",
    "status", "attestation_tva",
)


def _client_safe_devis_data(data):
    return {field: data[field] for field in CLIENT_SAFE_DEVIS_FIELDS if field in data}


@app.get("/client/devis/{token}")
def get_devis_pour_client(token: str):
    """The client-facing view of their own devis, reached only by its
    opaque token (see api/client_links.py) -- never by the real devis id.
    Same "why" links as the admin route (_devis_liens), plus the client's
    own factures (reachable via the shared Client node's own edges) and
    whether they've already accepted via /client/devis/{token}/accepter.

    Returns the exact same generic 404 whether the token is malformed or
    simply unknown -- never distinguishing the two, so this can't be used to
    probe for which tokens exist."""
    graph = _get_graph()
    devis_id = devis_id_for_token(graph, token)
    if devis_id is None:
        raise HTTPException(status_code=404, detail="Lien invalide ou introuvable")
    node = graph.node(f"devis:{devis_id}")
    liens = _devis_liens(graph, devis_id)
    factures = []
    for lien in liens:
        element = lien.get("element_lie")
        if element and element["type"] == "Client":
            for sub_link in graph.links_for(element["id"]):
                sub_other = sub_link["other_node"]
                if sub_link["edge"].relation == "CONCERNE_PROBABLEMENT" and sub_other and sub_other.type == "Facture":
                    sub_data = sub_other.data if isinstance(sub_other.data, dict) else {}
                    factures.append({
                        "label": sub_other.label,
                        "montant_cents": _first_present(sub_data, "credit_centimes", "total_ttc_centimes"),
                        "date": _first_present(sub_data, "date_ecriture", "date_facture"),
                    })
    return {
        "devis_id": devis_id,
        "data": _client_safe_devis_data(node.data),
        "liens": liens,
        "factures": factures,
        "deja_accepte": is_accepted(devis_id),
        "accepte_le": accepted_at(devis_id),
    }


@app.post("/client/devis/{token}/accepter")
def accepter_devis_pour_client(token: str):
    """Records acceptance (see api/client_links.record_acceptance -- the one
    genuinely persistent write in this whole project). Idempotent: accepting
    an already-accepted devis just returns the original timestamp."""
    graph = _get_graph()
    devis_id = devis_id_for_token(graph, token)
    if devis_id is None:
        raise HTTPException(status_code=404, detail="Lien invalide ou introuvable")
    horodatage = record_acceptance(devis_id)
    return {"devis_id": devis_id, "accepte_le": horodatage}


@app.get("/admin/stats")
def get_admin_stats():
    """Dashboard overview numbers for the admin home page -- real
    computation over the graph (api/stats.py), never a model's guess, same
    principle as api/ask.py's aggregate handlers (which these numbers
    mirror, just as raw JSON instead of chat prose)."""
    graph = _get_graph()
    stats = compute_stats(graph)
    stats["avertissement_securite"] = (
        "CLIENT_LINK_SECRET n'est pas défini : les liens clients utilisent "
        "un secret de développement non sécurisé, visible dans le code source."
        if using_insecure_dev_secret() else None
    )
    return stats


@app.get("/admin/pipeline")
def get_admin_pipeline():
    """Every devis grouped by its real status (api/pipeline.py), enriched
    with client-level signals (site-visit notes, installation crew visit,
    invoices) -- the actual business process this data already encodes,
    not a generic funnel invented for the UI."""
    return compute_pipeline(_get_graph())


@app.get("/factures")
def list_factures():
    """List known factures (comptabilite entries always; OCR'd supplier
    invoices only if that JSON was generated -- it needs a Groq API key).

    A facture is never reliably linkable to one specific devis (checked
    against all real data: invoice amounts never equal any single devis
    total -- these look like partial/staged payments) -- only to a client,
    and only a_verifier (name-matched in the accounting label, not an exact
    id). This route surfaces exactly that link and no more, rather than
    implying a devis-level correspondence the data doesn't support."""
    graph = _get_graph()
    factures = []
    for node in graph.nodes.values():
        if node.type != "Facture":
            continue
        client = None
        for link in graph.links_for(node.id):
            other = link["other_node"]
            if link["edge"].relation == "CONCERNE_PROBABLEMENT" and other and other.type == "Client":
                client = {"id": other.id, "label": other.label, "confiance": link["edge"].confidence}
                break
        data = node.data if isinstance(node.data, dict) else {}
        factures.append({
            "id": node.id.split(":", 1)[1],
            "label": node.label,
            # Two source schemas, same as list_devis() above: comptabilite.json
            # uses piece_ref/date_ecriture/credit_centimes; a supplier invoice
            # from factures_fournisseurs.json (groq_invoice_ocr.py's output --
            # absent in this environment, but must not silently blank out if
            # it's ever generated) uses numero_facture/date_facture/
            # total_ttc_centimes instead. _first_present, not `or`: a real
            # montant_cents of 0 must not be treated as missing.
            "piece_ref": _first_present(data, "piece_ref", "numero_facture"),
            "date": _first_present(data, "date_ecriture", "date_facture"),
            "montant_cents": _first_present(data, "credit_centimes", "total_ttc_centimes"),
            "client": client,
            "source": node.source_file,
        })
    factures.sort(key=lambda f: f["date"] or "", reverse=True)
    reponse = {"factures": factures, "total": len(factures)}
    if not (PREPARED_DIR / "factures_fournisseurs.json").exists():
        reponse["avertissement"] = (
            "factures_fournisseurs.json absent : GROQ_API_KEY non fournie lors de "
            "la generation des donnees, les factures fournisseurs scannees ne sont "
            "pas incluses ici (seules les ecritures comptables le sont)."
        )
    return reponse


@app.post("/prix")
def demander_prix(demande: DemandePrix):
    if not demande.lignes:
        raise HTTPException(status_code=400, detail="La demande doit contenir au moins une ligne")
    simulateur = _get_simulateur()
    lignes = [LigneDemandee(reference=l.reference, quantite=l.quantite) for l in demande.lignes]
    return simulateur.simuler(lignes)


@app.post("/ask")
def poser_question(demande: DemandeQuestion):
    """Plain-French question in, grounded answer out (ticket API-03): finds
    which known client/devis/produit the question is about, walks the graph
    around them, and has Groq answer strictly from those facts -- which are
    returned alongside the answer so every claim stays traceable to its
    source, same as the rest of this API."""
    question = demande.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="La question ne peut pas être vide")
    graph = _get_graph()
    try:
        return repondre(question, graph)
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/pre-devis/valider")
def valider_pre_devis(decision: DecisionPreDevis):
    if decision.decision not in ("valide", "rejete"):
        raise HTTPException(
            status_code=400,
            detail="decision doit etre 'valide' ou 'rejete'",
        )
    graph = _get_graph()
    if graph.node(f"devis:{decision.devis_id}") is None:
        raise HTTPException(status_code=404, detail=f"Devis '{decision.devis_id}' introuvable")
    return {
        "devis_id": decision.devis_id,
        "decision": decision.decision,
        "commentaire": decision.commentaire,
        "horodatage": datetime.now(timezone.utc).isoformat(),
        "avertissement": "Decision enregistree dans cette reponse uniquement -- aucun stockage persistant dans cette version.",
    }


@app.post("/leads")
def demander_devis(demande: DemandeDevis):
    """Public, unauthenticated: the actual first step of the real business
    process ("a client visits the website") that had no presence in this
    app at all before -- every other write path here reacts to data that
    already exists somewhere (a client accepting a devis that was already
    created from the business's own spreadsheets). A lead is genuinely new,
    so it needs real validation before being stored (see api/leads.py)."""
    errors = validate_lead(demande.nom, demande.ville, demande.description,
                            demande.telephone, demande.email)
    if errors:
        raise HTTPException(status_code=400, detail=errors)
    return create_lead(demande.nom, demande.ville, demande.description,
                        demande.telephone, demande.email)


@app.get("/admin/leads")
def get_admin_leads():
    """New quote requests from the public form, newest first -- the owner's
    view of the one part of the pipeline that starts before any devis
    exists at all."""
    return {"leads": list_leads()}


@app.post("/admin/leads/{lead_id}/traiter")
def post_admin_lead_traite(lead_id: str):
    lead = mark_lead_traite(lead_id)
    if lead is None:
        raise HTTPException(status_code=404, detail=f"Demande '{lead_id}' introuvable")
    return lead


@app.post("/field-visits")
def creer_visite_terrain(visite: VisiteTerrain):
    """A technician's on-site visit notes (ticket: field/worker-visit
    intake) -- merged by build_graph() into the same NoteChantier
    processing as the static notes_chantier.json source (see api/graph.py
    and api/field_visits.py). Unlike leads, this DOES feed the graph, so
    the cached graph must be invalidated after a successful submission --
    otherwise the admin pipeline/assistant would keep answering from a
    graph built before this visit existed until the process happened to
    restart."""
    errors = validate_field_visit(visite.dossier, visite.notes_libres)
    if errors:
        raise HTTPException(status_code=400, detail=errors)
    record = create_field_visit(
        visite.dossier, visite.notes_libres, visite.etage, visite.ascenseur,
        visite.local_commercial_au_rez_de_chaussee, visite.materiau_existant_a_deposer,
    )
    _state["graph"] = None
    return record


@app.get("/admin/field-visits")
def get_admin_field_visits():
    """Visits submitted through the field form, newest first."""
    return {"visites": list_field_visits()}
