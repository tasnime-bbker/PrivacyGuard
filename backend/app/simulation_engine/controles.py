"""Contrôle final d'un message de simulation, avant toute livraison.

`controler_message` renvoie la liste (vide si tout va bien) des codes :
- `contrat` : le message ne valide plus le contrat I-12 (marqueur, domaine `.test`,
  jetons, URL, champ de saisie…), par exemple après une copie modifiée ;
- `marque_reelle` : une marque ou un domaine de la liste FR-P05 est cité ou imité
  (objet, corps, nom ou domaine de l'expéditeur) ;
- `categorie_particuliere` : un terme de catégorie particulière est présent
  (détecteur FR-S61 de B4 : santé, religion, opinions…).
Ces contrôles servent aux messages issus des gabarits comme, plus tard, à ceux qui
contiendront des champs produits par le modèle.
"""

from __future__ import annotations

from pydantic import ValidationError

from app.contracts_models.simulation import SimulationMessage
from app.persona.categories_particulieres import detecter_texte

from .marques import controler_domaine, controler_texte

CONTRAT = "contrat"
MARQUE_REELLE = "marque_reelle"
CATEGORIE_PARTICULIERE = "categorie_particuliere"


def controler_message(message: SimulationMessage) -> list[str]:
    """Codes des problèmes trouvés, dans un ordre fixe ; liste vide si aucun."""
    problemes: list[str] = []
    try:
        SimulationMessage.model_validate_json(message.model_dump_json())
    except ValidationError:
        problemes.append(CONTRAT)
    textes = (message.subject, message.body, message.sender_display)
    if any(controler_texte(t) for t in textes) or controler_domaine(message.sender_domain):
        problemes.append(MARQUE_REELLE)
    if any(detecter_texte(t) is not None for t in textes + (message.sender_domain,)):
        problemes.append(CATEGORIE_PARTICULIERE)
    return problemes
