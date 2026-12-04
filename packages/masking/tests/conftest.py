"""Fixtures communes des tests de masquage.

Les variables d'environnement sont posées AVANT tout import des bibliothèques
natives (spaCy, PyTorch) : partage d'OpenMP sans conflit et chargement des
modèles depuis le cache local, sans accès réseau (exigence : aucun réseau
pendant les tests).

Noms de variables en anglais, commentaires en français.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

ROOT = Path(__file__).resolve().parents[3]
PACKAGES = ROOT / "packages"
if str(PACKAGES) not in sys.path:
    sys.path.insert(0, str(PACKAGES))

import pytest  # noqa: E402
from contracts_models import VerifiedIdentifier  # noqa: E402


def _load_identifiers(identity: dict) -> list[VerifiedIdentifier]:
    """Convertit les identifiants d'une identité en objets VerifiedIdentifier stricts."""
    return [
        VerifiedIdentifier.model_validate_json(json.dumps(item, ensure_ascii=False))
        for item in identity["verified_identifiers"]
    ]


# GLiNER (PyTorch) doit être chargé avant spaCy : sur Windows, charger le modèle
# après une inférence spaCy provoque un conflit natif. On précharge donc GLiNER
# avant le premier test, mais seulement si des tests qui l'utilisent sont collectés
# (les suites rapides restent rapides).
_NEEDS_GLINER = False


def pytest_collection_modifyitems(config, items) -> None:
    global _NEEDS_GLINER
    _NEEDS_GLINER = any("test_spike_cases" in item.nodeid for item in items)


@pytest.fixture(scope="session", autouse=True)
def _preload_gliner() -> None:
    # GLiNER (PyTorch) doit être chargé avant toute inférence spaCy (couche 1) :
    # sur Windows, l'ordre inverse provoque un conflit natif (access violation).
    # La capture de sortie de pytest déclenche aussi ce plantage ; la suite est
    # donc exécutée sans capture (--capture=no, voir addopts dans pyproject.toml).
    if _NEEDS_GLINER:
        from masking import load_gliner

        load_gliner()


@pytest.fixture(scope="session")
def root() -> Path:
    return ROOT


@pytest.fixture(scope="session")
def identities() -> dict[str, dict]:
    base = ROOT / "fixtures" / "identities"
    return {
        path.stem: json.loads(path.read_text(encoding="utf-8"))
        for path in sorted(base.glob("user_*.json"))
    }


@pytest.fixture(scope="session")
def identifiers(identities: dict[str, dict]) -> dict[str, list[VerifiedIdentifier]]:
    return {user_id: _load_identifiers(identity) for user_id, identity in identities.items()}


@pytest.fixture(scope="session")
def captures() -> list[tuple[dict, dict]]:
    """Liste de (capture, vérité terrain) pour les 220 fixtures."""
    base = ROOT / "fixtures" / "captures"
    out: list[tuple[dict, dict]] = []
    for path in sorted(base.glob("cap_*.json")):
        if path.name.endswith(".truth.json"):
            continue
        truth = base / f"{path.stem}.truth.json"
        out.append((
            json.loads(path.read_text(encoding="utf-8")),
            json.loads(truth.read_text(encoding="utf-8")),
        ))
    return out


@pytest.fixture(scope="session")
def user_identifiers(identifiers: dict[str, list[VerifiedIdentifier]]) -> list[VerifiedIdentifier]:
    """Identifiants de l'utilisateur cible (user_0001), présent dans toutes les captures."""
    return identifiers["user_0001"]
