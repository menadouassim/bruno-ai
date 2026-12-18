"""Field/worker-visit intake (POST /field-visits) -- the real second step
of the business process ("a worker goes out to visit them") that had no
app presence at all before: the actual process (read from the n8n workflow
this project studied -- "Agent devis B2C") is a commercial visiting
on-site, taking notes, which get turned into the same NoteChantier records
api/graph.py already builds RGE-rule edges from (see build_graph()'s
notes_chantier block). Those records currently only ever come from static
raw .txt files run through an offline extraction script -- this gives a
technician a way to add one directly, which build_graph() merges in
alongside the static source (see its own updated loading code).

Scoped deliberately to the fields build_graph() actually reads (etage,
ascenseur, local_commercial_au_rez_de_chaussee, and one menuiseries entry's
materiau_existant/depose_note_source) rather than the full rich schema the
raw notes can carry (RAL codes, measurements, per-room breakdowns, etc.) --
nothing downstream consumes those yet, so building form fields for them now
would be unused scope. Anything beyond the structured fields goes in a free
-text notes field, same as how the original paper/phone notes work today."""

import json
import threading
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIELD_VISITS_PATH = ROOT / "data" / "mutable" / "notes_chantier_web.json"

_lock = threading.Lock()


def _load_visits():
    if not FIELD_VISITS_PATH.exists():
        return []
    try:
        return json.loads(FIELD_VISITS_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []


def validate_field_visit(dossier, notes_libres):
    errors = {}
    if not dossier or not dossier.strip():
        errors["dossier"] = "Le nom du dossier/client est obligatoire."
    if not notes_libres or not notes_libres.strip():
        errors["notes_libres"] = "Merci de décrire ce qui a été constaté sur place."
    return errors


def create_field_visit(dossier, notes_libres, etage=None, ascenseur=None,
                        local_commercial_au_rez_de_chaussee=None,
                        materiau_existant_a_deposer=None):
    """Builds a record shaped exactly like a notes_chantier.json entry
    (same field names build_graph() already reads) so merging it in needs
    no special-casing there -- just a second source list."""
    with _lock:
        visits = _load_visits()
        visit_id = f"VISITE-WEB-{len(visits) + 1:04d}"
        # A fabricated but stable, stem-safe path -- build_graph() derives
        # each NoteChantier node's id from Path(source).stem, exactly like
        # it already does for the static file's real paths.
        source = f"data/mutable/notes_chantier_web/{visit_id}.json"
        record = {
            "dossier": dossier.strip(),
            "texte_source": notes_libres.strip(),
            "source": source,
            "recu_le": datetime.now(timezone.utc).isoformat(),
        }
        if etage is not None:
            record["etage"] = etage
        if ascenseur is not None:
            record["ascenseur"] = ascenseur
        if local_commercial_au_rez_de_chaussee is not None:
            record["local_commercial_au_rez_de_chaussee"] = local_commercial_au_rez_de_chaussee
        if materiau_existant_a_deposer:
            record["menuiseries"] = [{
                "materiau_existant": materiau_existant_a_deposer.strip(),
                "depose_note_source": "dépose signalée lors de la visite",
            }]
        visits.append(record)
        FIELD_VISITS_PATH.parent.mkdir(parents=True, exist_ok=True)
        FIELD_VISITS_PATH.write_text(json.dumps(visits, indent=2, ensure_ascii=False), encoding="utf-8")
        return record


def list_field_visits():
    return sorted(_load_visits(), key=lambda v: v.get("recu_le", ""), reverse=True)
