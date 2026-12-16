"""Read supplier invoice images with Groq Vision and return validated JSON.

Run with GROQ_API_KEY set:
    python3 pipeline/extraction/groq_invoice_ocr.py
"""

import base64
import json
import os
import re
import ssl
import time
from datetime import date
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[2]
INPUT_DIR = ROOT / "data" / "raw" / "03-Factures-fournisseurs-scannees"
OUTPUT_FILE = ROOT / "data" / "prepared" / "factures_fournisseurs.json"
CACHE_FILE = ROOT / "data" / "prepared" / ".groq_invoice_cache.json"
API_URL = "https://api.groq.com/openai/v1/chat/completions"

REFERENCES = {
    "FENPVC2V": "FEN-PVC-2V",
    "PFPVC": "PF-PVC",
    "FENBOIS2V": "FEN-BOIS-2V",
    "FENALU1V": "FEN-ALU-1V",
    "VRELEC": "VR-ELEC",
    "VBBOIS": "VB-BOIS",
    "BAIEALU240": "BAIE-ALU-240",
}

PROMPT = """Read this supplier invoice image. Return one JSON object with exactly these keys:
invoice_number, supplier, date, total_ht_cents, vat_rate_pct, vat_cents,
total_ttc_cents, lines. Each item in lines has reference, description, quantity,
unit_price_ht_cents. Use integer cents for money and YYYY-MM-DD for the date.
Use null when a field is unreadable. Copy references and amounts from the image.
Do not calculate or invent missing fields. Return JSON only."""


class GroqInvoiceExtractor:
    def __init__(self, api_key=None, model="qwen/qwen3.8-27b"):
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

    def extract(self, image_path):
        image_path = Path(image_path)
        if image_path.suffix.lower() not in (".jpg", ".jpeg", ".png"):
            raise ValueError("Expected a JPG or PNG image")
        image_bytes = image_path.read_bytes()
        if len(image_bytes) > 20 * 1024 * 1024:
            raise ValueError("Image exceeds the Groq 20 MB limit")
        media_type = "image/png" if image_path.suffix.lower() == ".png" else "image/jpeg"
        encoded = base64.b64encode(image_bytes).decode("ascii")
        payload = {
            "model": self.model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": PROMPT},
                {"type": "image_url", "image_url": {"url": f"data:{media_type};base64,{encoded}"}},
            ]}],
        }
        response = self._post(payload)
        try:
            result = json.loads(response["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise ValueError("Groq response did not contain a JSON invoice") from exc
        return self._validate(result, image_path.name)

    @staticmethod
    def _validate(result, source_file):
        if not isinstance(result, dict):
            raise ValueError("Invoice must be a JSON object")
        required = ("invoice_number", "supplier", "date", "total_ht_cents",
                    "vat_rate_pct", "vat_cents", "total_ttc_cents", "lines")
        missing = [field for field in required if field not in result]
        if missing:
            raise ValueError(f"Missing invoice fields: {', '.join(missing)}")
        for field in ("invoice_number", "supplier", "date"):
            if result[field] is not None and not isinstance(result[field], str):
                raise ValueError(f"{field} must be a string or null")
        if result["date"] is not None:
            try:
                date.fromisoformat(result["date"])
            except ValueError as exc:
                raise ValueError("date must be YYYY-MM-DD") from exc
        for field in ("total_ht_cents", "vat_cents", "total_ttc_cents"):
            if result[field] is not None and (type(result[field]) is not int or result[field] < 0):
                raise ValueError(f"{field} must be nonnegative integer cents or null")
        if result["vat_rate_pct"] is not None and (type(result["vat_rate_pct"]) not in (int, float) or result["vat_rate_pct"] < 0):
            raise ValueError("vat_rate_pct must be a nonnegative number or null")
        if not isinstance(result["lines"], list):
            raise ValueError("lines must be an array")
        for number, line in enumerate(result["lines"], 1):
            if not isinstance(line, dict):
                raise ValueError(f"line {number} must be an object")
            for field in ("reference", "description", "quantity", "unit_price_ht_cents"):
                if field not in line:
                    raise ValueError(f"line {number} missing {field}")
            if line["reference"] is not None and not isinstance(line["reference"], str):
                raise ValueError(f"line {number} reference must be text or null")
            if not isinstance(line["description"], str):
                raise ValueError(f"line {number} description must be text")
            for field in ("quantity", "unit_price_ht_cents"):
                if line[field] is not None and (type(line[field]) is not int or line[field] < 0):
                    raise ValueError(f"line {number} {field} must be a nonnegative integer or null")

        warnings = []
        if any(result[field] is None for field in required if field != "lines"):
            warnings.append("invoice_field_unreadable")
        if any(line["quantity"] is None or line["unit_price_ht_cents"] is None for line in result["lines"]):
            warnings.append("line_field_unreadable")
        if result["total_ht_cents"] is not None and all(
            line["quantity"] is not None and line["unit_price_ht_cents"] is not None
            for line in result["lines"]
        ):
            line_total = sum(line["quantity"] * line["unit_price_ht_cents"] for line in result["lines"])
            if abs(line_total - result["total_ht_cents"]) > 2:
                warnings.append("line_total_differs_from_invoice")
        if all(result[field] is not None for field in ("total_ht_cents", "vat_cents", "total_ttc_cents")):
            if abs(result["total_ht_cents"] + result["vat_cents"] - result["total_ttc_cents"]) > 2:
                warnings.append("invoice_total_differs_from_ht_plus_vat")
        return {field: result[field] for field in required} | {"source_file": source_file, "warnings": warnings}


def normaliser_reference(reference):
    if reference is None:
        return None
    cle = re.sub(r"[^A-Z0-9]", "", reference.upper())
    return REFERENCES.get(cle, reference.strip().upper())


def preparer_factures(invoices):
    factures, lignes = [], []
    for invoice in invoices:
        factures.append({
            "numero_facture": invoice["invoice_number"],
            "fournisseur": invoice["supplier"],
            "date_facture": invoice["date"],
            "total_ht_centimes": invoice["total_ht_cents"],
            "taux_tva_pct": invoice["vat_rate_pct"],
            "montant_tva_centimes": invoice["vat_cents"],
            "total_ttc_centimes": invoice["total_ttc_cents"],
            "points_a_verifier": invoice["warnings"],
            "fichier_source": invoice["source_file"],
        })
        for line in invoice["lines"]:
            quantity, unit_price = line["quantity"], line["unit_price_ht_cents"]
            lignes.append({
                "numero_facture": invoice["invoice_number"],
                "reference_source": line["reference"],
                "reference_produit": normaliser_reference(line["reference"]),
                "designation": line["description"],
                "quantite": quantity,
                "prix_unitaire_ht_centimes": unit_price,
                "montant_ligne_ht_calcule_centimes": (
                    quantity * unit_price if quantity is not None and unit_price is not None else None
                ),
                "fichier_source": invoice["source_file"],
            })
    return {"donnees_fictives": True, "methode_extraction": "groq_vision", "factures": factures, "lignes": lignes}


def main():
    extractor = GroqInvoiceExtractor()
    images = sorted(INPUT_DIR.glob("*.jpg"))
    if len(images) != 6:
        raise ValueError(f"Expected 6 supplier invoice JPGs, found {len(images)} in {INPUT_DIR}")
    invoices = []
    if CACHE_FILE.exists():
        invoices = json.loads(CACHE_FILE.read_text(encoding="utf-8"))["invoices"]
    processed = {invoice["source_file"] for invoice in invoices}
    if len(processed) != len(invoices) or not processed.issubset({path.name for path in images}):
        raise ValueError("The existing output contains an invoice from a different image set")
    numbers = [invoice["invoice_number"] for invoice in invoices if invoice["invoice_number"] is not None]
    if len(numbers) != len(set(numbers)):
        raise ValueError("The same invoice number was extracted from multiple images")
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    for path in images:
        if path.name in processed:
            continue
        if not extractor.api_key:
            raise SystemExit("GROQ_API_KEY is required for a live extraction")
        invoice = extractor.extract(path)
        if invoice["invoice_number"] is not None and invoice["invoice_number"] in numbers:
            raise ValueError("The same invoice number was extracted from multiple images")
        invoices.append(invoice)
        if invoice["invoice_number"] is not None:
            numbers.append(invoice["invoice_number"])
        CACHE_FILE.write_text(json.dumps({"invoices": invoices}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Extracted {len(invoices)}/{len(images)}: {path.name}", flush=True)
    OUTPUT_FILE.write_text(json.dumps(preparer_factures(invoices), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    CACHE_FILE.unlink(missing_ok=True)
    print(f"Prepared {len(invoices)} invoices to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
