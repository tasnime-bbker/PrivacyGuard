"""Outils des tests de la phase 2 (génération par le modèle, FR-P06). Aucun appel réel.

`faux_modele` remplace `app.llm_gateway.interroger_modele_valide` : il enregistre
chaque appel (prompt et paramètres), puis lève l'exception demandée ou valide la
sortie simulée contre le schéma reçu, comme la vraie passerelle (une sortie hors
schéma devient `SortieNonConforme`).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from pydantic import ValidationError

from app.llm_gateway import SortieNonConforme

from .outils import JETONS_PERSONA, USER, charger, horloge, persona

SORTIE_FR = {"objet": "Information importante sur votre dossier",
             "accroche": "Merci de lire ce message jusqu'au bout."}
SORTIE_EN = {"objet": "Important information about your file",
             "accroche": "Please read this message to the end."}
SORTIES = {"fr": SORTIE_FR, "en": SORTIE_EN}


def generation():
    return charger("app.simulation_engine.generation")


def faux_modele(reponse: dict[str, Any] | BaseException,
                appels: list[dict[str, Any]] | None = None) -> Callable[..., Any]:
    """Faux `interroger_modele_valide(prompt, schema, **options)`."""
    journal = appels if appels is not None else []

    def interroger(prompt: str, schema, **options: Any):
        journal.append({"prompt": prompt, "schema": schema, **options})
        if isinstance(reponse, BaseException):
            raise reponse
        try:
            return schema.model_validate_json(json.dumps(reponse))
        except ValidationError as exc:
            raise SortieNonConforme("sortie hors schéma") from exc

    return interroger


def generer(t: str = "colis", d: int = 3, lang: str = "fr", *, reponse=None, appels=None,
            p=None, autorises=None, sid: str = "sim-llm-0001"):
    """Appelle `generation.generer_message` avec une persona fictive riche par défaut."""
    from .outils import TOUS_AUTORISES

    g = generation()
    return g.generer_message(
        USER, t, d, lang, simulation_id=sid,
        persona=persona() if p is None else p,
        autorises=TOUS_AUTORISES if autorises is None else autorises,
        interroger=faux_modele(SORTIES[lang] if reponse is None else reponse, appels),
        horloge=horloge)


def reference(t: str, d: int, lang: str, *, jetons=JETONS_PERSONA, sid: str = "sim-llm-0001"):
    """Le message 100 % gabarit attendu en cas de repli."""
    moteur = charger("app.simulation_engine.moteur")
    return moteur.generer_depuis_gabarit(USER, t, d, lang, simulation_id=sid,
                                         jetons_autorises=jetons, horloge=horloge)
