"""Classement des domaines de source : service, centre d'intérêt, ou catégorie bloquée.

C'est la SEULE origine des centres d'intérêt et des services en v1 (aucun appel au
modèle) : un domaine connu donne un code d'un vocabulaire fermé. Un domaine classé
dans une catégorie particulière écarte la trouvaille entière (FR-S61).

La table par défaut est un point de départ, volontairement court : quelques
plateformes publiques très connues. Elle s'injecte (`classement=`) et s'étend sans
toucher au code. Un domaine absent ne donne rien : jamais de devinette.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from app.contracts_models import InterestCategory, ServiceCategory

from .categories_particulieres import CategorieParticuliere

_I = InterestCategory
_S = ServiceCategory
_P = CategorieParticuliere


@dataclass(frozen=True)
class ClasseDomaine:
    """Service et/ou centre d'intérêt ; OU catégorie bloquée, seule."""

    service: ServiceCategory | None = None
    interet: InterestCategory | None = None
    categorie: CategorieParticuliere | None = None

    def __post_init__(self) -> None:
        if self.categorie is None and self.service is None and self.interet is None:
            raise ValueError("classe de domaine vide")
        if self.categorie is not None and (self.service is not None or self.interet is not None):
            raise ValueError("un domaine bloqué ne donne ni service ni centre d'intérêt")


class ClassementDomaines:
    """Table domaine -> classe ; un sous-domaine hérite de la classe de son domaine."""

    def __init__(self, table: Mapping[str, ClasseDomaine]) -> None:
        self.table: dict[str, ClasseDomaine] = {
            domaine.strip().strip(".").casefold(): classe for domaine, classe in table.items()}

    def entree(self, domaine: str) -> tuple[str, ClasseDomaine] | None:
        """(entrée de la table, classe) qui couvre le domaine, la plus précise d'abord."""
        parties = domaine.strip().strip(".").casefold().split(".")
        for debut in range(len(parties) - 1):
            cle = ".".join(parties[debut:])
            classe = self.table.get(cle)
            if classe is not None:
                return cle, classe
        return None

    def classer(self, domaine: str) -> ClasseDomaine | None:
        trouve = self.entree(domaine)
        return trouve[1] if trouve else None


CLASSEMENT_DEFAUT = ClassementDomaines({
    # Services (et centre d'intérêt quand la plateforme est thématique).
    "linkedin.com": ClasseDomaine(service=_S.reseau_professionnel),
    "facebook.com": ClasseDomaine(service=_S.reseau_social),
    "x.com": ClasseDomaine(service=_S.reseau_social),
    "twitter.com": ClasseDomaine(service=_S.reseau_social),
    "instagram.com": ClasseDomaine(service=_S.partage_photo),
    "pinterest.com": ClasseDomaine(service=_S.reseau_social),
    "flickr.com": ClasseDomaine(service=_S.partage_photo, interet=_I.photographie),
    "behance.net": ClasseDomaine(service=_S.partage_photo, interet=_I.art),
    "github.com": ClasseDomaine(service=_S.depot_code, interet=_I.technologie),
    "gitlab.com": ClasseDomaine(service=_S.depot_code, interet=_I.technologie),
    "stackoverflow.com": ClasseDomaine(service=_S.forum_technique, interet=_I.technologie),
    "youtube.com": ClasseDomaine(service=_S.streaming),
    "twitch.tv": ClasseDomaine(service=_S.streaming, interet=_I.jeux_video),
    "spotify.com": ClasseDomaine(service=_S.streaming, interet=_I.musique),
    "soundcloud.com": ClasseDomaine(service=_S.streaming, interet=_I.musique),
    "steamcommunity.com": ClasseDomaine(service=_S.jeu_en_ligne, interet=_I.jeux_video),
    "strava.com": ClasseDomaine(service=_S.reseau_social, interet=_I.sport),
    "goodreads.com": ClasseDomaine(service=_S.reseau_social, interet=_I.lecture),
    "letterboxd.com": ClasseDomaine(service=_S.reseau_social, interet=_I.cinema_series),
    "tripadvisor.com": ClasseDomaine(interet=_I.voyage),
    "medium.com": ClasseDomaine(service=_S.blog),
    "wordpress.com": ClasseDomaine(service=_S.blog),
    "t.me": ClasseDomaine(service=_S.messagerie),
    "coursera.org": ClasseDomaine(service=_S.formation_en_ligne),
    "tanitjobs.com": ClasseDomaine(service=_S.emploi),
    # Catégories bloquées : la présence même sur ces sites est une donnée sensible.
    "tinder.com": ClasseDomaine(categorie=_P.rencontres),
    "badoo.com": ClasseDomaine(categorie=_P.rencontres),
    "meetic.fr": ClasseDomaine(categorie=_P.rencontres),
    "grindr.com": ClasseDomaine(categorie=_P.orientation),
    "doctissimo.fr": ClasseDomaine(categorie=_P.sante),
})
