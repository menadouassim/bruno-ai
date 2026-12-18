"""Public lead intake (POST /leads) -- the actual first step of the real
business process ("a client visits the website") that had no presence in
this app at all until now: every other route either reads the business's
existing source spreadsheets or records a decision about data that already
exists (client_links.py's acceptance records). A lead is genuinely new data
with no source file at all, so it needs its own small persistent store --
same data/mutable/ pattern as acceptances, same reason (every other route
in this codebase is a pure function of static source files; a real
incoming request has to actually persist somewhere to mean anything)."""

import json
import re
import threading
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEADS_PATH = ROOT / "data" / "mutable" / "leads.json"

_lock = threading.Lock()


def _normalize(text):
    text = unicodedata.normalize("NFKD", str(text or "").lower())
    return "".join(c for c in text if not unicodedata.combining(c))


# Loose but real validation -- this is the one public, unauthenticated
# write path in the whole project, so it must reject garbage rather than
# silently store it, but it's a quote request, not a security-critical
# form: no need for anything stricter than "looks like an email/phone".
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^[\d\s().+-]{6,}$")


def validate_lead(nom, ville, description, telephone, email):
    errors = {}
    if not nom or not nom.strip():
        errors["nom"] = "Le nom est obligatoire."
    if not ville or not ville.strip():
        errors["ville"] = "La ville est obligatoire."
    if not description or not description.strip():
        errors["description"] = "Merci de décrire le projet."
    elif len(description.strip()) < 10:
        errors["description"] = "Merci de décrire le projet un peu plus précisément."
    has_email = email and EMAIL_RE.match(email.strip())
    has_phone = telephone and PHONE_RE.match(telephone.strip())
    if not has_email and not has_phone:
        errors["contact"] = "Merci de laisser un email ou un téléphone valide pour vous recontacter."
    return errors


def _load_leads():
    if not LEADS_PATH.exists():
        return []
    try:
        return json.loads(LEADS_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []


def create_lead(nom, ville, description, telephone=None, email=None):
    with _lock:
        leads = _load_leads()
        lead_id = f"LEAD-{len(leads) + 1:04d}"
        lead = {
            "id": lead_id,
            "nom": nom.strip(),
            "ville": ville.strip(),
            "description": description.strip(),
            "telephone": (telephone or "").strip() or None,
            "email": (email or "").strip() or None,
            "recu_le": datetime.now(timezone.utc).isoformat(),
            "statut": "nouveau",
        }
        leads.append(lead)
        LEADS_PATH.parent.mkdir(parents=True, exist_ok=True)
        LEADS_PATH.write_text(json.dumps(leads, indent=2, ensure_ascii=False), encoding="utf-8")
        return lead


def list_leads():
    leads = _load_leads()
    return sorted(leads, key=lambda l: l["recu_le"], reverse=True)


def mark_lead_traite(lead_id):
    with _lock:
        leads = _load_leads()
        for lead in leads:
            if lead["id"] == lead_id:
                lead["statut"] = "traite"
                LEADS_PATH.write_text(json.dumps(leads, indent=2, ensure_ascii=False), encoding="utf-8")
                return lead
        return None
