"""Gabarits de simulation (FR-P04) : un fichier JSON par langue, gelé par empreinte.

`gabarits/simulation_fr.json` et `gabarits/simulation_en.json` contiennent chacun :
- `version` (`simulation-v1`) et `lang` ;
- `bandeau` : la ligne visible placée en tête de chaque message (FR-P07, Q2) ;
- `organismes` : les 8 organismes FICTIFS, un par type, identiques dans les deux
  langues, avec un domaine en `.test` ;
- `scenarios` : pour chaque type et chaque niveau de 1 à 5, `objet`, `corps` et
  `indices`.

Un `corps` ne contient que du texte fixe, `${organisme}` (seule variable de
`string.Template`), au plus quelques jetons `<USER_…>` de la persona masquée, et une
fois l'emplacement `{lien_entrainement}`. Le niveau 1 n'a aucun jeton ; plus le
niveau monte, moins il y a d'indices et plus le message est personnalisé.

Chaque indice est `{code, champ, texte}` : `texte` est un extrait EXACT du champ
(`subject`, `body`, `sender_display` ou `sender_domain`), après remplacement de
`${organisme}`. Le moteur en déduit les plages du contrat I-12.

Empreinte : SHA-256 du JSON canonique (clés triées, sans espaces), donc
indépendante de l'indentation et des fins de ligne. Les empreintes de v1 sont
GELÉES dans `EMPREINTES_GABARITS` ; tout changement de texte exige une nouvelle
version. `charger_gabarits` refuse un fichier dont l'empreinte ne correspond pas.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.contracts_models.simulation import PERSONA_TOKEN, SimulationScenarioType

VERSION_GABARITS = "simulation-v1"
LANGUES = ("fr", "en")
DOSSIER = Path(__file__).parent / "gabarits"
NIVEAUX = (1, 2, 3, 4, 5)
# Empreintes GELÉES des gabarits v1 (JSON canonique) : ne jamais les modifier.
EMPREINTES_GABARITS: dict[str, str] = {
    "fr": "dcae40b216568f0fd02e9593d2b37dcc35f62c9871084bc6522515f5c706595e",
    "en": "95fb390c2a270d45fa29e88f5035504547ea3430c0783a7a4863aff5f8289f1c",
}


@dataclass(frozen=True)
class Organisme:
    nom: str
    domaine: str


@dataclass(frozen=True)
class IndiceGabarit:
    code: str
    champ: str
    texte: str


@dataclass(frozen=True)
class GabaritNiveau:
    objet: str
    corps: str
    indices: tuple[IndiceGabarit, ...]


@dataclass(frozen=True)
class Gabarits:
    version: str
    lang: str
    bandeau: str
    organismes: dict[str, Organisme]
    niveaux: dict[tuple[str, int], GabaritNiveau]

    def niveau(self, type_scenario: str, difficulte: int) -> GabaritNiveau:
        t = SimulationScenarioType(type_scenario).value
        if isinstance(difficulte, bool) or difficulte not in NIVEAUX:
            raise ValueError("niveau de difficulté hors de 1 à 5")
        return self.niveaux[(t, difficulte)]

    def jetons_requis(self, type_scenario: str, difficulte: int) -> frozenset[str]:
        n = self.niveau(type_scenario, difficulte)
        return frozenset(PERSONA_TOKEN.findall(n.objet + n.corps))


def _fichier(lang: str) -> Path:
    if lang not in LANGUES:
        raise ValueError("langue non prise en charge (FR et EN seulement)")
    return DOSSIER / f"simulation_{lang}.json"


def _canonique(chemin: Path) -> bytes:
    donnees = json.loads(chemin.read_text(encoding="utf-8"))
    return json.dumps(donnees, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def empreinte_gabarits(lang: str, chemin: Path | None = None) -> str:
    """SHA-256 du JSON canonique des gabarits d'une langue."""
    return hashlib.sha256(_canonique(chemin or _fichier(lang))).hexdigest()


@lru_cache(maxsize=len(LANGUES))
def charger_gabarits(lang: str) -> Gabarits:
    chemin = _fichier(lang)
    if empreinte_gabarits(lang) != EMPREINTES_GABARITS[lang]:
        raise ValueError(f"gabarits {lang} modifiés : empreinte différente de {VERSION_GABARITS}")
    d = json.loads(chemin.read_text(encoding="utf-8"))
    if d.get("version") != VERSION_GABARITS or d.get("lang") != lang:
        raise ValueError("gabarits : version ou langue inattendue")
    organismes = {t: Organisme(nom=o["nom"], domaine=o["domaine"])
                  for t, o in d["organismes"].items()}
    niveaux: dict[tuple[str, int], GabaritNiveau] = {}
    for t, par_niveau in d["scenarios"].items():
        for cle, n in par_niveau.items():
            indices = tuple(IndiceGabarit(code=i["code"], champ=i["champ"], texte=i["texte"])
                            for i in n["indices"])
            niveaux[(t, int(cle))] = GabaritNiveau(objet=n["objet"], corps=n["corps"],
                                                   indices=indices)
    attendus = {(t.value, n) for t in SimulationScenarioType for n in NIVEAUX}
    if set(niveaux) != attendus or set(organismes) != {t.value for t in SimulationScenarioType}:
        raise ValueError("gabarits : il faut 8 types × 5 niveaux et 8 organismes")
    return Gabarits(version=d["version"], lang=lang, bandeau=d["bandeau"],
                    organismes=organismes, niveaux=niveaux)
