"""Moteur de masquage réversible en trois couches (ADR-0003).

Flux : le document n'est analysé que s'il contient au moins une donnée de
l'utilisateur vérifié (portillon d'occurrence, FR-S31) ; sinon il ne va nulle
part. Les trois couches de détection sont fusionnées, puis les empans qui
identifient une personne sont remplacés par des jetons réversibles.

La table de correspondance jeton -> valeur réelle vit UNIQUEMENT en mémoire :
elle n'est ni écrite sur disque, ni sérialisée, ni journalisée. `mask()` la
renvoie à l'appelant, qui en reste responsable.

Noms de variables en anglais, commentaires en français.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from rapidfuzz import fuzz

from .detectors import (
    ADDRESS,
    EMAIL,
    HANDLE,
    IBAN,
    PERSON,
    PHONE,
    Detection,
    detect_layer1,
    detect_layer1_patterns,
    detect_layer2,
    detect_layer3,
    load_gliner,
)

# Seules ces entités sont masquées : elles identifient une personne (a_masquer=true
# dans la vérité terrain). LOCATION et ORG sont détectées mais laissées visibles —
# ce sont des signaux de résolution d'entité. Une adresse précise (ADDRESS), elle,
# identifie et doit être masquée. Décision confirmée (voir ADR-0003).
MASKABLE_TYPES = frozenset({PERSON, EMAIL, PHONE, HANDLE, IBAN, ADDRESS})

# Nom court du jeton par type d'entité.
_TOKEN_NAME = {PERSON: "PERSON", EMAIL: "EMAIL", PHONE: "PHONE", HANDLE: "HANDLE",
               IBAN: "IBAN", ADDRESS: "ADDRESS"}

# Priorité du type retenu en cas de chevauchement (ADR-0003) : la couche 1 prime
# sur les formes fixes qui ne se discutent pas (e-mail, IBAN — un pseudonyme peut
# être un sous-chaîne d'un e-mail), la couche 3 prime sur les variantes connues de
# l'utilisateur (nom), puis vient le téléphone de la couche 1, enfin la couche 2.
def _rank(detection) -> int:
    if detection.layer == 1 and detection.entity_type in (EMAIL, IBAN):
        return 4
    if detection.layer == 3:
        return 3
    if detection.layer == 1:
        return 2
    return 1  # couche 2 (neuronale)

# Identifiants recherchés pour décider si un empan appartient à l'utilisateur.
_TYPE_TO_KINDS = {PERSON: ("name",), EMAIL: ("email",), PHONE: ("phone",), HANDLE: ("handle",)}

DEFAULT_GATE_THRESHOLD = 85.0  # rapidfuzz partial_ratio, portillon d'occurrence


@dataclass(frozen=True)
class GateMatch:
    """Un identifiant de l'utilisateur retrouvé dans le texte par le portillon."""

    kind: str
    value: str
    score: float


@dataclass(frozen=True)
class MaskSpan:
    """Un empan final à masquer : position, type, propriétaire (user/other)."""

    start: int
    end: int
    entity_type: str
    owner: str
    score: float
    layer: int


# --- Normalisation et lecture des identifiants -------------------------------
def _norm(text: str) -> str:
    """Minuscule et espaces normalisés, pour une comparaison robuste."""
    return re.sub(r"\s+", " ", text).strip().lower()


def _digits(text: str) -> str:
    return re.sub(r"\D", "", text)


def _ident_pairs(identifiers: Sequence[object]) -> list[tuple[str, str]]:
    """Normalise des VerifiedIdentifier (ou des mappings) en couples (kind, value)."""
    pairs: list[tuple[str, str]] = []
    for ident in identifiers:
        if isinstance(ident, Mapping):
            kind, value = ident.get("kind"), ident.get("value")
        else:
            kind, value = getattr(ident, "kind", None), getattr(ident, "value", None)
        kind = getattr(kind, "value", kind)  # énumération -> chaîne
        if kind and value:
            pairs.append((str(kind), str(value)))
    return pairs


# --- (a) Portillon d'occurrence (FR-S31) -------------------------------------
def occurrence_gate(
    text: str, identifiers: Sequence[object], *, threshold: float = DEFAULT_GATE_THRESHOLD
) -> list[GateMatch] | None:
    """Le texte contient-il au moins une donnée de l'utilisateur vérifié ?

    Renvoie la liste des identifiants retrouvés, ou None si aucun n'apparaît —
    auquel cas le document ne doit aller nulle part. Comparaison exacte et floue
    (rapidfuzz), sans modèle.
    """
    normalized = _norm(text)
    text_digits = _digits(text)
    matches: list[GateMatch] = []
    for kind, value in _ident_pairs(identifiers):
        normalized_value = _norm(value)
        if not normalized_value:
            continue
        if kind == "phone":
            value_digits = _digits(value)
            if value_digits and value_digits in text_digits:
                matches.append(GateMatch(kind, value, 100.0))
            continue
        if normalized_value in normalized:
            matches.append(GateMatch(kind, value, 100.0))
            continue
        score = fuzz.partial_ratio(normalized_value, normalized)
        if score >= threshold:
            matches.append(GateMatch(kind, value, score))
    return matches or None


# --- (b) Détection en trois couches ------------------------------------------
def detect(
    text: str,
    identifiers: Sequence[object],
    *,
    lang: str = "en",
    use_gliner: bool = True,
    use_arabizi: bool = True,
    use_handle: bool = True,
) -> list[Detection]:
    """Union brute des détections des trois couches (empans possiblement redondants)."""
    # GLiNER (PyTorch) doit être chargé AVANT spaCy (couche 1) : sur Windows, charger
    # le modèle après une inférence spaCy provoque un conflit natif (access violation).
    if use_gliner:
        load_gliner()
    detections = detect_layer1(text, lang)
    detections += detect_layer1_patterns(text, use_arabizi=use_arabizi, use_handle=use_handle)
    if use_gliner:
        detections += detect_layer2(text)
    detections += detect_layer3(text, _ident_pairs(identifiers))
    return detections


# --- (c) Fusion des empans ---------------------------------------------------
def _resolve_owner(span_text: str, entity_type: str, ident_pairs: list[tuple[str, str]]) -> str:
    """Décide si un empan appartient à l'utilisateur (user) ou à un tiers (other)."""
    normalized_span = _norm(span_text)
    span_digits = _digits(span_text)
    kinds = _TYPE_TO_KINDS.get(entity_type, ())
    for kind, value in ident_pairs:
        if kind not in kinds:
            continue
        if entity_type == PHONE:
            value_digits = _digits(value)
            if value_digits and value_digits == span_digits:
                return "user"
            continue
        normalized_value = _norm(value)
        if not normalized_value:
            continue
        if normalized_value in normalized_span or normalized_span in normalized_value:
            return "user"
        if fuzz.ratio(normalized_value, normalized_span) >= 85.0:
            return "user"
    return "other"


def fuse(
    text: str, detections: Sequence[Detection], identifiers: Sequence[object]
) -> list[MaskSpan]:
    """Fusionne les détections masquables en empans finaux sans chevauchement.

    On ne retient que les types masquables. Les détections qui se chevauchent
    sont regroupées : l'empan couvre toute la zone (masqué dans tous les cas,
    ADR-0003), le type retenu est celui de la détection la plus prioritaire, et
    le propriétaire est « user » dès qu'une variante connue (couche 3) participe.
    """
    maskable = [d for d in detections if d.entity_type in MASKABLE_TYPES]
    if not maskable:
        return []

    ordered = sorted(maskable, key=lambda d: (d.start, d.end))
    ident_pairs = _ident_pairs(identifiers)
    spans: list[MaskSpan] = []

    group = [ordered[0]]
    group_end = ordered[0].end
    for detection in ordered[1:]:
        if detection.start < group_end:  # chevauche la composante courante
            group.append(detection)
            group_end = max(group_end, detection.end)
        else:
            spans.append(_merge_group(text, group, ident_pairs))
            group = [detection]
            group_end = detection.end
    spans.append(_merge_group(text, group, ident_pairs))
    return spans


def _merge_group(
    text: str, group: list[Detection], ident_pairs: list[tuple[str, str]]
) -> MaskSpan:
    start = min(d.start for d in group)
    end = max(d.end for d in group)
    representative = max(group, key=lambda d: (_rank(d), d.score))
    owner = (
        "user"
        if any(d.layer == 3 for d in group)
        else _resolve_owner(text[start:end], representative.entity_type, ident_pairs)
    )
    return MaskSpan(start, end, representative.entity_type, owner, representative.score,
                    representative.layer)


def masked_spans(
    text: str,
    identifiers: Sequence[object],
    *,
    lang: str = "en",
    use_gliner: bool = True,
    use_arabizi: bool = True,
    use_handle: bool = True,
) -> list[MaskSpan]:
    """Empans finaux à masquer (détection + fusion), triés par position."""
    detections = detect(text, identifiers, lang=lang, use_gliner=use_gliner,
                        use_arabizi=use_arabizi, use_handle=use_handle)
    spans = fuse(text, detections, identifiers)
    return sorted(spans, key=lambda s: s.start)


# --- (d) mask() / unmask() ---------------------------------------------------
def _token_for(owner: str, entity_type: str, counters: dict[tuple[str, str], int]) -> str:
    """Forge un jeton, numéroté selon l'ordre d'apparition par (propriétaire, type)."""
    name = _TOKEN_NAME[entity_type]
    key = (owner, entity_type)
    counters[key] = counters.get(key, 0) + 1
    index = counters[key]
    if owner == "user":
        # Le premier identifiant de l'utilisateur n'est pas indicé (<USER_EMAIL>).
        return f"<USER_{name}>" if index == 1 else f"<USER_{name}_{index}>"
    return f"<OTHER_{name}_{index}>"


def mask(
    text: str,
    identifiers: Sequence[object],
    *,
    lang: str = "en",
    use_gliner: bool = True,
    use_arabizi: bool = True,
    use_handle: bool = True,
) -> tuple[str, dict[str, str]]:
    """Masque le texte et renvoie (texte_masqué, table_de_correspondance_en_mémoire).

    Les jetons distinguent l'utilisateur (<USER_PERSON>, <USER_EMAIL>…) des tiers
    (<OTHER_PERSON_1>…). Une même valeur de surface reçoit toujours le même jeton,
    ce qui rend la numérotation reproductible. La table renvoyée ne doit jamais
    être persistée.
    """
    spans = masked_spans(text, identifiers, lang=lang, use_gliner=use_gliner,
                         use_arabizi=use_arabizi, use_handle=use_handle)

    mapping: dict[str, str] = {}  # jeton -> valeur d'origine
    token_of: dict[tuple[str, str, str], str] = {}  # (owner, type, surface) -> jeton
    counters: dict[tuple[str, str], int] = {}

    # Attribution dans l'ordre d'apparition (empans déjà triés par position).
    for span in spans:
        surface = text[span.start:span.end]
        key = (span.owner, span.entity_type, surface)
        if key not in token_of:
            token = _token_for(span.owner, span.entity_type, counters)
            token_of[key] = token
            mapping[token] = surface

    # Substitution de droite à gauche pour préserver les positions.
    out = text
    for span in sorted(spans, key=lambda s: s.start, reverse=True):
        surface = text[span.start:span.end]
        token = token_of[(span.owner, span.entity_type, surface)]
        out = out[:span.start] + token + out[span.end:]
    return out, mapping


def unmask(masked_text: str, mapping: Mapping[str, str]) -> str:
    """Restaure le texte d'origine à partir de la table de correspondance."""
    out = masked_text
    # Jetons les plus longs d'abord : évite que <USER_PERSON> n'altère <USER_PERSON_2>.
    for token in sorted(mapping, key=len, reverse=True):
        out = out.replace(token, mapping[token])
    return out


def process(
    text: str,
    identifiers: Sequence[object],
    *,
    lang: str = "en",
    use_gliner: bool = True,
    use_arabizi: bool = True,
    use_handle: bool = True,
) -> tuple[str, dict[str, str]] | None:
    """Portillon puis masquage : renvoie (texte_masqué, table) ou None si le
    document ne contient aucune donnée de l'utilisateur (il ne part alors nulle part).
    """
    if occurrence_gate(text, identifiers) is None:
        return None
    return mask(text, identifiers, lang=lang, use_gliner=use_gliner,
                use_arabizi=use_arabizi, use_handle=use_handle)
