"""Opaque per-devis client links (no login system exists in this project):
a client reaches their own devis via an unguessable token in the URL, never
by its real id. Two things live here: generating/verifying that token, and
the one genuinely new persistent-write capability in this whole codebase --
recording that a client accepted their quote.

Every other route in this project computes everything fresh from the raw
source files every time (build_graph() is a pure function of its inputs --
see api/graph.py's own docstring). An acceptance has to actually persist
somewhere to mean anything beyond a single request/response, so it's kept
in its own small file under data/ (already fully gitignored at the repo
root, so this never gets committed, same as every other prepared/raw file),
deliberately NOT folded into build_graph() or the graph itself -- the graph
stays a pure read of the source data; this is the one place state is
written."""

import hashlib
import hmac
import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = ROOT / ".env"
ACCEPTATIONS_PATH = ROOT / "data" / "mutable" / "acceptations_client.json"

# A hackathon/demo secret, not a production one -- loud on purpose rather
# than silently insecure. Set CLIENT_LINK_SECRET in .env for anything that
# needs real unguessability; this fallback is stable across restarts (so
# links don't break every time the server restarts) but is NOT secret.
_INSECURE_DEV_SECRET = "dev-only-insecure-secret-set-CLIENT_LINK_SECRET-in-.env"

_lock = threading.Lock()


def _ensure_env_loaded(_state={"done": False}):
    """Same minimal .env reader as api/ask.py's _ensure_env_loaded -- not
    imported from there to avoid a cross-import for one tiny function, but
    identical in behavior."""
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


def _secret():
    _ensure_env_loaded()
    secret = os.getenv("CLIENT_LINK_SECRET")
    if not secret:
        return _INSECURE_DEV_SECRET
    return secret


def using_insecure_dev_secret():
    """True when CLIENT_LINK_SECRET isn't set -- surfaced in the admin API
    response so this is visible instead of a silent security gap."""
    return _secret() == _INSECURE_DEV_SECRET


def token_for_devis(devis_id):
    """Deterministic, not stored anywhere: HMAC-SHA256 of the devis id under
    the server's secret, truncated to 16 hex chars (64 bits -- not
    brute-forceable by guessing, plenty for a link that's only ever shared
    by direct URL, not short enough to type by hand on purpose)."""
    digest = hmac.new(_secret().encode("utf-8"), devis_id.encode("utf-8"), hashlib.sha256)
    return digest.hexdigest()[:16]


def devis_id_for_token(graph, token):
    """No reverse index is stored (HMAC isn't invertible) -- at this
    dataset's size (~100 devis), recomputing every known devis's token and
    comparing is instant and needs no extra storage. hmac.compare_digest,
    not ==, so this doesn't leak timing information about how much of the
    token matched."""
    for node in graph.nodes.values():
        if node.type != "Devis":
            continue
        devis_id = node.id.split(":", 1)[1]
        if hmac.compare_digest(token_for_devis(devis_id), token):
            return devis_id
    return None


def _load_acceptations():
    if not ACCEPTATIONS_PATH.exists():
        return {}
    try:
        return json.loads(ACCEPTATIONS_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def is_accepted(devis_id):
    return devis_id in _load_acceptations()


def accepted_at(devis_id):
    return _load_acceptations().get(devis_id, {}).get("accepte_le")


def record_acceptance(devis_id):
    """Idempotent: accepting an already-accepted devis just confirms the
    original timestamp rather than erroring or overwriting it -- a client
    reloading or double-clicking "accepter" must never look like a problem."""
    with _lock:
        acceptations = _load_acceptations()
        if devis_id not in acceptations:
            acceptations[devis_id] = {"accepte_le": datetime.now(timezone.utc).isoformat()}
            ACCEPTATIONS_PATH.parent.mkdir(parents=True, exist_ok=True)
            ACCEPTATIONS_PATH.write_text(json.dumps(acceptations, indent=2), encoding="utf-8")
        return acceptations[devis_id]["accepte_le"]
