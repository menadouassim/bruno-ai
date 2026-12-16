"""Extraire les PDF de devis dans data/extracted/anciens_devis.json."""

from decimal import Decimal, InvalidOperation
from pathlib import Path
import json
import re

import pdfplumber


ROOT_DIR = Path(__file__).resolve().parents[2]
INPUT_DIR = ROOT_DIR / "data" / "raw" / "04-Devis-anciens"
OUTPUT_DIR = ROOT_DIR / "data" / "extracted"
OUTPUT_JSON = OUTPUT_DIR / "anciens_devis.json"


def euros_to_cents(value):
    return int(Decimal(str(value)) * 100) if value is not None else None


def extract_text_pdf(pdf_path):
    with pdfplumber.open(pdf_path) as pdf:
        return "\n".join(page.extract_text(layout=True) or "" for page in pdf.pages)


def clean_amount(value):
    """Convertir euros, espaces et virgules sans perdre les centimes."""
    if value is None or value.strip() == "-":
        return None
    raw = re.sub(r"[\s\u00a0\u202f€]", "", value)
    if "," in raw and "." in raw:
        raw = raw.replace(".", "").replace(",", ".")
    else:
        raw = raw.replace(",", ".")
    try:
        return Decimal(raw).quantize(Decimal("0.01"))
    except InvalidOperation as exc:
        raise ValueError(f"Montant illisible : {value!r}") from exc


def required_match(pattern, text, field):
    match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
    if match is None:
        raise ValueError(f"Champ obligatoire introuvable : {field}")
    return match


def extract_devis(pdf_path):
    """Lire les données du contenu du PDF ; ne jamais déduire le client du nom du fichier."""
    text = extract_text_pdf(pdf_path)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    number = required_match(r"\bDEVIS\s+n[°o]\s*([\w/-]+)", text, "numéro de devis").group(1)
    client_index = next((i for i, line in enumerate(lines) if re.search(r"\bClient\s*:", line, re.I)), None)
    if client_index is None or client_index + 1 >= len(lines):
        raise ValueError("Client ou ville introuvable")
    client = re.split(r"\bClient\s*:", lines[client_index], maxsplit=1, flags=re.I)[1].strip()
    ville = lines[client_index + 1]
    total_index = next((i for i, line in enumerate(lines) if re.match(r"Total\s+HT\b", line, re.I)), None)
    if total_index is None:
        raise ValueError("Total HT introuvable")

    total_ht = clean_amount(required_match(r"^Total\s+HT\s+([\d., ]+)\s*€?$", lines[total_index], "total HT").group(1))
    vat_line = next((line for line in lines[total_index + 1:] if line.upper().startswith("TVA ")), "")
    vat = required_match(r"^TVA\s+([\d.,]+)\s*%\s+([\d., ]+)\s*€?$", vat_line, "TVA")
    rate = Decimal(vat.group(1).replace(",", "."))
    vat_amount = clean_amount(vat.group(2))
    ttc_line = next((line for line in lines[total_index + 1:] if line.upper().startswith("TTC ")), "")
    total_ttc = clean_amount(required_match(r"^TTC\s+([\d., ]+)\s*€?$", ttc_line, "total TTC").group(1))
    attestation = "Non fournie" if "NON FOURNIE" in text.upper() else "Non précisée"

    products = []
    for line in lines[client_index + 2:total_index]:
        # Le prix est isolé de la désignation par au moins deux espaces.
        match = re.fullmatch(r"(.+?)\s{2,}([\d.,\s]+\s*€|-)", line)
        if match is None:
            raise ValueError(f"Ligne de détail non reconnue : {line!r}")
        label, raw_amount = match.groups()
        amount = clean_amount(raw_amount)
        product = re.fullmatch(r"(\d+)\s*x\s+(.+)", label, re.I)
        if product:
            qty = int(product.group(1))
            if qty == 0:
                raise ValueError(f"Quantité nulle : {line!r}")
            designation, kind = product.group(2).strip(), "Produit"
            unit_price = (amount / qty).quantize(Decimal("0.01")) if amount is not None else None
        elif label.lower().startswith("pose"):
            qty, unit_price = None, None
            designation, kind = label.strip(), "Prestation"
        else:
            raise ValueError(f"Type de ligne non reconnu : {line!r}")
        products.append({
            "numero_devis": number, "client": client, "ville": ville,
            "type_ligne": kind, "designation": designation, "quantite": qty,
            "prix_unitaire_ht": float(unit_price) if unit_price is not None else None,
            "montant_ht": float(amount) if amount is not None else None,
            "taux_tva": float(rate), "fichier_source": pdf_path.name,
        })

    quote = {
        "numero_devis": number, "client": client, "ville": ville,
        "total_ht": float(total_ht), "taux_tva": float(rate),
        "montant_tva": float(vat_amount), "total_ttc": float(total_ttc),
        "attestation_tva": attestation, "fichier_source": pdf_path.name,
    }
    return quote, products


def main():
    if not INPUT_DIR.is_dir():
        raise FileNotFoundError(f"Dossier source introuvable : {INPUT_DIR}")
    pdf_files = sorted(INPUT_DIR.glob("*.pdf"))
    if not pdf_files:
        raise FileNotFoundError(f"Aucun PDF dans {INPUT_DIR}")

    all_quotes, all_products = [], []
    for path in pdf_files:
        try:
            quote, products = extract_devis(path)
        except Exception as exc:
            raise ValueError(f"Erreur dans {path.name} : {exc}") from exc
        all_quotes.append(quote)
        all_products.extend(products)
        print(f"{path.name} : {quote['numero_devis']}, {len(products)} lignes")
    ids = [quote["numero_devis"] for quote in all_quotes]
    if len(ids) != len(set(ids)):
        raise ValueError("Numéro de devis présent dans plusieurs PDF")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    json_quotes = [{
        "numero_devis": quote["numero_devis"], "client": quote["client"],
        "ville": quote["ville"], "total_ht_centimes": euros_to_cents(quote["total_ht"]),
        "taux_tva_pct": quote["taux_tva"],
        "montant_tva_centimes": euros_to_cents(quote["montant_tva"]),
        "total_ttc_centimes": euros_to_cents(quote["total_ttc"]),
        "attestation_tva": quote["attestation_tva"],
        "fichier_source": quote["fichier_source"],
    } for quote in all_quotes]
    json_lines = [{
        "numero_devis": line["numero_devis"], "type_ligne": line["type_ligne"],
        "designation": line["designation"], "quantite": line["quantite"],
        "prix_unitaire_ht_centimes": euros_to_cents(line["prix_unitaire_ht"]),
        "montant_ht_centimes": euros_to_cents(line["montant_ht"]),
        "fichier_source": line["fichier_source"],
    } for line in all_products]
    OUTPUT_JSON.write_text(json.dumps({
        "donnees_fictives": True, "devis": json_quotes, "lignes": json_lines,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(all_quotes)} devis et {len(all_products)} lignes exportés : {OUTPUT_JSON}")


if __name__ == "__main__":
    main()
