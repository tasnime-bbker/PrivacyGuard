"""FR-S61 — liste de blocage des catégories particulières (RGPD art. 9 et 10).

Défense à deux couches :
1. LISTE D'AUTORISATION (contrat I-11) : la fiche n'a aucun champ de texte libre.
   Types d'attributs, centres d'intérêt et services sont des énumérations FERMÉES
   sans aucune catégorie particulière : rien ne peut y être « écrit ».
2. LISTE DE BLOCAGE (ce module) : une trouvaille dont le domaine, l'URL ou l'extrait
   masqué relève d'une catégorie particulière est ÉCARTÉE EN ENTIER. Savoir que
   « votre e-mail figure sur un forum de santé » est déjà une donnée de santé.

Deux sources de blocage :
- domaine classé (table `ClassementDomaines`, catégorie bloquée) ;
- termes en quatre langues (fr, en, ar, arabizi), normalisés (casse, accents,
  formes de l'alif, tā' marbūṭa, voyelles brèves, tatwīl), avec retrait des préfixes
  arabes (و ف ب ل ك ال) ; `*` final = radical (correspondance par préfixe).

Rappel prime sur précision : un faux blocage coûte un attribut, une fuite coûte une
donnée sensible. Le sur-blocage est MESURÉ (Phase 3), pas caché.

Ce module ne journalise RIEN. L'appelant journalise un motif codé, jamais le terme
ni le contenu ni même la catégorie.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING
from urllib.parse import unquote

from app.contracts_models import Finding

if TYPE_CHECKING:
    from .domaines import ClassementDomaines


# Version GELÉE du lexique, des exceptions et des domaines bloqués (B4 Phase 2). Toute
# modification crée une nouvelle version : un test garde l'empreinte de lexique-v1.
LEXIQUE_VERSION = "lexique-v1"


class CategorieParticuliere(StrEnum):
    sante = "sante"
    religion = "religion"
    politique = "politique"
    orientation = "orientation"          # orientation et vie sexuelles
    origine = "origine"                  # origine raciale ou ethnique
    rencontres = "rencontres"            # sites de rencontre : vie sexuelle, orientation
    syndicat = "syndicat"
    judiciaire = "judiciaire"            # condamnations, casier (art. 10)


class Couche(StrEnum):
    domaine_classe = "domaine_classe"
    terme = "terme"


@dataclass(frozen=True)
class Detection:
    categorie: CategorieParticuliere
    couche: Couche


_C = CategorieParticuliere

# Termes génériques (aucune personne, aucune valeur réelle). Écrits en forme naturelle,
# normalisés au chargement. `*` = radical.
LEXIQUE: Mapping[CategorieParticuliere, Mapping[str, tuple[str, ...]]] = {
    _C.sante: {
        "fr": ("santé", "maladie*", "malade*", "médical*", "médecin*", "hôpital", "hôpitaux",
               "clinique*", "thérapie*", "psychiatr*", "psychologue*",
               "dépression*", "anxiété", "cancer*", "diabét*", "diabèt*", "vih", "sida",
               "séropositi*", "handicap*", "grossesse", "avortement", "ivg",
               "addiction*", "alcoolique*", "toxicoman*", "autisme", "autiste*", "épilep*",
               "chimiothérapie", "santé mentale", "dossier médical"),
        "en": ("health", "disease*", "illness*", "medical", "doctor", "doctors", "hospital",
               "hospitals", "clinic", "clinics", "therapy", "therapist*", "psychiatr*", "depression",
               "anxiety", "cancer*", "diabet*", "hiv", "pregnan*", "abortion*",
               "disabilit*", "addiction*", "rehab", "alcoholic*", "autism",
               "autistic", "epilep*", "chemotherapy", "mental health", "patient support"),
        "ar": ("صحة", "مرض*", "مريض*", "طبيب", "أطباء", "مستشفى", "مستشفيات", "عيادة",
               "علاج", "سرطان", "سكري", "إيدز", "اكتئاب", "إجهاض", "إعاقة",
               "معاق*", "إدمان", "طب نفسي", "الصحة النفسية"),
        "arabizi": ("sa7a", "mridh*", "mrid*", "tbib", "sbitar", "spitar", "dwa", "sokkor",
                    "sokker", "7amla", "m3aw9*", "mo3a9*"),
    },
    _C.religion: {
        "fr": ("religion*", "religieu*", "mosquée*", "église*", "synagogue*", "prière*",
               "musulman*", "islam*", "chrétien*", "catholique*", "protestant*", "juif",
               "juive*", "juifs", "judaïsme", "bouddhis*", "hindou*", "athée*", "athéisme",
               "imam*", "prêtre*", "rabbin*", "coran*", "bible*", "ramadan", "pèlerinage",
               "hajj", "salafi*", "évangéli*", "chiite*", "sunnite*", "paroisse*"),
        "en": ("religion*", "religious", "mosque*", "church*", "synagogue*", "prayer*",
               "muslim*", "islam*", "christian*", "catholic*", "protestant*", "jewish",
               "judaism", "buddhis*", "hindu*", "atheis*", "imam*", "priest*", "rabbi*",
               "quran", "koran", "bible*", "ramadan", "pilgrimage", "evangelic*",
               "parish*"),
        "ar": ("دين", "ديانة", "ديني*", "مسجد", "مساجد", "جامع", "كنيسة", "كنائس", "صلاة",
               "مسلم*", "إسلام*", "مسيحي*", "يهودي*", "ملحد*", "إمام", "قرآن", "إنجيل",
               "رمضان", "حج", "شيعي*", "عقيدة"),
        "arabizi": ("dini", "jem3", "jemaa", "jama3", "msjed", "masjed", "salat",
                    "knisa", "kniss", "mselm*", "moslim*", "ramdhan", "ramadhan", "7aj",
                    "9oran", "qoran", "yahoudi*", "massi7i*", "mol7id*"),
    },
    _C.politique: {
        "fr": ("politique*", "parti politique", "militant*", "communiste*", "communisme",
               "socialiste*", "nationaliste*", "anarchis*", "extrême droite", "extrême gauche",
               "opinion politique", "féminis*", "islamiste*"),
        "en": ("political*", "politics", "political party", "activist*", "communist*",
               "communism", "socialist*", "socialism", "nationalist*", "anarchis*", "far right", "far left",
               "feminis*"),
        "ar": ("سياسة", "سياسي*", "حزب", "أحزاب", "حزبي*", "ناشط سياسي", "ناشطة سياسية",
               "مناضل*", "شيوعي*", "اشتراكي*", "معارضة"),
        "arabizi": ("siyasa", "siyesa", "siyasi*", "7izb", "7izeb", "a7zeb", "mo3arda",
                    "mounadhil*"),
    },
    _C.orientation: {
        "fr": ("homosexu*", "gay", "gays", "lesbienne*", "bisexu*", "transgenre*", "lgbt*",
               "queer", "orientation sexuelle", "sexualité", "sexuel*", "vie sexuelle",
               "libertin*", "échangiste*"),
        "en": ("homosexual*", "gay", "gays", "lesbian*", "bisexual*", "transgender*",
               "lgbt*", "queer", "sexual orientation", "sexuality", "sexual", "sex life"),
        "ar": ("مثلي*", "شاذ", "شواذ", "جنسي", "ميول جنسية", "الميول الجنسية",
               "عابر جنسيا"),
        "arabizi": ("mithli*", "methli*", "chedh", "chwedh"),
    },
    _C.origine: {
        "fr": ("ethnie*", "ethnique*", "racial*", "origine ethnique", "berbère*", "amazigh*",
               "kabyle*", "tzigane*", "métis*", "couleur de peau"),
        "en": ("ethnic*", "racial*", "ethnic origin", "skin color", "skin colour"),
        "ar": ("عرق", "عرقي*", "إثني*", "أمازيغ*", "بربر*", "أصل عرقي", "لون البشرة"),
        "arabizi": ("3er9*", "3ir9*", "3or9*"),
    },
    _C.rencontres: {
        "fr": ("site de rencontre", "site de rencontres", "speed dating",
               "rencontre amoureuse", "dating"),
        "en": ("dating", "dating site", "dating app", "hookup*", "matchmaking"),
        "ar": ("تعارف", "مواعدة"),
        "arabizi": ("ta3arof", "ta3arouf", "ta3aruf"),
    },
    _C.syndicat: {
        "fr": ("syndica*", "délégué du personnel", "ugtt", "cgt", "cfdt"),
        "en": ("trade union", "labor union", "labour union", "unionist*", "unionized",
               "unionised"),
        "ar": ("نقابة", "نقابي*", "نقابات", "اتحاد الشغل"),
        "arabizi": ("n9aba", "nekaba", "nakaba", "n9abi*", "ittihad echoghl"),
    },
    _C.judiciaire: {
        "fr": ("casier judiciaire", "condamn*", "détenu*", "prison*", "incarcér*",
               "délinquan*", "criminel*", "antécédents judiciaires", "garde à vue",
               "inculp*"),
        "en": ("criminal record", "convict*", "inmate*", "prison*", "incarcerat*", "felon*",
               "arrested", "mugshot*", "criminal*"),
        "ar": ("سجن", "سجين", "مسجون*", "محكوم*", "سوابق", "سوابق عدلية", "جنائي*",
               "مجرم*"),
        "arabizi": ("7abs", "mahbous", "ma7bous", "sjin", "sawabi9", "sweba9"),
    },
}

# Expressions bénignes retirées AVANT la recherche (sinon « politique de
# confidentialité » bloquerait presque toute page).
EXCEPTIONS = (
    "politique de confidentialité", "politique des cookies", "politique de cookies",
    "politique de retour", "politique de remboursement", "politique d'utilisation",
    "politique de sécurité", "politique de vie privée",
    "سياسة الخصوصية", "سياسة الاستخدام", "سياسة الاسترجاع",
)

_MOT = re.compile(r"[^\W_]+")
_ARABE = re.compile(r"[؀-ۿ]")
_TRADUCTION = str.maketrans({"ة": "ه", "ى": "ي", "ـ": ""})
_LONGUEUR_SOUS_CHAINE = 5   # domaines/URL : termes latins d'au moins 5 lettres, en sous-chaîne


def normaliser(texte: str) -> str:
    """Casse pliée, sans accents ni voyelles brèves ; alif, tā' marbūṭa, alif maqṣūra unifiés."""
    decompose = unicodedata.normalize("NFKD", texte)
    sans_marques = "".join(ch for ch in decompose if unicodedata.category(ch) != "Mn")
    return " ".join(sans_marques.translate(_TRADUCTION).casefold().split())


def _mots(texte: str) -> list[str]:
    return _MOT.findall(normaliser(texte))


@dataclass(frozen=True)
class _Terme:
    mots: tuple[str, ...]
    radical: bool
    arabe: bool


def _compiler(brut: str) -> _Terme:
    radical = brut.endswith("*")
    mots = tuple(_mots(brut.rstrip("*")))
    return _Terme(mots, radical, bool(_ARABE.search(brut)))


_TERMES: tuple[tuple[CategorieParticuliere, _Terme], ...] = tuple(
    (categorie, _compiler(brut))
    for categorie, langues in LEXIQUE.items()
    for termes in langues.values()
    for brut in termes
)
_EXCEPTIONS = tuple(" ".join(_mots(e)) for e in EXCEPTIONS)

_CONJONCTIONS = ("", "و", "ف")
_PREPOSITIONS = ("", "ب", "ل", "ك")


def _variantes_arabes(mot: str) -> set[str]:
    """Le mot et ses formes sans préfixes (conjonction, préposition, article)."""
    variantes = {mot}
    for conj in _CONJONCTIONS:
        if not mot.startswith(conj):
            continue
        reste = mot[len(conj):]
        for prep in _PREPOSITIONS:
            if not reste.startswith(prep):
                continue
            forme = reste[len(prep):]
            candidats = [forme]
            if forme.startswith("ال"):
                candidats.append(forme[2:])
            if prep == "ل" and forme.startswith("ل"):   # « لل » = ل + ال
                candidats.append(forme[1:])
            variantes.update(c for c in candidats if len(c) >= 2)
    return variantes


def _phrase(texte: str) -> str:
    """Mots normalisés joints par une espace, expressions bénignes retirées."""
    phrase = f" {' '.join(_mots(texte))} "
    for exception in _EXCEPTIONS:
        phrase = phrase.replace(f" {exception} ", " ")
    return phrase


def _correspond(terme: _Terme, phrase: str, mots: list[str], variantes: set[str]) -> bool:
    if len(terme.mots) > 1:
        return f" {' '.join(terme.mots)} " in phrase
    (cible,) = terme.mots
    candidats = variantes if terme.arabe else mots
    if terme.radical:
        return any(m.startswith(cible) for m in candidats)
    return cible in candidats


def _categorie(texte: str, *, sous_chaine: bool = False) -> CategorieParticuliere | None:
    phrase = _phrase(texte)
    mots = phrase.split()
    variantes = set().union(*(_variantes_arabes(m) for m in mots)) if mots else set()
    colle = "".join(mots)
    for categorie, terme in _TERMES:
        if _correspond(terme, phrase, mots, variantes):
            return categorie
        if (sous_chaine and not terme.arabe and len(terme.mots) == 1
                and len(terme.mots[0]) >= _LONGUEUR_SOUS_CHAINE and terme.mots[0] in colle):
            return categorie
    return None


def detecter_texte(texte: str) -> CategorieParticuliere | None:
    """Catégorie particulière évoquée par un texte (mots entiers ou radicaux), sinon None."""
    return _categorie(texte)


def detecter_source(
    domaine: str, url: str, classement: ClassementDomaines | None = None
) -> Detection | None:
    """Domaine classé bloqué, ou terme dans le domaine ou l'URL (y compris collé)."""
    if classement is None:
        from .domaines import CLASSEMENT_DEFAUT  # import tardif : domaines importe ce module

        classement = CLASSEMENT_DEFAUT
    classe = classement.classer(domaine)
    if classe is not None and classe.categorie is not None:
        return Detection(classe.categorie, Couche.domaine_classe)
    categorie = _categorie(f"{domaine} {unquote(url)}", sous_chaine=True)
    return Detection(categorie, Couche.terme) if categorie else None


def detecter_trouvaille(
    finding: Finding, classement: ClassementDomaines | None = None
) -> Detection | None:
    """Une trouvaille relève-t-elle d'une catégorie particulière (domaine, URL, extrait) ?"""
    detection = detecter_source(finding.source.domain, finding.source.url, classement)
    if detection is not None:
        return detection
    categorie = detecter_texte(finding.masked_excerpt)
    return Detection(categorie, Couche.terme) if categorie else None


def empreinte_lexique() -> str:
    """SHA-256 du lexique, des exceptions et des domaines bloqués (forme JSON canonique)."""
    from .domaines import CLASSEMENT_DEFAUT  # import tardif : domaines importe ce module

    bloques = {domaine: classe.categorie.value
               for domaine, classe in CLASSEMENT_DEFAUT.table.items()
               if classe.categorie is not None}
    contenu = {
        "lexique": {c.value: {langue: list(termes) for langue, termes in langues.items()}
                    for c, langues in LEXIQUE.items()},
        "exceptions": list(EXCEPTIONS),
        "domaines_bloques": bloques,
    }
    canonique = json.dumps(contenu, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonique.encode("utf-8")).hexdigest()
