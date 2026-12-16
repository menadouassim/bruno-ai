"""Extraire les six factures JPG scannées par OCR vers un fichier JSON.

Prérequis : Tesseract installé et accessible dans le PATH, dépendances de
requirements.txt. Exécution : python3 pipeline/extraction/extract_factures_fournisseurs.py
"""

from decimal import Decimal, InvalidOperation
from pathlib import Path
from datetime import datetime
import csv
import json
import re
import subprocess
import tempfile

from PIL import Image


ROOT_DIR = Path(__file__).resolve().parents[2]
INPUT_DIR = ROOT_DIR / "data" / "raw" / "03-Factures-fournisseurs-scannees"
OUTPUT_DIR = ROOT_DIR / "data" / "extracted"
OUTPUT_JSON = OUTPUT_DIR / "factures_fournisseurs.json"


def euros_to_cents(value):
    return int(Decimal(str(value)) * 100) if value is not None else None


def ocr(path, *options):
    result = subprocess.run(
        ["tesseract", str(path), "stdout", *options],
        text=True, capture_output=True, check=True,
    )
    return result.stdout


def amount(raw):
    """Convertir une somme OCR avec virgule décimale en euros."""
    value = re.sub(r"[\s\u00a0\u202f€]", "", raw)
    if "," in value and "." in value:
        value = value.replace(".", "")
    value = value.replace(",", ".")
    try:
        return Decimal(value).quantize(Decimal("0.01"))
    except InvalidOperation as exc:
        raise ValueError(f"Montant illisible : {raw!r}") from exc


def required(pattern, text, field):
    match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
    if match is None:
        raise ValueError(f"Champ introuvable par OCR : {field}")
    return match


def quantity_from_crop(path, price):
    """Relire le mot juste à gauche du prix quand l'OCR général rate la quantité."""
    data = list(csv.DictReader(ocr(path, "tsv").splitlines(), delimiter="\t"))
    for i, word in enumerate(data):
        if word.get("text", "").strip() != price:
            continue
        line_id = tuple(word[k] for k in ("page_num", "block_num", "par_num", "line_num"))
        candidates = [w for w in data[:i] if tuple(w[k] for k in ("page_num", "block_num", "par_num", "line_num")) == line_id]
        if not candidates:
            continue
        token = candidates[-1]
        x, y, width, height = (int(token[k]) for k in ("left", "top", "width", "height"))
        with Image.open(path) as image:
            crop = image.crop((max(0, x - 5), max(0, y - 5), x + width + 5, y + height + 5))
            crop = crop.resize((crop.width * 4, crop.height * 4))
            with tempfile.NamedTemporaryFile(suffix=".png") as temporary:
                crop.save(temporary.name)
                read = ocr(temporary.name, "--psm", "6", "-c", "tessedit_char_whitelist=0123456789").strip()
        if read.isdigit():
            return int(read)
    raise ValueError(f"Quantité illisible près du prix {price} dans {path.name}")


def split_product(label):
    """Séparer référence fournisseur et désignation, malgré les tirets OCR perdus."""
    label = re.sub(r"\s*_{1,}\s*", " ", label).strip()
    matches = list(re.finditer(r"\b(?:Porte-fen[eéè]tre|Fen[eéè]tre|Volet|Baie)\b", label, re.I))
    if not matches:
        raise ValueError(f"Désignation de produit illisible : {label!r}")
    start = matches[-1].start()
    reference = re.sub(r"\s+", "-", label[:start].strip()).upper()
    reference = {
        "FENPVC2V": "FEN-PVC-2V", "PFPVC": "PF-PVC",
        "VBBOIS": "VB-BOIS", "FEN-BOIS2V": "FEN-BOIS-2V",
    }.get(reference, reference)
    designation = label[start:].replace("Fenétre", "Fenêtre").replace("fenétre", "fenêtre")
    return reference, designation


def extract_invoice(path):
    text = ocr(path)
    header = required(r"^\s*(.+?)\s+FACTURE\s+N[°o]\s*([\w/-]+)", text, "fournisseur / numéro")
    supplier, invoice_number = header.group(1).strip(), header.group(2)
    raw_date = required(r"\bDate\s*:\s*(\d{2}/\d{2}/\d{4})", text, "date").group(1)
    date = datetime.strptime(raw_date, "%d/%m/%Y").date().isoformat()
    total_ht = amount(required(r"Total\s+HT\s*[:;]\s*([\d.,\s]+)\s*€", text, "total HT").group(1))
    vat = required(r"TVA\s+([\d.,]+)\s*%\s*:\s*([\d.,\s]+)\s*€", text, "TVA")
    vat_rate, vat_amount = Decimal(vat.group(1).replace(",", ".")), amount(vat.group(2))
    total_ttc = amount(required(r"\bTTC\s*:\s*([\d.,\s]+)\s*€", text, "total TTC").group(1))

    lines = []
    sum_lines = Decimal("0")
    for line in text.splitlines():
        line = " ".join(line.split())
        if "FACTURE" in line.upper() or not re.match(r"(?:FEN|PF|VR|VB|BAIE)[\s_-]?", line, re.I):
            continue
        match = re.fullmatch(r"(.+?)\s+(\d+|[A-Za-z]{1,3})\s+(\d+[,.]\d{2})", line)
        if match is None:
            raise ValueError(f"Ligne produit non reconnue : {line!r}")
        label, raw_quantity, raw_unit = match.groups()
        reference, designation = split_product(label)
        quantity = int(raw_quantity) if raw_quantity.isdigit() else quantity_from_crop(path, raw_unit)
        unit = amount(raw_unit)
        line_total = (unit * quantity).quantize(Decimal("0.01"))
        sum_lines += line_total
        lines.append({
            "numero_facture": invoice_number, "reference_produit": reference,
            "designation": designation, "quantite": quantity,
            "prix_unitaire_ht": float(unit), "montant_ligne_ht_calcule": float(line_total),
            "fichier_source": path.name,
        })

    if not lines:
        raise ValueError("Aucune ligne produit extraite")
    if abs(sum_lines - total_ht) > Decimal("0.02"):
        raise ValueError(f"Somme des lignes {sum_lines:.2f} € différente du total HT {total_ht:.2f} €")
    if abs(total_ht + vat_amount - total_ttc) > Decimal("0.02"):
        raise ValueError("Total HT + TVA différent du TTC")

    invoice = {
        "numero_facture": invoice_number, "fournisseur": supplier, "date_facture": date,
        "total_ht": float(total_ht), "taux_tva": float(vat_rate),
        "montant_tva": float(vat_amount), "total_ttc": float(total_ttc),
        "fichier_source": path.name,
    }
    return invoice, lines


def main():
    if not INPUT_DIR.is_dir():
        raise FileNotFoundError(f"Dossier source introuvable : {INPUT_DIR}")
    files = sorted(INPUT_DIR.glob("*.jpg"))
    if not files:
        raise FileNotFoundError(f"Aucune image JPG dans {INPUT_DIR}")

    invoices, items = [], []
    for path in files:
        try:
            invoice, lines = extract_invoice(path)
        except (ValueError, subprocess.CalledProcessError) as exc:
            raise ValueError(f"Erreur dans {path.name} : {exc}") from exc
        invoices.append(invoice)
        items.extend(lines)
        print(f"{path.name} : {invoice['numero_facture']}, {len(lines)} lignes")
    numbers = [invoice["numero_facture"] for invoice in invoices]
    if len(numbers) != len(set(numbers)):
        raise ValueError("Numéro de facture présent dans plusieurs images")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    json_invoices = [{
        "numero_facture": invoice["numero_facture"],
        "fournisseur": invoice["fournisseur"],
        "date_facture": invoice["date_facture"],
        "total_ht_centimes": euros_to_cents(invoice["total_ht"]),
        "taux_tva_pct": invoice["taux_tva"],
        "montant_tva_centimes": euros_to_cents(invoice["montant_tva"]),
        "total_ttc_centimes": euros_to_cents(invoice["total_ttc"]),
        "fichier_source": invoice["fichier_source"],
    } for invoice in invoices]
    json_lines = [{
        "numero_facture": line["numero_facture"],
        "reference_produit": line["reference_produit"],
        "designation": line["designation"], "quantite": line["quantite"],
        "prix_unitaire_ht_centimes": euros_to_cents(line["prix_unitaire_ht"]),
        "montant_ligne_ht_calcule_centimes": euros_to_cents(line["montant_ligne_ht_calcule"]),
        "fichier_source": line["fichier_source"],
    } for line in items]
    OUTPUT_JSON.write_text(json.dumps({
        "donnees_fictives": True, "factures": json_invoices, "lignes": json_lines,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(invoices)} factures et {len(items)} lignes exportées : {OUTPUT_JSON}")


if __name__ == "__main__":
    main()
