"""Dashboard overview numbers (GET /admin/stats) -- real arithmetic over the
graph, never a model's guess, same principle as every other number in this
codebase. These mirror api/ask.py's AGGREGATE_HANDLERS (same underlying
questions: top payer, most devis, most expensive devis/facture, signed
count, total revenue) but as raw JSON for stat cards instead of French chat
prose -- deliberately NOT imported from api.ask, which returns
chat-shaped {"reponse": str, "faits_utilises": [...]} dicts: re-deriving the
same small computation here keeps this module's only job (clean numbers)
independent of changes to that already-reviewed, test-covered module's
answer-formatting."""


def _devis_amount_cents(data):
    for field in ("amount_cents", "total_ttc_centimes"):
        value = data.get(field)
        if value is not None:
            return value
    return None


def _facture_amount_cents(data):
    return data.get("credit_centimes") if isinstance(data, dict) else None


def compute_stats(graph):
    devis_nodes = [n for n in graph.nodes.values() if n.type == "Devis"]
    client_nodes = [n for n in graph.nodes.values() if n.type == "Client"]
    facture_nodes = [
        n for n in graph.nodes.values()
        if n.type == "Facture" and _facture_amount_cents(n.data) is not None
    ]

    signed = [n for n in devis_nodes if n.data.get("status") == "signed"]
    unknown_status = [n for n in devis_nodes if n.data.get("status") is None]

    priced_devis = [(n, _devis_amount_cents(n.data)) for n in devis_nodes]
    priced_devis = [(n, c) for n, c in priced_devis if c is not None]
    top_devis = max(priced_devis, key=lambda nc: nc[1]) if priced_devis else None

    top_facture = max(facture_nodes, key=lambda n: _facture_amount_cents(n.data)) if facture_nodes else None

    totals_by_client = {}
    counts_by_client = {}
    for devis in devis_nodes:
        for link in graph.links_for(devis.id):
            other = link["other_node"]
            if link["edge"].relation == "CONCERNE" and other and other.type == "Client":
                counts_by_client[other.id] = counts_by_client.get(other.id, 0) + 1
    for facture in facture_nodes:
        for link in graph.links_for(facture.id):
            other = link["other_node"]
            if link["edge"].relation == "CONCERNE_PROBABLEMENT" and other and other.type == "Client":
                totals_by_client[other.id] = totals_by_client.get(other.id, 0) + _facture_amount_cents(facture.data)

    top_payeur_id = max(totals_by_client, key=totals_by_client.get) if totals_by_client else None
    top_payeur = graph.node(top_payeur_id) if top_payeur_id else None
    top_client_devis_id = max(counts_by_client, key=counts_by_client.get) if counts_by_client else None
    top_client_devis = graph.node(top_client_devis_id) if top_client_devis_id else None

    return {
        "nombre_clients": len(client_nodes),
        "nombre_devis": len(devis_nodes),
        "devis_signes": len(signed),
        "devis_statut_inconnu": len(unknown_status),
        "montant_total_facture_cents": sum(_facture_amount_cents(n.data) for n in facture_nodes),
        "nombre_factures": len(facture_nodes),
        "devis_plus_cher": (
            {"id": top_devis[0].id.split(":", 1)[1], "label": top_devis[0].label, "montant_cents": top_devis[1]}
            if top_devis else None
        ),
        "facture_plus_grosse": (
            {
                "piece_ref": top_facture.data.get("piece_ref") or top_facture.data.get("numero_facture"),
                "label": top_facture.label,
                "montant_cents": _facture_amount_cents(top_facture.data),
            }
            if top_facture else None
        ),
        "client_paie_plus": (
            {"label": top_payeur.label, "montant_cents": totals_by_client[top_payeur_id], "confiance": "a_verifier"}
            if top_payeur else None
        ),
        "client_plus_devis": (
            {"label": top_client_devis.label, "nombre_devis": counts_by_client[top_client_devis_id]}
            if top_client_devis else None
        ),
    }
