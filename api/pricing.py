"""Deterministic price simulation for the /prix route.

Looks up each requested reference in the catalogue referential to get its
fournitures/main-d'oeuvre HT amounts and applicable RGE/TVA rule, then hands
the priced lines to PRICE-01's verified CalculateurDevis (pipeline/pricing/
calculate_prices.py -- the one reproducing the real Marine Dupont devis to
the cent) so TVA/TTC use the same grouped-by-rate rounding as the rest of
the project, instead of this route inventing its own.

No AI, no network calls. Every number returned carries its source and a
human-validation flag, same as the rest of this project's rules.
"""

from dataclasses import dataclass
from decimal import Decimal

from api.referential import Referentiel
from pipeline.pricing.calculate_prices import CalculateurDevis, LigneDevis

RGE_THRESHOLD_UW_BY_CATEGORIE = {
    "Fenêtres Alu": 1.30, "Fenêtres PVC": 1.30, "Fenêtres Bois": 1.30,
    "Baies Vitrées": 1.40, "Portes d'entrée": 1.40,
}
RGE_RULE_CODE_BY_CATEGORIE = {
    "Fenêtres Alu": "RGE-FEN-01", "Fenêtres PVC": "RGE-FEN-01", "Fenêtres Bois": "RGE-FEN-01",
    "Baies Vitrées": "RGE-BAIE-02", "Portes d'entrée": "RGE-PORTE-03",
}
VOLET_RULE_CODE = "RGE-VOLET-04"
VOLET_MIN_DELTA_R = 0.22
FALLBACK_STANDARD_RULE_CODE = "TVA-RENO-STD-05"


def regle_tva_pour(produit, regles_par_code):
    """Deterministic RGE/TVA rule lookup for a catalog product: a pure
    function of the product's own category and thermal coefficient, no
    text-guessing involved. Shared with api/graph.py so the knowledge graph
    links each product to the rule it's actually subject to, instead of
    this logic only existing inside the /prix simulation."""
    if produit.categorie == "Volets Roulants":
        code = VOLET_RULE_CODE if (produit.coef_uw_thermique or 0) > VOLET_MIN_DELTA_R \
            else FALLBACK_STANDARD_RULE_CODE
    else:
        seuil = RGE_THRESHOLD_UW_BY_CATEGORIE.get(produit.categorie)
        code = RGE_RULE_CODE_BY_CATEGORIE.get(produit.categorie) \
            if seuil is not None and (produit.coef_uw_thermique or 999) <= seuil \
            else FALLBACK_STANDARD_RULE_CODE
    return regles_par_code.get(code)


@dataclass
class LigneDemandee:
    reference: str
    quantite: int


class SimulateurPrix:
    """Wraps the referential so pricing is one object with one job: given a
    list of (reference, quantite), return a priced, sourced breakdown."""

    def __init__(self, referentiel: Referentiel):
        self._produits_par_ref = {p.reference: p for p in referentiel.produits}
        self._regles_par_code = {r.code: r for r in referentiel.regles}
        self._accords_par_fournisseur = {a.fournisseur: a for a in referentiel.accords}

    def _regle_tva_pour(self, produit):
        return regle_tva_pour(produit, self._regles_par_code)

    def simuler(self, lignes):
        """lignes: list of LigneDemandee. Returns a JSON-ready dict."""
        resultat_lignes = []
        lignes_devis = []
        inconnues = []
        total_fournitures_ht = 0.0
        total_main_oeuvre_ht = 0.0
        sources = []

        for ligne in lignes:
            produit = self._produits_par_ref.get(ligne.reference)
            if produit is None:
                inconnues.append(ligne.reference)
                continue
            regle = self._regle_tva_pour(produit)
            fournitures_ht = round(produit.prix_vente_base_ht * ligne.quantite, 2)
            main_oeuvre_ht = round(
                produit.temps_pose_heures * produit.taux_horaire_pose_ht * ligne.quantite, 2
            )
            total_fournitures_ht += fournitures_ht
            total_main_oeuvre_ht += main_oeuvre_ht
            sources.append(produit.source_fichier)
            # quantite=1 and the already-quantity-scaled total as the "unit"
            # price: avoids re-deriving a per-unit price that could round
            # differently from fournitures_ht + main_oeuvre_ht above.
            lignes_devis.append(LigneDevis(
                designation=produit.designation,
                unite="u",
                quantite=Decimal(1),
                prix_unitaire_ht_cents=round((fournitures_ht + main_oeuvre_ht) * 100),
                taux_tva=Decimal(str(regle.taux_tva_pct)) / Decimal(100) if regle else None,
            ))
            resultat_lignes.append({
                "reference": produit.reference,
                "designation": produit.designation,
                "quantite": ligne.quantite,
                "fournitures_ht": fournitures_ht,
                "main_oeuvre_ht": main_oeuvre_ht,
                "taux_tva_pct": regle.taux_tva_pct if regle else None,
                "regle_tva": regle.code if regle else None,
                "mention_obligatoire": regle.mention_obligatoire_devis if regle else None,
                "source": produit.source_fichier,
            })

        # PRICE-01's verified calculator: same per-rate-group TVA rounding
        # checked against the real Marine Dupont devis, instead of this
        # route computing its own total/TVA/TTC.
        resultat_devis = CalculateurDevis().calculer(lignes_devis, Decimal(0))

        return {
            "lignes": resultat_lignes,
            "references_inconnues": inconnues,
            "total_fournitures_ht": round(total_fournitures_ht, 2),
            "total_main_oeuvre_ht": round(total_main_oeuvre_ht, 2),
            "total_ht": resultat_devis.total_ht_cents / 100,
            "total_tva": resultat_devis.tva_cents / 100,
            "total_ttc": resultat_devis.total_ttc_cents / 100,
            "sources": sorted(set(sources)),
            "validation_humaine_requise": True,
            "avertissement": (
                "Prix issus du referentiel catalogue ; TVA/TTC calcules par le "
                "calculateur verifie PRICE-01 (pipeline/pricing/calculate_prices.py) "
                "-- a valider humainement avant usage reel. Acompte non calcule ici "
                "(taux d'acompte propre a chaque devis, pas au referentiel)."
            ),
        }
