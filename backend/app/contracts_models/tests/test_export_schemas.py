"""Tests de l'export des JSON Schema."""

from __future__ import annotations

import json
from pathlib import Path

from app.contracts_models.export_schemas import (
    MODELS,
    SCHEMA_VERSION,
    _default_target,
    export_all,
)


def test_export_writes_one_file_per_model(tmp_path: Path) -> None:
    written = export_all(tmp_path)
    assert len(written) == len(MODELS)
    for name in MODELS:
        path = tmp_path / f"{name}.{SCHEMA_VERSION}.json"
        assert path.exists()
        schema = json.loads(path.read_text(encoding="utf-8"))
        assert "properties" in schema
        assert "title" in schema


def test_export_is_deterministic(tmp_path: Path) -> None:
    dir_a = tmp_path / "a"
    dir_b = tmp_path / "b"
    export_all(dir_a)
    export_all(dir_b)
    for name in MODELS:
        bytes_a = (dir_a / f"{name}.{SCHEMA_VERSION}.json").read_bytes()
        bytes_b = (dir_b / f"{name}.{SCHEMA_VERSION}.json").read_bytes()
        assert bytes_a == bytes_b


def test_committed_schemas_are_up_to_date(tmp_path: Path) -> None:
    # Échoue si un modèle a changé sans régénérer contracts/jsonschema/.
    committed = _default_target()
    export_all(tmp_path)
    for name in MODELS:
        fresh = (tmp_path / f"{name}.{SCHEMA_VERSION}.json").read_bytes()
        on_disk = (committed / f"{name}.{SCHEMA_VERSION}.json").read_bytes()
        assert fresh == on_disk, (
            f"{name}.{SCHEMA_VERSION}.json périmé : relancer "
            "python backend/app/contracts_models/export_schemas.py"
        )
