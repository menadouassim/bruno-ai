"""Extraire les PDF de data/raw/04-Devis-anciens dans data/extracted/anciens_devis.xlsx."""

from decimal import Decimal, InvalidOperation
from pathlib import Path
import re

import pandas as pd
import pdfplumber


ROOT_DIR = Path(__file__).resolve().parents[2]
INPUT_DIR = ROOT_DIR / "data" / "raw" / "04-Devis-anciens"
OUTPUT_DIR = ROOT_DIR / "data" / "extracted"
OUTPUT_FILE = OUTPUT_DIR / "anciens_devis.xlsx"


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
    df_quotes = pd.DataFrame(all_quotes)
    df_products = pd.DataFrame(all_products)
    with pd.ExcelWriter(OUTPUT_FILE, engine="xlsxwriter") as writer:
        sheet = "Anciens devis"
        df_quotes.to_excel(writer, sheet_name=sheet, index=False, startrow=1)
        start_products = len(df_quotes) + 5
        df_products.to_excel(writer, sheet_name=sheet, index=False, startrow=start_products)
        workbook = writer.book
        worksheet = writer.sheets[sheet]
        title_format = workbook.add_format({"bold": True, "font_size": 14, "font_color": "white", "bg_color": "#17365D"})
        worksheet.merge_range(0, 0, 0, len(df_quotes.columns) - 1, "Récapitulatif des devis", title_format)
        worksheet.merge_range(start_products - 1, 0, start_products - 1, 9, "Détail des produits et prestations", title_format)
        worksheet.set_row(0, 28)
        worksheet.set_row(start_products - 1, 28)
        worksheet.set_column("A:A", 20)
        worksheet.set_column("B:B", 30)
        worksheet.set_column("C:C", 25)
        worksheet.set_column("D:D", 20)
        worksheet.set_column("E:E", 35)
        worksheet.set_column("F:H", 22)
        worksheet.set_column("I:I", 35)
        worksheet.set_column("J:J", 35)
        worksheet.autofilter(start_products, 0, start_products + len(df_products), len(df_products.columns) - 1)
        worksheet.freeze_panes(start_products + 1, 0)
    print(f"{len(df_quotes)} devis et {len(df_products)} lignes exportés : {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
