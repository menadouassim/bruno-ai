"""PRICE-01: calculateur de devis Ateliers Michel.

Lit le referentiel (prix catalogue, regles TVA/RGE, accords fournisseurs) depuis
data/raw/2-Referentiels-Ateliers-Michel.xlsx pour la construction de NOUVEAUX devis,
et calcule le total HT / TVA / TTC / acompte d'un devis a partir de lignes explicites
(designation, quantite, prix unitaire HT en centimes, taux de TVA).

Run: python3 pipeline/pricing/calculate_prices.py
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Optional

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[2]
REFERENTIEL_FILE = ROOT / "data" / "raw" / "2-Referentiels-Ateliers-Michel.xlsx"

CENTS = Decimal("0.01")


def euros_to_cents(text: str) -> int:
    """Convertit un texte monetaire francais ("1 450,00 €") en centimes (int)."""
    cleaned = text.replace("\u202f", "").replace(" ", "").replace("€", "")
    cleaned = cleaned.replace(",", ".")
    montant = Decimal(cleaned).quantize(CENTS, rounding=ROUND_HALF_UP)
    return int(montant * 100)


def texte_vers_decimal(text: str) -> Decimal:
    """Convertit un nombre francais ("1,45", "2,5 h", "5,5%", "8") en Decimal."""
    cleaned = text.replace("\u202f", "").replace(" ", "")
    cleaned = cleaned.replace("h", "").replace("%", "").replace(",", ".")
    return Decimal(cleaned)


def arrondir_cents(montant: Decimal) -> int:
    return int(montant.quantize(CENTS, rounding=ROUND_HALF_UP) * 100)


@dataclass(frozen=True)
class ProduitCatalogue:
    ref_produit: str
    categorie: str
    fournisseur: str
    designation: str
    dimensions_standard: str
    prix_achat_ht_cents: int
    coefficient_marge: Decimal
    prix_vente_base_ht_cents: int
    temps_pose_heures: Decimal
    taux_horaire_pose_ht_cents: int
    coef_uw_thermique: Optional[Decimal]
    source_catalogue: str


@dataclass(frozen=True)
class RegleTva:
    code_regle: str
    categorie_regle: str
    condition_declenchement: str
    seuil_technique_uw: str
    taux_tva: Decimal
    majoration_temps_pose_pct: Decimal
    mention_obligatoire_devis: str
    source_reglementaire: str


@dataclass(frozen=True)
class AccordFournisseur:
    fournisseur: str
    accord_actif: bool
    remise_negociee_pct: Decimal
    date_fin_accord: str
    note: str


class Referentiel:
    """Charge le referentiel Ateliers Michel (xlsx) pour la construction de nouveaux devis.

    Ne lit rien au chargement du module : le fichier n'est ouvert que lorsque
    `Referentiel.charger()` (ou le constructeur) est explicitement appele.
    """

    def __init__(
        self,
        produits: dict[str, ProduitCatalogue],
        regles_tva: list[RegleTva],
        accords_fournisseurs: dict[str, AccordFournisseur],
    ) -> None:
        self.produits = produits
        self.regles_tva = regles_tva
        self.accords_fournisseurs = accords_fournisseurs

    @classmethod
    def charger(cls, chemin: Path = REFERENTIEL_FILE) -> "Referentiel":
        classeur = load_workbook(chemin, data_only=True)
        return cls(
            produits=cls._charger_produits(classeur["Grille_Tarifs_Fournisseurs"]),
            regles_tva=cls._charger_regles_tva(classeur["Regles_RGE_2026"]),
            accords_fournisseurs=cls._charger_accords(classeur["Accords_Fournisseurs"]),
        )

    @staticmethod
    def _charger_produits(feuille) -> dict[str, ProduitCatalogue]:
        produits: dict[str, ProduitCatalogue] = {}
        for ligne in feuille.iter_rows(min_row=2, values_only=True):
            if ligne[0] is None:
                continue
            (
                ref_produit,
                categorie,
                fournisseur,
                designation,
                dimensions,
                prix_achat,
                coef_marge,
                prix_vente,
                temps_pose,
                taux_horaire,
                coef_uw,
                source,
            ) = ligne
            produits[ref_produit] = ProduitCatalogue(
                ref_produit=ref_produit,
                categorie=categorie,
                fournisseur=fournisseur,
                designation=designation,
                dimensions_standard=dimensions,
                prix_achat_ht_cents=euros_to_cents(prix_achat),
                coefficient_marge=texte_vers_decimal(coef_marge),
                prix_vente_base_ht_cents=euros_to_cents(prix_vente),
                temps_pose_heures=texte_vers_decimal(temps_pose),
                taux_horaire_pose_ht_cents=euros_to_cents(taux_horaire),
                coef_uw_thermique=texte_vers_decimal(coef_uw) if coef_uw is not None else None,
                source_catalogue=source,
            )
        return produits

    @staticmethod
    def _charger_regles_tva(feuille) -> list[RegleTva]:
        regles: list[RegleTva] = []
        for ligne in feuille.iter_rows(min_row=2, values_only=True):
            if ligne[0] is None:
                continue
            (
                code_regle,
                categorie_regle,
                condition,
                seuil_uw,
                taux_tva,
                majoration_pct,
                mention,
                source,
            ) = ligne
            regles.append(
                RegleTva(
                    code_regle=code_regle,
                    categorie_regle=categorie_regle,
                    condition_declenchement=condition,
                    seuil_technique_uw=seuil_uw,
                    taux_tva=texte_vers_decimal(taux_tva) / Decimal(100),
                    majoration_temps_pose_pct=texte_vers_decimal(majoration_pct) / Decimal(100),
                    mention_obligatoire_devis=mention,
                    source_reglementaire=source,
                )
            )
        return regles

    @staticmethod
    def _charger_accords(feuille) -> dict[str, AccordFournisseur]:
        accords: dict[str, AccordFournisseur] = {}
        for ligne in feuille.iter_rows(min_row=2, values_only=True):
            if ligne[0] is None:
                continue
            fournisseur, actif, remise_pct, date_fin, note = ligne
            accords[fournisseur] = AccordFournisseur(
                fournisseur=fournisseur,
                accord_actif=(actif.strip().lower() == "oui"),
                remise_negociee_pct=texte_vers_decimal(remise_pct),
                date_fin_accord=date_fin,
                note=note,
            )
        return accords


@dataclass(frozen=True)
class LigneDevis:
    """Une ligne de devis : designation, unite, quantite et prix unitaire HT (centimes)."""

    designation: str
    unite: str
    quantite: Decimal
    prix_unitaire_ht_cents: int
    taux_tva: Optional[Decimal] = None

    @property
    def montant_ht_cents(self) -> int:
        montant = (self.quantite * self.prix_unitaire_ht_cents) / 100
        return arrondir_cents(montant)

    def to_dict(self) -> dict:
        return {
            "designation": self.designation,
            "unite": self.unite,
            "quantite": str(self.quantite),
            "prix_unitaire_ht_cents": self.prix_unitaire_ht_cents,
            "taux_tva": str(self.taux_tva) if self.taux_tva is not None else None,
            "montant_ht_cents": self.montant_ht_cents,
        }


@dataclass(frozen=True)
class ResultatDevis:
    total_ht_cents: int
    tva_cents: int
    total_ttc_cents: int
    acompte_cents: int
    taux_acompte: Decimal
    lignes: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "total_ht_cents": self.total_ht_cents,
            "tva_cents": self.tva_cents,
            "total_ttc_cents": self.total_ttc_cents,
            "acompte_cents": self.acompte_cents,
            "taux_acompte": str(self.taux_acompte),
            "lignes": self.lignes,
        }


class CalculateurDevis:
    """Calcule le total HT / TVA / TTC / acompte d'un devis a partir de ses lignes."""

    def calculer(self, lignes: list[LigneDevis], taux_acompte: Decimal) -> ResultatDevis:
        details = [ligne.to_dict() for ligne in lignes]
        total_ht_cents = sum(ligne.montant_ht_cents for ligne in lignes)

        montants_ht_par_taux: dict[Decimal, int] = {}
        for ligne in lignes:
            if ligne.taux_tva is None:
                continue
            montants_ht_par_taux[ligne.taux_tva] = (
                montants_ht_par_taux.get(ligne.taux_tva, 0) + ligne.montant_ht_cents
            )

        tva_cents = sum(
            arrondir_cents((Decimal(montant_cents) / 100) * taux)
            for taux, montant_cents in montants_ht_par_taux.items()
        )

        total_ttc_cents = total_ht_cents + tva_cents
        acompte_cents = arrondir_cents((Decimal(total_ttc_cents) / 100) * taux_acompte)

        return ResultatDevis(
            total_ht_cents=total_ht_cents,
            tva_cents=tva_cents,
            total_ttc_cents=total_ttc_cents,
            acompte_cents=acompte_cents,
            taux_acompte=taux_acompte,
            lignes=details,
        )


def _ligne_depuis_dict(brut: dict) -> LigneDevis:
    return LigneDevis(
        designation=brut["designation"],
        unite=brut["unite"],
        quantite=Decimal(str(brut["quantite"])),
        prix_unitaire_ht_cents=int(brut["prix_unitaire_ht_cents"]),
        taux_tva=Decimal(str(brut["taux_tva"])) if brut.get("taux_tva") is not None else None,
    )


def calculer_devis_depuis_json(donnees: dict) -> ResultatDevis:
    lignes = [_ligne_depuis_dict(brut) for brut in donnees["lignes"]]
    taux_acompte = Decimal(str(donnees["taux_acompte"]))
    return CalculateurDevis().calculer(lignes, taux_acompte)


if __name__ == "__main__":
    import json

    entree = ROOT / "data" / "examples" / "prix_marine_dupont.json"
    sortie = ROOT / "data" / "examples" / "simulation_prix_marine_dupont.json"

    donnees = json.loads(entree.read_text(encoding="utf-8"))
    resultat = calculer_devis_depuis_json(donnees)
    sortie.write_text(json.dumps(resultat.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(resultat.to_dict(), ensure_ascii=False, indent=2))
