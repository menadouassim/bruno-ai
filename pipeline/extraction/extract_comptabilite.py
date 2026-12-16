"""Normalise l'export comptable fictif et signale les lignes à vérifier."""

import argparse
import csv
import json
import re
from collections import Counter
from datetime import datetime
from decimal import Decimal
from pathlib import Path


SOURCE = Path("data/raw/02-Comptabilite/export_compta_2026_cabinet.csv")
SORTIE = Path("data/extracted/comptabilite.json")
COLONNES = [
    "JournalCode", "EcritureDate", "CompteNum", "CompteLib",
    "PieceRef", "EcritureLib", "Debit", "Credit",
]


def montant_en_centimes(valeur):
    if not valeur:
        return None
    if not re.fullmatch(r"[+-]?[0-9]+,[0-9]{2}", valeur):
        raise ValueError(f"Montant invalide : {valeur!r}")
    return int(Decimal(valeur.replace(",", ".")) * 100)


def lire_ecritures(source):
    ecritures = []
    with source.open(encoding="latin-1", newline="") as fichier:
        premiere_ligne = fichier.readline()
        lignes_avant_entete = 1 if premiere_ligne.startswith("#") else 0
        if not lignes_avant_entete:
            fichier.seek(0)
        lecteur = csv.reader(fichier, delimiter=";", strict=True)
        if next(lecteur, None) != COLONNES:
            raise ValueError("En-tête comptable inattendu.")
        for valeurs in lecteur:
            ligne_source = lecteur.line_num + lignes_avant_entete
            if len(valeurs) != len(COLONNES):
                raise ValueError(f"Ligne {ligne_source} : nombre de colonnes inattendu.")
            journal, date, compte, libelle_compte, piece, libelle, debit, credit = (
                valeur.strip() for valeur in valeurs
            )
            try:
                if not re.fullmatch(r"[0-9]{8}", date):
                    raise ValueError(f"Date invalide : {date!r}")
                date_iso = datetime.strptime(date, "%Y%m%d").date().isoformat()
                debit_centimes = montant_en_centimes(debit)
                credit_centimes = montant_en_centimes(credit)
            except ValueError as erreur:
                raise ValueError(f"Ligne {ligne_source} : {erreur}") from erreur

            signalements = []
            if debit_centimes is None and credit_centimes is None:
                signalements.append("debit_et_credit_absents")
            if debit_centimes is not None and credit_centimes is not None:
                signalements.append("debit_et_credit_renseignes")

            ecritures.append({
                "ligne_source": ligne_source,
                "journal_code": journal,
                "date_ecriture": date_iso,
                "compte_num": compte,
                "compte_libelle": libelle_compte,
                "piece_ref": piece,
                "ecriture_libelle": libelle,
                "debit_centimes": debit_centimes,
                "credit_centimes": credit_centimes,
                "points_a_verifier": signalements,
            })
    return ecritures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--sortie", type=Path, default=SORTIE)
    args = parser.parse_args()
    ecritures = lire_ecritures(args.source)
    journaux = Counter(ecriture["journal_code"] for ecriture in ecritures)
    signalements = Counter(
        point for ecriture in ecritures for point in ecriture["points_a_verifier"]
    )
    resultat = {
        "donnees_fictives": True,
        "source": args.source.name,
        "nombre_ecritures": len(ecritures),
        "nombre_par_journal": dict(sorted(journaux.items())),
        "signalements": dict(sorted(signalements.items())),
        "ecritures": ecritures,
    }
    args.sortie.parent.mkdir(parents=True, exist_ok=True)
    args.sortie.write_text(
        json.dumps(resultat, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"{len(ecritures)} écritures préparées dans {args.sortie}")
    print(f"{sum(signalements.values())} lignes à vérifier")


if __name__ == "__main__":
    main()
