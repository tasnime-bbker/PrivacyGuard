"""Branchement du masquage réel (Presidio + spaCy, SANS GLiNER).

Le masquage n'est importé qu'à l'appel : le backend et la CI démarrent sans ses
dépendances (voir `backend/requirements-masquage.txt`). GLiNER reste désactivé ici
(`use_gliner=False`, réglage mesuré dans `resultats_integration_v2`) : son chargement
peut planter sous Windows.

`masqueur_nom_seul` sert aux captures qui ne portent que le nom (règle `nom_seul`) :
chaque mot du nom vérifié devient un identifiant de plus, pour le portillon comme pour
le masquage. Un prénom seul est ainsi masqué ; `app.masking` n'est pas modifié.

Noms de tiers : après le masquage, la reconnaissance d'entités spaCy (les modèles déjà
chargés par le masquage, partagés) remplace chaque personne restée en clair par
`<OTHER_PERSON_n>`, pour les deux masqueurs, en mode local comme externe.
"""

from __future__ import annotations

import importlib.metadata
import importlib.util
import re
from collections.abc import Callable, Sequence

from app.contracts_models import IdentifierKind, VerifiedIdentifier
from app.integration import mots_du_nom

from .chaine import Masquage

PAQUETS = ("presidio_analyzer", "spacy", "rapidfuzz")
MODELES = ("fr_core_news_md", "en_core_web_md")
_LANGUES = ("fr", "en")


def _modele_spacy(nom: str) -> bool:
    """Le modèle est-il installé ? Lu dans les métadonnées : spaCy n'est pas importé."""
    try:
        importlib.metadata.distribution(nom)
    except importlib.metadata.PackageNotFoundError:
        return False
    return True


def masquage_disponible(
    *,
    trouver: Callable[[str], object] = importlib.util.find_spec,
    modele_installe: Callable[[str], bool] = _modele_spacy,
) -> bool:
    """Vrai si les paquets et les modèles spaCy du masquage sont installés."""
    if any(trouver(paquet) is None for paquet in PAQUETS):
        return False
    return all(modele_installe(modele) for modele in MODELES)


Portillon = Callable[..., object]
MasqueTexte = Callable[..., tuple[str, object]]
# Détecteur de personnes : (texte, langue) -> empans (début, fin) des noms trouvés.
DetecteurPersonnes = Callable[[str, str], Sequence[tuple[int, int]]]

# --- Noms de tiers ------------------------------------------------------------------
# Sans GLiNER, le masquage ne retrouve que les identifiants de l'utilisateur et les
# formes fixes (e-mail, téléphone, IBAN) : le nom d'une autre personne restait en
# clair. La NER spaCy, déjà chargée pour le masquage, le remplace après coup.
_ETIQUETTES_PERSONNE = frozenset({"PER", "PERSON"})
_JETON = re.compile(r"<(?:USER|OTHER)_[A-Z]+(?:_\d+)?>")
_JETON_TIERS = re.compile(r"<OTHER_PERSON_(\d+)>")
_BORD = re.compile(r"^[\W_]+|[\W_]+$")

# --- Complément par majuscules ---------------------------------------------------------
# La NER spaCy rate des noms dans les textes mêlant français et dialecte tunisien en
# alphabet latin. Complément simple : deux mots ou plus commençant par une majuscule
# (suivie de minuscules : les sigles comme « ENSIT » ne comptent pas) forment un nom ;
# « ben », « bent », « ould », « el »… peuvent les relier. Les mots de la liste
# d'exclusion (titres, mots de début de phrase, écoles, villes, plateformes, mois et
# jours) coupent la suite et ne sont jamais masqués. Masquer un peu trop est accepté ;
# laisser un nom ne l'est pas.
_MAJ, _MIN = "A-ZÀ-ÖØ-Þ", "a-zß-öø-ÿ"
_MOT_MAJUSCULE = rf"[{_MAJ}][{_MIN}]+(?:-[{_MAJ}]?[{_MIN}]+)*"
_LIEN_NOM = r"(?:ben|bin|bent|ould|el|al)"
_SUITE_MAJUSCULES = re.compile(
    rf"(?<!\w){_MOT_MAJUSCULE}(?:[ \t]+(?:{_LIEN_NOM}[ \t]+)?{_MOT_MAJUSCULE})+(?!\w)")
_MOT = re.compile(_MOT_MAJUSCULE)
_EXCLUS = frozenset('''
    m mr mme mlle dr pr me monsieur madame mademoiselle si sidi lella
    le la les l un une des ce cet cette ces mon ma mes ton ta tes son sa ses notre nos
    je tu il elle nous vous ils elles on et ou mais donc car ni
    merci bravo bonjour bonsoir salut coucou félicitations felicitations bienvenue
    mabrouk mabrook ya khouya khoya khti okhti ommi baba rabi allah inchallah nchallah
    major sortie inscription diplômé diplômée diplome diplôme rendez-vous suivez-nous
    the a an my your his her our their this that thanks thank congrats congratulations
    hello hi welcome happy dear
    master licence doctorat ingénieur ingenieur université universite école ecole
    institut faculté faculte lycée lycee collège college campus club association
    tunis tunisie sfax sousse ariana bizerte nabeul monastir mahdia kairouan gabès gabes
    gafsa jendouba béja beja kef manouba médenine medenine tozeur djerba hammamet
    france paris lyon marseille europe afrique
    facebook instagram linkedin tiktok twitter youtube whatsapp messenger google
    snapchat telegram
    janvier février fevrier mars avril mai juin juillet août aout septembre octobre
    novembre décembre decembre lundi mardi mercredi jeudi vendredi samedi dimanche
    january february march april may june july august september october november
    december monday tuesday wednesday thursday friday saturday sunday
'''.split())


def noms_en_majuscules(texte: str) -> list[tuple[int, int]]:
    """Empans des suites d'au moins deux mots à majuscule, hors mots exclus."""
    empans: list[tuple[int, int]] = []
    for suite in _SUITE_MAJUSCULES.finditer(texte):
        groupe: list[re.Match[str]] = []
        for mot in [*_MOT.finditer(texte, suite.start(), suite.end()), None]:
            if mot is not None and mot.group(0).casefold() not in _EXCLUS:
                groupe.append(mot)
                continue
            if len(groupe) >= 2:
                empans.append((groupe[0].start(), groupe[-1].end()))
            groupe = []
    return empans


def _nlp(lang: str):
    """Modèle spaCy de la langue (fr, sinon en), PARTAGÉ avec le masquage : celui que
    l'analyseur Presidio a déjà chargé (une seule fois par processus). En charger une
    seconde copie doublerait la mémoire du travailleur. Lecture seule : `app.masking`
    n'est pas modifié."""
    from app.masking.detectors import _get_analyzer

    return _get_analyzer().nlp_engine.nlp[lang if lang in _LANGUES else "fr"]


def personnes_spacy(texte: str, lang: str) -> list[tuple[int, int]]:
    """Empans des entités PER / PERSON vues par spaCy (modèle de la langue, sinon fr)."""
    document = _nlp(lang)(texte)
    return [(e.start_char, e.end_char) for e in document.ents
            if e.label_ in _ETIQUETTES_PERSONNE]


def _hors_jetons(debut: int, fin: int, jetons: Sequence[tuple[int, int]]) -> list[tuple[int, int]]:
    """Parties de [debut, fin) hors des jetons, resserrées sur lettres et chiffres."""
    morceaux, curseur = [], debut
    for j_debut, j_fin in jetons:
        if j_fin <= curseur or j_debut >= fin:
            continue
        morceaux.append((curseur, min(j_debut, fin)))
        curseur = max(curseur, j_fin)
    morceaux.append((curseur, fin))
    return [(d, f) for d, f in morceaux if f > d]


def masquer_tiers(texte: str, lang: str, *,
                  personnes: DetecteurPersonnes = personnes_spacy) -> str:
    """Remplace chaque personne détectée, hors jetons, par `<OTHER_PERSON_n>`.

    Personnes = celles du détecteur (NER spaCy) ET celles du complément par majuscules
    (`noms_en_majuscules`). Même nom (casse et espaces ignorés) → même jeton ; la numérotation poursuit
    celle des jetons `<OTHER_PERSON_n>` déjà présents. Les jetons existants ne sont
    jamais coupés : une entité qui en chevauche un n'est masquée qu'en dehors.
    """
    jetons = [(m.start(), m.end()) for m in _JETON.finditer(texte)]
    empans: list[tuple[int, int]] = []
    for debut, fin in [*personnes(texte, lang), *noms_en_majuscules(texte)]:
        if not 0 <= debut < fin <= len(texte):
            continue
        for d, f in _hors_jetons(debut, fin, jetons):
            morceau = texte[d:f]
            coupe = _BORD.search(morceau)
            gauche = len(coupe.group(0)) if coupe and coupe.start() == 0 else 0
            nettoye = _BORD.sub("", morceau)
            if any(c.isalpha() for c in nettoye):
                empans.append((d + gauche, d + gauche + len(nettoye)))
    if not empans:
        return texte

    # Empans triés et sans chevauchement (le premier, puis le plus long, l'emporte).
    retenus: list[tuple[int, int]] = []
    for debut, fin in sorted(set(empans), key=lambda e: (e[0], -e[1])):
        if retenus and debut < retenus[-1][1]:
            continue
        retenus.append((debut, fin))

    suivant = max((int(n) for n in _JETON_TIERS.findall(texte)), default=0) + 1
    jeton_de: dict[str, str] = {}
    for debut, fin in retenus:  # numérotation dans l'ordre d'apparition
        cle = " ".join(texte[debut:fin].casefold().split())
        if cle not in jeton_de:
            jeton_de[cle] = f"<OTHER_PERSON_{suivant}>"
            suivant += 1
    for debut, fin in reversed(retenus):
        cle = " ".join(texte[debut:fin].casefold().split())
        texte = texte[:debut] + jeton_de[cle] + texte[fin:]
    return texte


def _masquer(texte: str, etendus: Sequence[tuple[int, VerifiedIdentifier]], lang: str,
             portillon: Portillon | None, masque: MasqueTexte | None,
             personnes: DetecteurPersonnes | None = None) -> Masquage | None:
    """Portillon, masquage sur `etendus` (indice d'origine, identifiant), puis noms de
    tiers. Sans doublure du masquage, la vraie NER spaCy sert aux noms de tiers ; un
    masquage doublé sans détecteur doublé n'en passe aucun (les doublures vont ensemble).
    """
    if masque is None and personnes is None:
        personnes = personnes_spacy
    if portillon is None or masque is None:
        from app.masking.masking import mask, occurrence_gate
        portillon = portillon or occurrence_gate
        masque = masque or mask
    identifiants = [ident for _, ident in etendus]
    correspondances = portillon(texte, identifiants)
    if correspondances is None:
        return None
    langue = lang if lang in _LANGUES else "fr"
    texte_masque, _table = masque(texte, identifiants, lang=langue, use_gliner=False)
    if personnes is not None:
        texte_masque = masquer_tiers(texte_masque, langue, personnes=personnes)
    trouves = {(m.kind, m.value) for m in correspondances}
    retrouves = {origine for origine, ident in etendus
                 if (ident.kind.value, ident.value) in trouves}
    return Masquage(texte=texte_masque, retrouves=tuple(sorted(retrouves)))


def masqueur_reel(texte: str, identifiants: Sequence[VerifiedIdentifier], lang: str, *,
                  portillon: Portillon | None = None,
                  masque: MasqueTexte | None = None,
                  personnes: DetecteurPersonnes | None = None) -> Masquage | None:
    """Portillon d'occurrence, masquage, puis noms de tiers ; None si aucune donnée de
    l'utilisateur."""
    return _masquer(texte, list(enumerate(identifiants)), lang, portillon, masque, personnes)


def masqueur_nom_seul(texte: str, identifiants: Sequence[VerifiedIdentifier], lang: str, *,
                      portillon: Portillon | None = None,
                      masque: MasqueTexte | None = None,
                      personnes: DetecteurPersonnes | None = None) -> Masquage | None:
    """Comme `masqueur_reel`, avec chaque mot du nom vérifié comme identifiant de plus.

    Un mot retrouvé est rattaché à l'indice du nom dont il vient : les indices rendus
    désignent toujours des identifiants vérifiés.
    """
    etendus = list(enumerate(identifiants))
    for origine, ident in enumerate(identifiants):
        if ident.kind is not IdentifierKind.name:
            continue
        for mot in mots_du_nom([ident.value]):
            if all(mot != autre.value for _, autre in etendus):
                etendus.append((origine, ident.model_copy(update={"value": mot})))
    return _masquer(texte, etendus, lang, portillon, masque, personnes)
