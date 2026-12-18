"""Matches devis/ligne free-text descriptions to catalog products using Groq's
LLM, instead of the fixed keyword dictionaries in api/graph.py. Those keyword
dictionaries (CATEGORY_KEYWORDS, MATERIAL_KEYWORDS) can only use category +
material as signal, so they can't tell e.g. "Baie coulissante" from "Baie à
galandage" even though the catalog's own designations spell out the
difference -- an LLM reading both texts resolves it immediately.

Writes data/prepared/llm_devis_matches.json, which api/graph.py loads
optionally (same pattern as factures_fournisseurs.json): absent, it falls
back to the keyword matcher; present, it uses these matches per devis id.

Run with GROQ_API_KEY set (read from the environment, or loaded from .env if
present):
    python3 pipeline/extraction/llm_match_devis_products.py
"""

import hashlib
import json
import os
import re
import ssl
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:  # pipeline/ has no __init__.py, so running this
    sys.path.insert(0, str(ROOT))  # as a plain script needs api/ on sys.path

from api.referential import load_referential
PREPARED_DIR = ROOT / "data" / "prepared"
REFERENTIAL_PATH = ROOT / "data" / "raw" / "2-Referentiels-Ateliers-Michel.xlsx"
OUTPUT_FILE = PREPARED_DIR / "llm_devis_matches.json"
CACHE_FILE = PREPARED_DIR / ".llm_devis_match_cache.json"
API_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = "openai/gpt-oss-120b"

PROMPT_TEMPLATE = """Tu relies une description de devis (menuiserie/fermetures) \
aux produits d'un catalogue. Catalogue (reference | categorie | designation) :
{catalogue}

Description a analyser : "{texte}"

La description peut contenir un seul article ou plusieurs articles distincts \
(separes par une virgule, un point-virgule, ou "et"). Decoupe-la en articles \
distincts si besoin, puis pour CHAQUE article determine s'il correspond a un \
produit du catalogue ci-dessus.

Regles strictes :
- Ne renvoie JAMAIS une reference qui n'est pas listee dans le catalogue \
ci-dessus.
- Si un article ne correspond reellement a aucun produit du catalogue (par \
exemple une prestation comme "pose et depose", ou un produit que le \
catalogue n'a pas, par exemple un volet battant alors que le catalogue n'a \
que des volets roulants), renvoie produit_reference: null pour cet article \
plutot que de forcer une correspondance approximative.
- Donne une raison courte pour chaque article, qu'il y ait correspondance ou \
non, pour qu'un humain puisse verifier ta reponse.

Reponds uniquement avec un objet JSON de cette forme, sans texte autour :
{{"items": [{{"item_text": "...", "produit_reference": "..." ou null, "raison": "..."}}]}}
"""


def _load_dotenv(path):
    """Reads KEY=VALUE lines from .env into the environment, without
    overwriting anything already set -- a few lines instead of a new pip
    dependency, mirroring what groq_invoice_ocr.py expects the caller to
    have already done."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


class GroqProductMatcher:
    def __init__(self, catalogue_text, valid_references, api_key=None, model=MODEL):
        self.catalogue_text = catalogue_text
        self.valid_references = valid_references
        self.api_key = api_key or os.getenv("GROQ_API_KEY")
        self.model = model

    def _post(self, payload):
        if not self.api_key:
            raise RuntimeError("Set GROQ_API_KEY before calling Groq")
        request = Request(
            API_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "User-Agent": "curl/8.7.1",
            },
            method="POST",
        )
        ca_file = Path("/etc/ssl/cert.pem")
        if ssl.get_default_verify_paths().cafile is None and ca_file.is_file():
            context = ssl.create_default_context(cafile=str(ca_file))
        else:
            context = ssl.create_default_context()
        for attempt in range(6):
            try:
                with urlopen(request, timeout=60, context=context) as response:
                    return json.load(response)
            except HTTPError as exc:
                detail = exc.read().decode("utf-8", errors="replace")[:300]
                if exc.code == 429 and attempt < 5:
                    retry_after = exc.headers.get("Retry-After")
                    match = re.search(r"try again in ([\d.]+)s", detail, re.I)
                    delay = float(retry_after) if retry_after else float(match.group(1)) if match else 30.0
                    delay = min(max(delay + 1, 1), 90)
                    print(f"Groq rate limit: retrying in {delay:.0f}s", flush=True)
                    time.sleep(delay)
                    continue
                raise RuntimeError(f"Groq returned HTTP {exc.code}: {detail}") from exc
            except URLError as exc:
                raise RuntimeError(f"Groq request failed: {exc.reason}") from exc

    def match(self, texte):
        """Calls Groq for one description/designation text and returns a
        validated list of {item_text, produit_reference, raison} dicts.
        Never returns a reference the catalog doesn't actually have -- an
        invented or hallucinated reference is dropped (null) rather than
        trusted, on top of the prompt already telling the model not to."""
        # Reasoning model: "reasoning" tokens are spent before "content" --
        # too low a budget can come back with an empty answer (Groq then
        # rejects it as invalid JSON, HTTP 400 "json_validate_failed" with an
        # empty failed_generation -- confirmed live on a handful of real
        # descriptions even at max_tokens=1000). Retried with a growing
        # budget instead of failing the whole run on one description.
        last_error = None
        for max_tokens in (1000, 2000, 4000):
            payload = {
                "model": self.model,
                "temperature": 0,
                "max_tokens": max_tokens,
                "response_format": {"type": "json_object"},
                "messages": [{"role": "user", "content": PROMPT_TEMPLATE.format(
                    catalogue=self.catalogue_text, texte=texte,
                )}],
            }
            try:
                response = self._post(payload)
                content = response["choices"][0]["message"]["content"]
                result = json.loads(content)
            except (RuntimeError, KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
                last_error = exc
                print(f"  retrying with max_tokens={max_tokens * 2} after: {exc}", flush=True)
                continue
            return self._validate(result)
        raise ValueError(f"Groq never returned valid JSON items for: {texte!r}") from last_error

    def _validate(self, result):
        if not isinstance(result, dict) or not isinstance(result.get("items"), list):
            raise ValueError("Groq response must be an object with an 'items' list")
        items = []
        for raw_item in result["items"]:
            if not isinstance(raw_item, dict):
                continue
            reference = raw_item.get("produit_reference")
            if reference is not None and reference not in self.valid_references:
                reference = None  # hallucinated/invalid reference -- never trusted
            items.append({
                "item_text": str(raw_item.get("item_text", "")),
                "produit_reference": reference,
                "raison": str(raw_item.get("raison", "")),
            })
        return items


def _catalogue_text(produits):
    return "\n".join(f"{p.reference} | {p.categorie} | {p.designation}" for p in produits)


def _text_hash(texte):
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()


def main():
    _load_dotenv(ROOT / ".env")
    referentiel = load_referential(REFERENTIAL_PATH)
    valid_references = {p.reference for p in referentiel.produits}
    matcher = GroqProductMatcher(_catalogue_text(referentiel.produits), valid_references)

    cache = {}
    if CACHE_FILE.exists():
        cache = json.loads(CACHE_FILE.read_text(encoding="utf-8"))

    def matched_items(texte, source_file):
        """Content-hash cache: re-running this script never re-calls Groq for
        text it has already matched, since each call costs money."""
        key = _text_hash(texte)
        if key not in cache:
            if not matcher.api_key:
                raise SystemExit("GROQ_API_KEY is required for a live extraction")
            cache[key] = matcher.match(texte)
            CACHE_FILE.write_text(json.dumps(cache, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return [dict(item, source_file=source_file) for item in cache[key]]

    output = {}

    devis_path = PREPARED_DIR / "devis_2026.json"
    if devis_path.exists():
        devis_data = json.loads(devis_path.read_text(encoding="utf-8"))
        for index, quote in enumerate(devis_data["quotes"], 1):
            items = matched_items(quote["description"], quote["source_file"])
            output.setdefault(quote["quote_id"], {"items": []})["items"].extend(items)
            print(f"devis_2026 {index}/{len(devis_data['quotes'])}: {quote['quote_id']}", flush=True)

    anciens_path = PREPARED_DIR / "anciens_devis.json"
    if anciens_path.exists():
        anciens_data = json.loads(anciens_path.read_text(encoding="utf-8"))
        lignes = anciens_data["lignes"]
        for index, ligne in enumerate(lignes, 1):
            items = matched_items(ligne["designation"], ligne["fichier_source"])
            output.setdefault(ligne["numero_devis"], {"items": []})["items"].extend(items)
            print(f"anciens_devis {index}/{len(lignes)}: {ligne['numero_devis']}", flush=True)

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(output)} devis to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
