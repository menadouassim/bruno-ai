"""The JSON contract shared between this API and the data/pricing modules.

Plain pydantic models, no business logic here -- see api/graph.py and
api/pricing.py for that. Amounts stay as the currency unit each source module
already produced (this project mixes cents and euros across modules by
design -- see plan.md's common rules -- callers must check which a given
field is; it is never silently converted here).
"""

from pydantic import BaseModel


class LigneDevisDemande(BaseModel):
    reference: str
    quantite: int = 1


class DemandePrix(BaseModel):
    lignes: list[LigneDevisDemande]


class DecisionPreDevis(BaseModel):
    devis_id: str
    decision: str  # "valide" ou "rejete"
    commentaire: str = ""


class ErreurJson(BaseModel):
    erreur: str
    detail: str = ""


class DemandeDevis(BaseModel):
    nom: str
    ville: str
    description: str
    telephone: str = ""
    email: str = ""


class VisiteTerrain(BaseModel):
    dossier: str
    notes_libres: str
    etage: int | None = None
    ascenseur: bool | None = None
    local_commercial_au_rez_de_chaussee: bool | None = None
    materiau_existant_a_deposer: str = ""
