"""Le barème d'ER : critères, poids, et phrases d'explication. **Données, pas logique.**

Ce module ne contient AUCUNE mécanique de correspondance (voir `normalisation.py`) ni
orchestration (voir `resolver.py`). Il ne porte que le barème **explicite** : la liste
des critères, le **poids** de chacun, et le genre d'observation qui le déclenche. Les
poids sont posés par **raisonnement** (voir le README du module et l'ADR-0007), puis
**évalués** sur les fixtures (`eval/metrics/mesure_er.py`).

Le total des poids des critères présents, **plafonné à 1,0**, est un SCORE BORNÉ — pas
une probabilité calibrée. 0,80 ne veut pas dire « 80 % de chances ».

Noms de variables en anglais, commentaires en français.
"""

from __future__ import annotations

from dataclasses import dataclass

# --- Bandes de décision (score borné) ---------------------------------------
SEUIL_CONFIRME = 0.85   # score >= 0,85  -> confirmé automatiquement
SEUIL_REVOIR = 0.50     # 0,50 <= score < 0,85 -> soumis à l'utilisateur ; < 0,50 -> rejeté


@dataclass(frozen=True)
class Critere:
    """Un critère du barème : ce qu'il observe, son poids, comment l'expliquer.

    `genre` désigne l'observation (le resolver sait l'évaluer) ; `poids` est sa
    contribution au score borné ; les deux `explication_*` sont des phrases prêtes
    pour l'interface, **sans jamais** de valeur en clair.
    """

    nom: str
    genre: str
    poids: float
    explication_presente: str
    explication_absente: str


# Ordre figé : identifiants uniques d'abord, puis attributs partageables, puis le nom.
# Raisonnement des poids (détaillé dans le README et l'ADR-0007) :
#   - e-mail / téléphone : liés à UNE seule identité -> très forts ; 0,80 chacun, donc
#     seuls ils placent en « à revoir » (0,80), jamais en « confirmé » : une action
#     irréversible exige une corroboration (coûts d'erreur asymétriques, ADR-0007) ;
#   - adresse précise / pseudo : distinctifs mais partageables -> 0,50 ;
#   - employeur / établissement : partagés par collègues/anciens élèves -> 0,25 ;
#   - ville : partagée par des milliers de gens -> 0,10 ;
#   - nom : partagé par TOUS les homonymes -> 0,00. Il ne départage rien ; il sert de
#     garde (« est-ce seulement un candidat du bon nom ? »), pas de preuve d'identité.
BAREME_V1: tuple[Critere, ...] = (
    Critere(
        nom="email_exact", genre="email", poids=0.80,
        explication_presente="l'e-mail correspond exactement à l'e-mail vérifié",
        explication_absente="aucun e-mail vérifié n'apparaît",
    ),
    Critere(
        nom="phone_exact", genre="phone", poids=0.80,
        explication_presente="le téléphone correspond exactement au numéro vérifié",
        explication_absente="aucun téléphone vérifié n'apparaît",
    ),
    Critere(
        nom="address_exact", genre="address", poids=0.50,
        explication_presente="l'adresse précise correspond à l'adresse déclarée",
        explication_absente="aucune adresse déclarée n'apparaît",
    ),
    Critere(
        nom="handle_exact", genre="handle", poids=0.50,
        explication_presente="un pseudo correspond à un pseudo vérifié",
        explication_absente="aucun pseudo vérifié n'apparaît",
    ),
    Critere(
        nom="employer_exact", genre="employer", poids=0.25,
        explication_presente="l'employeur cité est celui déclaré",
        explication_absente="l'employeur déclaré n'apparaît pas",
    ),
    Critere(
        nom="school_exact", genre="school", poids=0.25,
        explication_presente="l'établissement cité est celui déclaré",
        explication_absente="l'établissement déclaré n'apparaît pas",
    ),
    Critere(
        nom="city_exact", genre="city", poids=0.10,
        explication_presente="la ville citée est celle déclarée (signal faible)",
        explication_absente="la ville déclarée n'apparaît pas",
    ),
    Critere(
        nom="name_present", genre="name", poids=0.00,
        explication_presente="le nom correspond (partagé par les homonymes : ne prouve rien)",
        explication_absente="le nom ne correspond pas",
    ),
)

# Alias de type pour les signatures publiques.
Bareme = tuple[Critere, ...]
