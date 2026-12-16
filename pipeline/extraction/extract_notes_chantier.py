import json
import re
from pathlib import Path


PROJET = Path(__file__).resolve().parents[2]
DOSSIER_NOTES = PROJET / "data" / "raw" / "05-Notes-de-chantier"
FICHIER_SORTIE = PROJET / "data" / "prepared" / "notes_chantier.json"


def extraire(motif, texte):
    """Renvoie le premier groupe trouvé, ou None si l'information manque."""
    correspondance = re.search(motif, texte, re.IGNORECASE)
    return correspondance.group(1).strip() if correspondance else None


def nombre(motif, texte):
    valeur = extraire(motif, texte)
    return int(valeur) if valeur is not None else None


def lire_note(chemin):
    lignes = chemin.read_text(encoding="utf-8-sig").splitlines()
    # Ignore la bannière du jeu de données et les lignes vides.
    return "\n".join(
        ligne.strip()
        for ligne in lignes
        if ligne.strip() and not ligne.lstrip().startswith("[DONNÉES FICTIVES")
    )


def extraire_gaudin(texte):
    return {
        "dossier": "Gaudin",
        "visite_jour_mois": extraire(r"\bvisite\s+Gaudin\s+(\d{1,2}/\d{1,2})", texte),
        "annee_construction": nombre(r"\bmaison\s+(\d{4})\b", texte),
        "menuiseries": [
            {
                "type": "baie",
                "piece": "salon",
                "quantite": 1,
                "materiau": "aluminium",
                "ral": extraire(r"\bRAL\s+(\d{4})\b", texte),
                "mesure_source": extraire(r"\bbaie\s+(\d+)\b", texte),
                "materiau_existant": "bois",
                "depose_note_source": extraire(r"\b(dépose\s+ok)\b", texte),
            },
            {
                "type": "fenetre",
                "piece": "cuisine",
                "quantite": 1,
                "materiau": "PVC",
                "vantaux": nombre(r"\bfen[eê]tre\s+(\d+)\s*v\b", texte),
                "couleur": "blanc",
                "mesure_source": extraire(r"\b(\d+\s*x\s*\d+)\b", texte),
                "mesure_approximative": True,
            },
            {
                "type": "volet_roulant",
                "quantite": nombre(r"\b(\d+)\s+VR\b", texte),
                "motorisation": "électrique",
                "marque_demandee": extraire(r"\bmotorisation\s+(\w+)", texte),
            },
        ],
        "logistique": {
            "acces": "jardin étroit",
            "personnes_a_prevoir": nombre(r"\bprévoir\s+(\d+)\s+pers\b", texte),
        },
        "points_a_confirmer": [
            "Année de la visite",
            "Unité et dimensions définitives des menuiseries",
            "Éligibilité à la TVA réduite",
        ],
    }


def extraire_pasquier(texte):
    return {
        "dossier": "Pasquier",
        "etage": nombre(r"\b(\d+)\s*[eè]?\s+étage\b", texte),
        "ascenseur": False,
        "menuiseries": [
            {
                "type": "fenetre",
                "quantite": nombre(r"\b(\d+)\s+fen[eê]tres?\b", texte),
                "materiau": "PVC",
                "vantaux": nombre(r"\bpvc\s+(\d+)\s*v\b", texte),
                "quantite_cintree_a_confirmer": nombre(r"\bdont\s+(\d+)\s+cintrée", texte),
            }
        ],
        "echeance_souhaitee": extraire(r"\bpour\s+(fin\s+\w+)\b", texte),
        "budget_max_declare": nombre(r"\bbudget\s+max\s+(\d+)\b", texte),
        "devise_budget": None,
        "points_a_confirmer": [
            "Cintrage d’une des fenêtres auprès de Kpro",
            "Année de livraison",
            "Devise et base HT ou TTC du budget",
        ],
    }


def extraire_tilleuls(texte):
    return {
        "dossier": "SCI Tilleuls",
        "nombre_logements": nombre(r"\b(\d+)\s+logements\b", texte),
        "local_commercial_au_rez_de_chaussee": True,
        "menuiseries": [
            {
                "type": "fenetre",
                "quantite": nombre(r"\b(\d+)\s+fen\s+alu\b", texte),
                "materiau": "aluminium",
                "vantaux": nombre(r"\bfen\s+alu\s+(\d+)\s*v\b", texte),
            },
            {
                "type": None,
                "libelle_source": "PE",
                "quantite": nombre(r"\b(\d+)\s+PE\b", texte),
            },
        ],
        "facturation_en_n_fois": nombre(r"\bfacturer\s+en\s+(\d+)\s+fois\b", texte),
        "tva_local_commercial_pct_a_confirmer": nombre(r"\bTVA\s+(\d+)\b", texte),
        "contact_syndic": None,
        "points_a_confirmer": [
            "Sens de l’abréviation PE",
            "Répartition des menuiseries entre logements et local commercial",
            "TVA applicable au local commercial",
            "Nom et téléphone du syndic",
            "Répartition et calendrier de la facturation",
        ],
    }


def extraire_rouxel(texte):
    return {
        "dossier": "Rouxel",
        "menuiseries": [
            {
                "type": "porte_entree",
                "quantite": 1,
                "materiau": "aluminium",
                "couleur": extraire(r"\bporte d['’]entrée en alu\s+(\w+)", texte),
            },
            {
                "type": "volet_battant",
                "quantite": None,
                "materiau": "bois",
                "souhait": "conserver le bois",
            },
        ],
        "sujets_reportes": ["cuisine"],
        "points_a_confirmer": [
            "Référence exacte du gris de la porte",
            "Nombre de volets battants et intervention attendue",
        ],
    }


def main():
    traitements = {
        "note_01.txt": extraire_gaudin,
        "note_02.txt": extraire_pasquier,
        "note_03.txt": extraire_tilleuls,
        "note_04.txt": extraire_rouxel,
    }

    chantiers = []
    for nom_fichier, traiter in traitements.items():
        chemin = DOSSIER_NOTES / nom_fichier
        texte = lire_note(chemin)
        chantier = traiter(texte)
        chantier["source"] = chemin.relative_to(PROJET).as_posix()
        chantier["texte_source"] = texte
        chantiers.append(chantier)

    donnees = {"donnees_fictives": True, "chantiers": chantiers}
    FICHIER_SORTIE.parent.mkdir(parents=True, exist_ok=True)
    FICHIER_SORTIE.write_text(
        json.dumps(donnees, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"{len(chantiers)} chantiers extraits dans {FICHIER_SORTIE.relative_to(PROJET)}")


if __name__ == "__main__":
    main()
