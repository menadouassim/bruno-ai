"""Deterministic price simulation for the /prix route.

NOTE on scope: ticket PRICE-01 (the full pricing calculator, verified against
the real Marine Dupont example devis) belongs to Ahmed, on his own
feature/pricing-and-n8n-audit branch -- which wasn't available to build this
API against (not pushed to the shared remote at the time this was written).
This module is an independent, basic implementation of the same referential
rules (same RGE/TVA thresholds used everywhere else in this project), built
only so the /prix route has something real behind it. Reconcile this against
Ahmed's actual calculator once his branch is available -- don't assume this
reproduces his example numbers, that was never checked here.

No AI, no network calls. Every number returned carries its source and a
human-validation flag, same as the rest of this project's rules.
"""

from dataclasses import dataclass

from api.referential import Referentiel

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
        if produit.categorie == "Volets Roulants":
            code = VOLET_RULE_CODE if (produit.coef_uw_thermique or 0) > VOLET_MIN_DELTA_R \
                else FALLBACK_STANDARD_RULE_CODE
        else:
            seuil = RGE_THRESHOLD_UW_BY_CATEGORIE.get(produit.categorie)
            code = RGE_RULE_CODE_BY_CATEGORIE.get(produit.categorie) \
                if seuil is not None and (produit.coef_uw_thermique or 999) <= seuil \
                else FALLBACK_STANDARD_RULE_CODE
        return self._regles_par_code.get(code)

    def simuler(self, lignes):
        """lignes: list of LigneDemandee. Returns a JSON-ready dict."""
        resultat_lignes = []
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

        total_ht = round(total_fournitures_ht + total_main_oeuvre_ht, 2)
        return {
            "lignes": resultat_lignes,
            "references_inconnues": inconnues,
            "total_fournitures_ht": round(total_fournitures_ht, 2),
            "total_main_oeuvre_ht": round(total_main_oeuvre_ht, 2),
            "total_ht": total_ht,
            "sources": sorted(set(sources)),
            "validation_humaine_requise": True,
            "avertissement": (
                "Calcul independant base sur le referentiel, pas le calculateur "
                "d'Ahmed (PRICE-01, branche feature/pricing-and-n8n-audit indisponible "
                "au moment de l'ecriture) -- a reconcilier avant usage reel."
            ),
        }
