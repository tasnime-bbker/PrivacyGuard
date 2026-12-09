#!/usr/bin/env python3
"""Exporte le JSON Schema de chaque modèle de contrat.

Écrit un fichier versionné par modèle dans contracts/jsonschema/
(raw_capture.v1.json, finding.v1.json, masked_document.v1.json,
verified_identifier.v1.json, fraud_verdict.v1.json, persona.v1.json,
risk.v1.json, simulation.v1.json). À lancer depuis la racine
du dépôt :

    python backend/app/contracts_models/export_schemas.py

Un argument optionnel permet de choisir le dossier cible (utilisé par les tests).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Permet l'import du paquet qu'on soit lancé comme script autonome ou importé.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.contracts_models.fraud import FraudVerdict  # noqa: E402
from app.contracts_models.models import (  # noqa: E402
    Finding,
    MaskedDocument,
    RawCapture,
    VerifiedIdentifier,
)
from app.contracts_models.persona import PersonaSheet  # noqa: E402
from app.contracts_models.risk import RiskAssessment  # noqa: E402
from app.contracts_models.simulation import SimulationSchema  # noqa: E402

SCHEMA_VERSION = "v1"

# Nom de fichier (en snake_case) -> modèle.
MODELS = {
    "raw_capture": RawCapture,
    "finding": Finding,
    "masked_document": MaskedDocument,
    "verified_identifier": VerifiedIdentifier,
    "fraud_verdict": FraudVerdict,
    "persona": PersonaSheet,
    "risk": RiskAssessment,
    # I-12 : SimulationMessage et SimulationDebrief réunis dans un seul fichier.
    "simulation": SimulationSchema,
}


def _default_target() -> Path:
    """Dossier contracts/jsonschema/ à la racine du dépôt."""
    return Path(__file__).resolve().parents[3] / "contracts" / "jsonschema"


def export_all(target_dir: Path) -> list[Path]:
    """Écrit tous les schémas dans target_dir et renvoie les chemins produits.

    Sérialisation déterministe (clés triées) pour que deux exports identiques
    produisent exactement les mêmes octets.
    """
    target_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name, model in MODELS.items():
        schema = model.model_json_schema()
        payload = json.dumps(schema, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        path = target_dir / f"{name}.{SCHEMA_VERSION}.json"
        path.write_text(payload, encoding="utf-8", newline="\n")
        written.append(path)
    return written


def main(argv: list[str]) -> int:
    target = Path(argv[1]) if len(argv) > 1 else _default_target()
    for path in export_all(target):
        print(f"écrit : {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
