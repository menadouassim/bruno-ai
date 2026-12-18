"""The owner's pipeline view (GET /admin/pipeline): where every devis
actually sits in the real business process, grouped by its real status --
not a generic CRM funnel invented for this project, the actual stages this
business's own spreadsheet already tracks (devis_2026.json's status/
raw_status columns).

Each devis card is enriched with three client-level signals -- whether that
client has a NoteChantier (site-visit notes, taken before quoting), a
Chantier/pose (the installation crew's visit, after signing), and a Facture
(money received) -- using the exact same edges the rest of this codebase
already relies on (CONCERNE, CONCERNE_PROBABLEMENT, POUR). These are
client-level facts, not devis-level ones (the same honesty rule as the
client portal's own invoice list): a signal here means "this client has
one of these somewhere", never "this exact devis has one"."""

STATUS_COLUMNS = [
    ("pending", "En attente"),
    ("sent", "Envoyé"),
    ("follow_up", "Relancé"),
    ("signed", "Signé"),
    ("lost", "Perdu"),
    ("redo", "À refaire"),
    # Not a real pipeline stage -- a missing/blank status field in the
    # source spreadsheet. Kept separate from "pending" on purpose: merging
    # a genuine status with a data gap would hide the gap.
    (None, "Statut inconnu"),
]


def _client_of(graph, node_id):
    for link in graph.links_for(node_id):
        other = link["other_node"]
        if link["edge"].relation == "CONCERNE" and other and other.type == "Client":
            return other
    return None


def _client_signals(graph, client_id):
    has_note, has_chantier, has_facture = False, False, False
    for link in graph.links_for(client_id):
        other = link["other_node"]
        relation = link["edge"].relation
        if other is None:
            continue
        if other.type == "NoteChantier" and relation == "CONCERNE_PROBABLEMENT":
            has_note = True
        elif other.type == "Chantier" and relation == "POUR":
            has_chantier = True
        elif other.type == "Facture" and relation == "CONCERNE_PROBABLEMENT":
            has_facture = True
    return {"a_une_note_visite": has_note, "a_un_chantier": has_chantier, "a_une_facture": has_facture}


def _devis_amount_cents(data):
    for field in ("amount_cents", "total_ttc_centimes"):
        value = data.get(field)
        if value is not None:
            return value
    return None


def compute_pipeline(graph):
    cards_by_status = {status: [] for status, _ in STATUS_COLUMNS}
    for node in graph.nodes.values():
        if node.type != "Devis":
            continue
        status = node.data.get("status")
        client = _client_of(graph, node.id)
        card = {
            "id": node.id.split(":", 1)[1],
            "client": client.label if client else node.label,
            "montant_cents": _devis_amount_cents(node.data),
            "date": node.data.get("date"),
            **(_client_signals(graph, client.id) if client else
               {"a_une_note_visite": False, "a_un_chantier": False, "a_une_facture": False}),
        }
        cards_by_status.setdefault(status, []).append(card)

    for cards in cards_by_status.values():
        cards.sort(key=lambda c: c["date"] or "", reverse=True)

    columns = [
        {"statut": status, "titre": titre, "devis": cards_by_status.get(status, [])}
        for status, titre in STATUS_COLUMNS
    ]
    # Defensive, not expected to ever fire against real current data (every
    # real status/None value is in STATUS_COLUMNS, confirmed against the
    # real devis_2026.json) -- but a status value not in STATUS_COLUMNS must
    # still show up somewhere rather than silently vanish if the source
    # spreadsheet ever adds a new one.
    known_statuses = {status for status, _ in STATUS_COLUMNS}
    unknown = {s: cards for s, cards in cards_by_status.items() if s not in known_statuses}
    if unknown:
        columns.append({
            "statut": "autre", "titre": "Autre (nouveau statut non reconnu)",
            "devis": [card for cards in unknown.values() for card in cards],
        })

    return {"colonnes": columns}
