"""Tests PRICE-01 : calculateur de devis Ateliers Michel."""

import json
from decimal import Decimal
from pathlib import Path

import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline.pricing.calculate_prices import (
    CalculateurDevis,
    LigneDevis,
    calculer_devis_depuis_json,
)

EXEMPLE_JSON = ROOT / "data" / "examples" / "prix_marine_dupont.json"


def test_devis_marine_dupont_reproduit_les_totaux_du_devis_reel():
    donnees = json.loads(EXEMPLE_JSON.read_text(encoding="utf-8"))
    resultat = calculer_devis_depuis_json(donnees)

    assert resultat.total_ht_cents == 219216
    assert resultat.tva_cents == 12057
    assert resultat.total_ttc_cents == 231273
    assert resultat.acompte_cents == 69382


def test_ligne_unique_calcule_le_montant_ht():
    ligne = LigneDevis(
        designation="Fenêtre PVC",
        unite="u",
        quantite=Decimal("2"),
        prix_unitaire_ht_cents=43499,
        taux_tva=Decimal("0.055"),
    )

    assert ligne.montant_ht_cents == 86998


def test_calculateur_arrondit_la_tva_sur_le_total_du_groupe_pas_ligne_par_ligne():
    lignes = [
        LigneDevis("A", "forfait", Decimal("1"), 9900, Decimal("0.055")),
        LigneDevis("B", "forfait", Decimal("1"), 16500, Decimal("0.055")),
    ]

    resultat = CalculateurDevis().calculer(lignes, Decimal("0"))

    assert resultat.total_ht_cents == 26400
    assert resultat.tva_cents == 1452
    assert resultat.total_ttc_cents == 27852
    assert resultat.acompte_cents == 0


def test_ligne_sans_tva_ne_contribue_pas_a_la_tva():
    lignes = [
        LigneDevis("Sans TVA", "forfait", Decimal("1"), 1000, None),
        LigneDevis("Avec TVA", "forfait", Decimal("1"), 10000, Decimal("0.20")),
    ]

    resultat = CalculateurDevis().calculer(lignes, Decimal("0"))

    assert resultat.total_ht_cents == 11000
    assert resultat.tva_cents == 2000


def test_acompte_arrondi_half_up():
    lignes = [LigneDevis("X", "forfait", Decimal("1"), 231273, None)]

    resultat = CalculateurDevis().calculer(lignes, Decimal("0.30"))

    assert resultat.acompte_cents == 69382
