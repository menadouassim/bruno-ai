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
from api.graph import build_graph
from api.models import DecisionPreDevis, DemandePrix, LigneDevisDemande
from api.pricing import LigneDemandee, SimulateurPrix
from api.referential import load_referential

ROOT = Path(__file__).resolve().parents[1]
PREPARED_DIR = ROOT / "data" / "prepared"
REFERENTIAL_PATH = ROOT / "data" / "raw" / "2-Referentiels-Ateliers-Michel.xlsx"

app = FastAPI(title="Ateliers Michel -- API copilote", version="0.1.0")

# The admin dashboard (web/, a separate Next.js dev server) calls this API
# from a different origin. `npm run dev` picks whatever port 3000+N is free,
# and on a dev machine running other projects that's rarely actually 3000 --
# a fixed port here would silently break every call from the browser the
# moment something else is squatting it. Regex-match any localhost port for
# local dev; a real deploy should replace this with the actual deployed
# frontend's fixed origin instead.
app.add_middleware(
    CORSMiddleware,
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
        devis.append({
            "id": node.id.split(":", 1)[1],
            "client": node.label,
            "date": data.get("date"),
            "montant_cents": _first_present(data, "amount_cents", "total_ttc_centimes"),
            "taux_tva_pct": _first_present(data, "vat_rate_pct", "taux_tva_pct"),
            "statut": data.get("status"),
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
    return {"id": devis_id, "type": node.type, "data": node.data, "source": node.source_file}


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


@app.get("/devis/{devis_id}/graph")
def get_devis_graph(devis_id: str):
    """Everything linked to this devis, and the source of each link --
    the API-02 acceptance criterion, exposed over HTTP.

    A devis's own edges never include SOUMIS_A_LA_REGLE -- that edge sits one
    hop further out, from the *product* to its TVA/RGE rule, not from the
    devis itself. Without expanding that second hop here, this route could
    show *which product* a devis probably contains but never *why a given
    TVA rate applies* -- the actual point of this whole feature. So for
    every ProduitCatalogue this devis links to, its own SOUMIS_A_LA_REGLE
    edge(s) are included too, tagged with "via" naming the product they
    came through -- confidence and source stay the edge's own, nothing is
    upgraded just because it's a second hop."""
    graph = _get_graph()
    node_id = f"devis:{devis_id}"
    if graph.node(node_id) is None:
        raise HTTPException(status_code=404, detail=f"Devis '{devis_id}' introuvable")
    liens = []
    for link in graph.links_for(node_id):
        edge, other = link["edge"], link["other_node"]
        liens.append(_lien_dict(edge, other))
        if other is not None and other.type == "ProduitCatalogue":
            for sub_link in graph.links_for(other.id):
                sub_edge, sub_other = sub_link["edge"], sub_link["other_node"]
                if sub_edge.relation == "SOUMIS_A_LA_REGLE":
                    liens.append(_lien_dict(sub_edge, sub_other, via=other))
    return {"devis_id": devis_id, "liens": liens}


@app.get("/factures")
def list_factures():
    """List known factures (comptabilite entries always; OCR'd supplier
    invoices only if that JSON was generated -- it needs a Groq API key)."""
    graph = _get_graph()
    factures = [
        {"id": n.id, "type": n.type, "source": n.source_file}
        for n in graph.nodes.values() if n.type == "Facture"
    ]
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
