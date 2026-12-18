"""Loads the 3 referential sheets (products, RGE/TVA rules, supplier agreements).

Pure reading, no network, no side effects on import -- call load_referential()
explicitly when you actually need the data.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

import openpyxl


def _num(value):
    """Parses a French-formatted number like '420,00 €' or '1,45' or '2,5 h'."""
    if value is None:
        return None
    text = re.sub(r"[^\d,.\-]", "", str(value)).replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


@dataclass
class Produit:
    reference: str
    categorie: str
    fournisseur: str
    designation: str
    dimensions_standard: str
    prix_achat_ht: float
    coefficient_marge: float
    prix_vente_base_ht: float
    temps_pose_heures: float
    taux_horaire_pose_ht: float
    coef_uw_thermique: float
    source_catalogue: str
    source_fichier: str


@dataclass
class RegleTva:
    code: str
    categorie_regle: str
    condition_declenchement: str
    seuil_technique_uw: str
    taux_tva_pct: float
    majoration_temps_pose_pct: float
    mention_obligatoire_devis: str
    source_reglementaire: str
    source_fichier: str


@dataclass
class AccordFournisseur:
    fournisseur: str
    actif: bool
    remise_negociee_pct: float
    date_fin_accord: str
    note: str
    source_fichier: str


@dataclass
class Referentiel:
    produits: list = field(default_factory=list)
    regles: list = field(default_factory=list)
    accords: list = field(default_factory=list)


def _rows(sheet):
    values = iter(sheet.values)
    next(values)  # header
    for row in values:
        if any(v is not None for v in row):
            yield row


def load_referential(path):
    """Reads the referential workbook at `path` into a Referentiel object."""
    source_fichier = str(path)
    workbook = openpyxl.load_workbook(path, data_only=True, read_only=True)

    produits = []
    for row in _rows(workbook["Grille_Tarifs_Fournisseurs"]):
        (ref, categorie, fournisseur, designation, dims, achat, marge,
         vente, temps_pose, taux_horaire, coef_uw, source_catalogue) = row
        produits.append(Produit(
            reference=ref, categorie=categorie, fournisseur=fournisseur,
            designation=designation, dimensions_standard=dims,
            prix_achat_ht=_num(achat), coefficient_marge=_num(marge),
            prix_vente_base_ht=_num(vente), temps_pose_heures=_num(temps_pose),
            taux_horaire_pose_ht=_num(taux_horaire), coef_uw_thermique=_num(coef_uw),
            source_catalogue=source_catalogue, source_fichier=source_fichier,
        ))

    regles = []
    for row in _rows(workbook["Regles_RGE_2026"]):
        (code, categorie_regle, condition, seuil, taux_tva, majoration,
         mention, source_reglementaire) = row
        regles.append(RegleTva(
            code=code, categorie_regle=categorie_regle,
            condition_declenchement=condition, seuil_technique_uw=seuil,
            taux_tva_pct=_num(taux_tva), majoration_temps_pose_pct=_num(majoration),
            mention_obligatoire_devis=mention,
            source_reglementaire=source_reglementaire, source_fichier=source_fichier,
        ))

    accords = []
    for row in _rows(workbook["Accords_Fournisseurs"]):
        fournisseur, actif, remise, date_fin, note = row
        accords.append(AccordFournisseur(
            fournisseur=fournisseur, actif=str(actif).strip().lower() == "oui",
            remise_negociee_pct=_num(remise), date_fin_accord=str(date_fin)[:10],
            note=note, source_fichier=source_fichier,
        ))

    return Referentiel(produits=produits, regles=regles, accords=accords)
