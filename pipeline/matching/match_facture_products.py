"""Proposer des correspondances entre les factures et le référentiel produits.

Exécution : python3 pipeline/matching/match_facture_products.py
Prérequis : data/prepared/factures_fournisseurs.json généré par Groq Vision.
Une correspondance par caractéristiques reste à valider par une personne.
"""

import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[2]
FACTURES = ROOT / "data" / "prepared" / "factures_fournisseurs.json"
CATALOGUE = ROOT / "data" / "raw" / "2-Referentiels-Ateliers-Michel.xlsx"
SORTIE = ROOT / "data" / "prepared" / "correspondances_factures_produits.json"


def normaliser(texte):
    texte = unicodedata.normalize("NFKD", str(texte or "").lower())
    return "".join(c for c in texte if not unicodedata.combining(c))


def famille(designation):
    texte = normaliser(designation)
    if "porte-fenetre" in texte:
        return "porte_fenetre"
    if "fenetre" in texte:
        return "fenetre"
    if "volet roulant" in texte:
        return "volet_roulant"
    if "volet battant" in texte:
        return "volet_battant"
    if "baie" in texte:
        return "baie"
    return None


def materiau(designation):
    texte = normaliser(designation)
    for valeur in ("pvc", "bois", "alu"):
        if valeur in texte:
            return valeur
    return None


def vantaux(designation):
    match = re.search(r"(\d+)\s*vantau[x]?|(\d+)\s*vantail", normaliser(designation))
    return int(next(v for v in match.groups() if v)) if match else None


def lire_catalogue():
    feuille = load_workbook(CATALOGUE, data_only=True, read_only=True)["Grille_Tarifs_Fournisseurs"]
    lignes = iter(feuille.values)
    entetes = next(lignes)
    produits = []
    for numero_ligne, valeurs in enumerate(lignes, 2):
        brut = dict(zip(entetes, valeurs))
        produits.append({
            "reference": brut["Ref_Produit"],
            "designation": brut["Designation"],
            "fournisseur_catalogue": brut["Fournisseur"],
            "dimensions_standard": brut["Dimensions_Standard"],
            "source_fichier": str(CATALOGUE.relative_to(ROOT)),
            "source_ligne": numero_ligne,
        })
    return produits


def compatible(ligne, produit):
    description = ligne["designation"]
    catalogue = produit["designation"]
    if famille(description) != famille(catalogue):
        return False
    mat_ligne, mat_catalogue = materiau(description), materiau(catalogue)
    if mat_ligne and mat_ligne != mat_catalogue:
        return False
    nb_ligne, nb_catalogue = vantaux(description), vantaux(catalogue)
    if nb_ligne and nb_catalogue and nb_ligne != nb_catalogue:
        return False
    if famille(description) == "volet_roulant":
        electrique = "elec" in normaliser(description) or "elec" in normaliser(ligne["reference_produit"])
        if electrique and "motoris" not in normaliser(catalogue):
            return False
    if famille(description) == "baie":
        if "coulissante" in normaliser(description) and "coulissante" not in normaliser(catalogue):
            return False
    return True


def rapprocher(factures, catalogue):
    par_reference = {produit["reference"]: produit for produit in catalogue}
    fournisseurs = {facture["numero_facture"]: facture["fournisseur"] for facture in factures["factures"]}
    numeros_lignes = defaultdict(int)
    resultats = []
    for ligne in factures["lignes"]:
        numero = ligne["numero_facture"]
        numeros_lignes[numero] += 1
        reference = ligne["reference_produit"]
        fournisseur = fournisseurs[numero]
        reference_valide = reference in par_reference and compatible(ligne, par_reference[reference])
        fournisseur_identique = (
            reference_valide
            and normaliser(fournisseur) == normaliser(par_reference[reference]["fournisseur_catalogue"])
        )
        if reference_valide and fournisseur_identique:
            candidats = [par_reference[reference]]
            statut, reference_confirmee = "confirme", reference
        else:
            candidats = [produit for produit in catalogue if compatible(ligne, produit)]
            statut = "a_valider" if len(candidats) == 1 else "ambigu" if candidats else "sans_correspondance"
            reference_confirmee = None
        motif = {
            "confirme": "Référence identique et caractéristiques compatibles.",
            "a_valider": "Un produit possible, mais modèle et dimensions à vérifier.",
            "ambigu": "Plusieurs produits compatibles ; modèle non précisé sur la facture.",
            "sans_correspondance": "Aucun produit compatible dans le référentiel.",
        }[statut]
        points_a_verifier = []
        if reference_confirmee is None:
            points_a_verifier.append("La référence de la facture ne correspond pas à une référence confirmée du catalogue.")
        fournisseur_a_verifier = bool(candidats) and not any(
            normaliser(fournisseur) == normaliser(produit["fournisseur_catalogue"])
            for produit in candidats
        )
        if fournisseur_a_verifier:
            points_a_verifier.append(
                "Le fournisseur de la facture diffère de celui du catalogue ; vérifier un éventuel distributeur ou une autre origine."
            )
        if reference == "BAIE-ALU-240":
            points_a_verifier.append("La valeur 240 n'a pas d'unité indiquée sur la facture ; vérifier les dimensions.")
        resultats.append({
            "numero_facture": numero,
            "ligne_facture": numeros_lignes[numero],
            "reference_facture": reference,
            "designation_facture": ligne["designation"],
            "fournisseur_facture": fournisseur,
            "fournisseur_a_verifier": fournisseur_a_verifier,
            "reference_catalogue_confirmee": reference_confirmee,
            "statut": statut,
            "motif": motif,
            "points_a_verifier": points_a_verifier,
            "candidats": candidats,
            "source_facture": ligne["fichier_source"],
        })
    return resultats


def main():
    factures = json.loads(FACTURES.read_text(encoding="utf-8"))
    catalogue = lire_catalogue()
    resultats = rapprocher(factures, catalogue)
    bilan = dict(Counter(ligne["statut"] for ligne in resultats))
    bilan["fournisseur_a_verifier"] = sum(ligne["fournisseur_a_verifier"] for ligne in resultats)
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    SORTIE.write_text(json.dumps({
        "source_factures": str(FACTURES.relative_to(ROOT)),
        "source_catalogue": str(CATALOGUE.relative_to(ROOT)),
        "bilan": bilan,
        "correspondances": resultats,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(resultats)} lignes examinées : {bilan}")
    print(SORTIE)


if __name__ == "__main__":
    main()
