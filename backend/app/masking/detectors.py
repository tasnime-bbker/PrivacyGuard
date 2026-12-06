"""Trois couches de détection d'entités (ADR-0003).

- Couche 1 : expressions régulières (Presidio) pour les formes fixes — e-mail,
  IBAN, numéros internationaux et nationaux tunisiens. Déterministe, sans coût.
- Couche 2 : reconnaissance neuronale (GLiNER multilingue) pour ce qui demande
  une compréhension — noms, lieux, pseudonymes, numéros aux formats locaux.
- Couche 3 : recherche directe des variantes connues de l'utilisateur
  (translittération, arabizi) à partir de ses identifiants vérifiés. Déterministe.

Chaque couche renvoie une liste de `Detection` (début, fin, type, score, couche).
Les modèles lourds sont chargés une seule fois, paresseusement, et réutilisés.

Noms de variables en anglais, commentaires en français.
"""

from __future__ import annotations

import os

# Les bibliothèques natives (spaCy pour Presidio, PyTorch pour GLiNER) doivent
# partager OpenMP sans conflit, et les modèles se chargent depuis le cache local
# sans accès réseau. Ces variables sont posées AVANT tout import de ces modules.
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

import re  # noqa: E402
from dataclasses import dataclass  # noqa: E402

# On réutilise l'EXPRESSION du validateur anti-fuite comme recogniseur d'e-mail :
# ce que le garde considère comme une fuite est donc toujours masqué. Presidio
# rejette les domaines réservés (ex. .example), que le garde, lui, signale.
from app.contracts_models.pii import EMAIL_RE as GUARD_EMAIL_RE  # noqa: E402

# --- Types d'entités (alignés sur la vérité terrain des fixtures) ------------
PERSON = "PERSON"
EMAIL = "EMAIL_ADDRESS"
PHONE = "PHONE_NUMBER"
HANDLE = "HANDLE"
IBAN = "IBAN_CODE"
LOCATION = "LOCATION"
ADDRESS = "ADDRESS"

# GLiNER prend des libellés en langage naturel ; on les relie à nos types.
GLINER_MODEL = "urchade/gliner_multi-v2.1"
GLINER_THRESHOLD = 0.4
GLINER_LABELS = {
    "person": PERSON,
    "phone number": PHONE,
    "email address": EMAIL,
    "location": LOCATION,
    "username": HANDLE,
    "bank account number": IBAN,
}

# Presidio n'a pas de modèle spaCy arabe : l'arabe passe par le moteur anglais,
# ce qui laisse travailler les expressions régulières (e-mail, téléphone, IBAN).
PRESIDIO_ENGINE = {"fr": "fr", "en": "en", "ar": "en"}

# De Presidio, on ne garde que les formes fixes ; noms et lieux sont le travail
# de GLiNER (couche 2), où Presidio se trompe souvent (cf. spike semaine 1).
PRESIDIO_KEEP = {EMAIL, PHONE, IBAN}

# Numéro tunisien : 8 chiffres groupés 2-3-3 (national), éventuellement précédés
# de l'indicatif 216 (avec 00 ou +). Couvre « 20 123 456 », « 20.123.456 »,
# « 20123456 », « 00216 20 123 456 », « 0021620123456 ». Rattrape le format local
# sans indicatif, qui échappe aux règles internationales de Presidio.
TN_PHONE_PATTERN = r"(?<![\w+])(?:(?:\+|00)?216[\s.]?)?\d{2}[\s.]?\d{3}[\s.]?\d{3}(?!\d)"

# IBAN tolérant : deux lettres de pays, deux chiffres de contrôle, puis des
# groupes alphanumériques. Volontairement permissif (le rappel prime), car la
# reconnaissance stricte de Presidio rejette les IBAN de contrôle invalide.
IBAN_PATTERN = r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Za-z0-9]{2,4}){2,8}\b"

# Adresse précise = numéro + voie (+ nom), jusqu'à la ponctuation. Une adresse
# identifie une personne (a_masquer=true), à la différence d'une ville.
ADDRESS_FR_RE = re.compile(r"\b\d{1,3}\s+(?:rue|avenue|impasse|boulevard|av\.)\s+[^.,;:\n()]+")
ADDRESS_AR_RE = re.compile(r"\d{1,3}\s+(?:نهج|شارع|حي)\s+[^.,;:\n()]+")

# Jeton de forme « pseudonyme » : lettres, chiffres et séparateurs . _ - collés,
# sans espace (ex. « sahar_bz », « sbougares », « sahar.b.sfax », « sahar93 »).
# Sert à rattraper, en couche 3, les pseudos qui contiennent une variante connue
# du nom de l'utilisateur, que la recherche par frontière de mot laissait passer.
PSEUDO_TOKEN_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?")
_PSEUDO_SEPARATORS = "._-"
_MIN_NAME_PART = 4  # longueur minimale d'un prénom/nom pour servir de signal

# Substitutions arabizi (ADR-0003) pour générer une variante depuis une graphie arabe.
ARABIZI = {"ح": "7", "ق": "9", "ع": "3"}


@dataclass(frozen=True)
class Detection:
    """Un empan détecté par une couche."""

    start: int
    end: int
    entity_type: str
    score: float
    layer: int


# --- Couche 1 : Presidio -----------------------------------------------------
_analyzer = None


def _get_analyzer():
    """Construit l'analyseur Presidio une seule fois (modèles spaCy + recogniseurs maison)."""
    global _analyzer
    if _analyzer is not None:
        return _analyzer

    import logging

    from presidio_analyzer import AnalyzerEngine, Pattern, PatternRecognizer
    from presidio_analyzer.nlp_engine import NlpEngineProvider

    # Presidio émet beaucoup d'avertissements sur les étiquettes spaCy non mappées ;
    # on les tait, elles ne concernent pas les formes fixes que l'on garde.
    logging.getLogger("presidio-analyzer").setLevel(logging.ERROR)

    configuration = {
        "nlp_engine_name": "spacy",
        "models": [
            {"lang_code": "fr", "model_name": "fr_core_news_md"},
            {"lang_code": "en", "model_name": "en_core_web_md"},
        ],
    }
    engine = NlpEngineProvider(nlp_configuration=configuration).create_engine()
    analyzer = AnalyzerEngine(nlp_engine=engine, supported_languages=["fr", "en"])

    # Recogniseurs personnalisés pour les formes que Presidio rate (spike S1).
    for lang in ("fr", "en"):
        analyzer.registry.add_recognizer(
            PatternRecognizer(
                supported_entity=PHONE,
                name="tn_phone_recognizer",
                supported_language=lang,
                patterns=[Pattern("tn_phone", TN_PHONE_PATTERN, 0.45)],
            )
        )
        analyzer.registry.add_recognizer(
            PatternRecognizer(
                supported_entity=IBAN,
                name="iban_lenient_recognizer",
                supported_language=lang,
                patterns=[Pattern("iban_lenient", IBAN_PATTERN, 0.6)],
            )
        )
        analyzer.registry.add_recognizer(
            PatternRecognizer(
                supported_entity=EMAIL,
                name="email_guard_recognizer",
                supported_language=lang,
                patterns=[Pattern("email_guard", GUARD_EMAIL_RE.pattern, 0.9)],
            )
        )

    _analyzer = analyzer
    return _analyzer


def detect_layer1(text: str, lang: str) -> list[Detection]:
    """Couche 1 : e-mails, IBAN et téléphones par expressions régulières (Presidio).

    On restreint l'analyse aux seules formes fixes : sinon la reconnaissance de
    conflits de Presidio peut écarter un téléphone au profit d'une étiquette spaCy
    (CARDINAL, DATE) que l'on ne garde pas, laissant fuiter le numéro.
    """
    analyzer = _get_analyzer()
    engine_lang = PRESIDIO_ENGINE.get(lang, "en")
    results = analyzer.analyze(text=text, language=engine_lang, entities=sorted(PRESIDIO_KEEP))
    return [
        Detection(r.start, r.end, r.entity_type, float(r.score), 1)
        for r in results
        if r.entity_type in PRESIDIO_KEEP
    ]


def _regex_detections(regex, text: str, entity_type: str, score: float) -> list[Detection]:
    """Empans d'une expression régulière, resserrés sur les caractères utiles."""
    out: list[Detection] = []
    for match in regex.finditer(text):
        start, end = match.start(), match.end()
        while end > start and text[end - 1].isspace():
            end -= 1
        if end > start:
            out.append(Detection(start, end, entity_type, score, 1))
    return out


def detect_layer1_patterns(text: str) -> list[Detection]:
    """Couche 1, recogniseur maison d'adresses précises (français et arabe).

    Une adresse (numéro + voie) identifie une personne et doit être masquée
    (a_masquer=true), à la différence d'une ville, qui est un signal de résolution
    d'entité laissé visible.
    """
    out: list[Detection] = []
    out += _regex_detections(ADDRESS_FR_RE, text, ADDRESS, 0.9)
    out += _regex_detections(ADDRESS_AR_RE, text, ADDRESS, 0.9)
    return out


# --- Couche 2 : GLiNER -------------------------------------------------------
_gliner = None


def _get_gliner():
    """Charge le modèle GLiNER une seule fois (depuis le cache local).

    La désérialisation des poids par PyTorch plante (access violation) si un
    traceur Python est actif — c'est le cas sous coverage. On le suspend le temps
    du chargement, puis on le rétablit ; sans traceur, c'est sans effet.
    """
    global _gliner
    if _gliner is None:
        import sys

        import torch
        from gliner import GLiNER

        torch.set_num_threads(1)
        previous_trace = sys.gettrace()
        try:
            sys.settrace(None)
            _gliner = GLiNER.from_pretrained(GLINER_MODEL)
        finally:
            sys.settrace(previous_trace)
    return _gliner


def load_gliner() -> float:
    """Force le chargement de GLiNER et renvoie le temps de chargement en secondes."""
    import time

    global _gliner
    if _gliner is not None:
        return 0.0
    started = time.perf_counter()
    _get_gliner()
    return time.perf_counter() - started


def detect_layer2(text: str, threshold: float = GLINER_THRESHOLD) -> list[Detection]:
    """Couche 2 : noms, lieux, pseudonymes et numéros locaux (GLiNER multilingue)."""
    model = _get_gliner()
    out: list[Detection] = []
    for entity in model.predict_entities(text, list(GLINER_LABELS), threshold=threshold):
        entity_type = GLINER_LABELS.get(entity["label"])
        if entity_type:
            out.append(
                Detection(entity["start"], entity["end"], entity_type, float(entity["score"]), 2)
            )
    return out


# --- Couche 3 : variantes connues de l'utilisateur ---------------------------
# Seuls les identifiants qui identifient une personne sont recherchés ; ville,
# employeur et établissement sont des signaux de résolution d'entité, pas des PII
# à masquer (a_masquer=false dans la vérité terrain).
_KIND_TO_TYPE = {"name": PERSON, "email": EMAIL, "phone": PHONE, "handle": HANDLE}

# Seuil de la comparaison floue pour les variantes de nom (arabizi contracté).
NAME_FUZZY_THRESHOLD = 80.0


def _phone_variants(value: str) -> set[str]:
    """Décline un numéro en ses formats réels (national, pointé, compact, 00216…)."""
    digits = re.sub(r"\D", "", value)
    national = digits[-8:] if len(digits) >= 8 else digits
    out = {value}
    if len(national) == 8:
        a, b, c = national[:2], national[2:5], national[5:]
        out.update({
            national,
            f"{a} {b} {c}", f"{a}.{b}.{c}", f"{a}-{b}-{c}",
            f"00216 {a} {b} {c}", f"00216{national}",
            f"+216 {a} {b} {c}", f"+216{national}",
        })
    return {variant for variant in out if variant}


def _name_variants(value: str) -> set[str]:
    """Nom d'origine + sa transposition arabizi (si graphie arabe)."""
    arabizi = "".join(ARABIZI.get(char, char) for char in value)
    return {variant for variant in {value, arabizi} if variant}


def _find_exact(text: str, lowered: str, needle: str, entity_type: str) -> list[Detection]:
    """Toutes les occurrences (insensibles à la casse) de `needle` dans le texte."""
    if not needle:
        return []
    probe = needle.lower()
    width = len(needle)
    out: list[Detection] = []
    start = lowered.find(probe)
    while start >= 0:
        out.append(Detection(start, start + width, entity_type, 1.0, 3))
        start = lowered.find(probe, start + width)
    return out


def _find_fuzzy(text: str, query: str, entity_type: str, threshold: float) -> list[Detection]:
    """Meilleur empan du texte proche de `query` (arabizi contracté, variantes)."""
    from rapidfuzz import fuzz

    probe = query.lower()
    if len(probe) < 5:
        return []
    alignment = fuzz.partial_ratio_alignment(probe, text.lower(), score_cutoff=threshold)
    if alignment is None:
        return []
    start, end = alignment.dest_start, alignment.dest_end
    # Resserrer l'empan sur les caractères utiles (retirer espaces/ponctuation).
    while start < end and not text[start].isalnum():
        start += 1
    while end > start and not text[end - 1].isalnum():
        end -= 1
    if end <= start:
        return []
    length = end - start
    if not (0.5 * len(query) <= length <= 2 * len(query)):
        return []
    return [Detection(start, end, entity_type, float(alignment.score), 3)]


def _name_parts(ident_pairs: list[tuple[str, str]]) -> tuple[set[str], set[str]]:
    """Jetons latins de prénom/nom (minuscules) et sous-ensemble des noms de famille.

    Décompose chaque variante de nom vérifiée en jetons (ex. « Sahar Bougares » ->
    {sahar, bougares}, « sa7ar bou9ares » -> {sa7ar, bou9ares}). On ne garde que
    les jetons latins assez longs pour servir de signal fiable ; le dernier jeton
    d'une variante est retenu comme nom de famille.
    """
    parts: set[str] = set()
    surnames: set[str] = set()
    for kind, value in ident_pairs:
        if kind != "name":
            continue
        for variant in _name_variants(value):
            tokens = [
                token for token in re.findall(r"[a-z0-9]+", variant.lower())
                if len(token) >= _MIN_NAME_PART and re.search(r"[a-z]", token)
            ]
            parts.update(tokens)
            if tokens:
                surnames.add(tokens[-1])
    return parts, surnames


def _detect_pseudo_variants(
    text: str, parts: set[str], surnames: set[str]
) -> list[Detection]:
    """Pseudos contenant une variante connue du nom : le JETON ENTIER est masqué.

    Deux règles, sur chaque jeton de forme pseudo (lettres/chiffres/`. _ -`) :
    - A (cf. ADR-0003) : le jeton porte un chiffre ou un séparateur, et une variante
      de prénom/nom ouvre le jeton ou l'un de ses segments (« sahar_bz », « sahar93 »,
      « sahar.b.sfax ») ;
    - B : jeton collé sans chiffre ni séparateur formé d'une initiale (une à deux
      lettres) suivie d'un nom de famille connu (« sbougares »).
    Masquer tout le pseudo est le comportement correct : le pseudo entier identifie.
    """
    if not parts:
        return []
    out: list[Detection] = []
    for match in PSEUDO_TOKEN_RE.finditer(text):
        token = match.group()
        if len(token) < 3:
            continue
        low = token.lower()
        structured = any(ch.isdigit() for ch in low) or any(ch in _PSEUDO_SEPARATORS for ch in low)
        hit = False
        if structured:
            segments = [seg for seg in re.split(r"[._-]+", low) if seg]
            hit = any(seg == part or seg.startswith(part)
                      for seg in segments for part in parts)
        else:
            hit = any(low.endswith(surname) and 1 <= len(low) - len(surname) <= 2
                      for surname in surnames)
        if hit:
            out.append(Detection(match.start(), match.end(), HANDLE, 0.7, 3))
    return out


def detect_layer3(
    text: str, ident_pairs: list[tuple[str, str]], threshold: float = NAME_FUZZY_THRESHOLD
) -> list[Detection]:
    """Couche 3 : variantes connues de l'utilisateur, recherche directe + floue."""
    lowered = text.lower()
    out: list[Detection] = []
    for kind, value in ident_pairs:
        entity_type = _KIND_TO_TYPE.get(kind)
        if entity_type is None:
            continue
        if entity_type == PHONE:
            for variant in _phone_variants(value):
                out += _find_exact(text, lowered, variant, PHONE)
        elif entity_type == PERSON:
            for variant in _name_variants(value):
                exact = _find_exact(text, lowered, variant, PERSON)
                # Comparaison floue seulement si la variante n'est pas présente telle quelle.
                out += exact or _find_fuzzy(text, variant, PERSON, threshold)
        else:
            out += _find_exact(text, lowered, value, entity_type)
    # Pseudos qui enchâssent une variante du nom (frontière de mot absente).
    parts, surnames = _name_parts(ident_pairs)
    out += _detect_pseudo_variants(text, parts, surnames)
    return out
