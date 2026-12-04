"""Moteur de masquage réversible en trois couches (ADR-0003).

Remplace les données personnelles par des jetons RÉVERSIBLES avant tout envoi à
un modèle. La table de correspondance vit en mémoire et n'est JAMAIS persistée
ni versionnée. Chemin sensible. Propriétaires : A, B (2 approbations).
"""

from .detectors import (
    GLINER_LABELS,
    GLINER_MODEL,
    GLINER_THRESHOLD,
    Detection,
    detect_layer1,
    detect_layer1_patterns,
    detect_layer2,
    detect_layer3,
    load_gliner,
)
from .masking import (
    DEFAULT_GATE_THRESHOLD,
    MASKABLE_TYPES,
    GateMatch,
    MaskSpan,
    detect,
    fuse,
    mask,
    masked_spans,
    occurrence_gate,
    process,
    unmask,
)

__version__ = "0.1.0"

__all__ = [
    "DEFAULT_GATE_THRESHOLD",
    "Detection",
    "GLINER_LABELS",
    "GLINER_MODEL",
    "GLINER_THRESHOLD",
    "GateMatch",
    "MASKABLE_TYPES",
    "MaskSpan",
    "detect",
    "detect_layer1",
    "detect_layer1_patterns",
    "detect_layer2",
    "detect_layer3",
    "fuse",
    "load_gliner",
    "mask",
    "masked_spans",
    "occurrence_gate",
    "process",
    "unmask",
]
