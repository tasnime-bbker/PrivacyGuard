"""Tests du générateur de données synthétiques."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from app.contracts_models import RawCapture

import generer_fixtures as gen

ROOT = gen.ROOT  # racine du dépôt


def _load(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _capture_files(base: Path) -> list[Path]:
    return [p for p in sorted((base / "captures").glob("cap_*.json"))
            if not p.name.endswith(".truth.json")]


# --- Schéma arabizi ----------------------------------------------------------
def test_arabizi_substitutions() -> None:
    assert gen.SUBSTITUTIONS_ARABIZI == {"ح": "7", "ق": "9", "ع": "3"}
    assert gen.to_arabizi("sa{7}ar bou{9}ares") == "sa7ar bou9ares"
    assert gen.to_arabizi("sou{3}ad la{3}roussi") == "sou3ad la3roussi"
    assert gen.to_latin("sa{7}ar bou{9}ares").title() == "Sahar Bougares"


def test_phone_formats_are_guard_safe() -> None:
    fmts = gen.phone_formats("20123456")
    assert set(fmts) == {
        "national_spaced", "national_dotted", "national_compact",
        "intl_spaced", "intl_compact",
    }
    for value in fmts.values():
        assert "+" not in value  # le « + » est refusé par le garde-fou


# --- Reproductibilité --------------------------------------------------------
def test_same_seed_same_bytes(tmp_path: Path) -> None:
    dir_a = tmp_path / "a"
    dir_b = tmp_path / "b"
    gen.generate(7, dir_a, 30)
    gen.generate(7, dir_b, 30)
    files_a = sorted(p.relative_to(dir_a).as_posix() for p in dir_a.rglob("*") if p.is_file())
    files_b = sorted(p.relative_to(dir_b).as_posix() for p in dir_b.rglob("*") if p.is_file())
    assert files_a == files_b and files_a
    for rel in files_a:
        assert (dir_a / rel).read_bytes() == (dir_b / rel).read_bytes()


# --- Captures valides au regard du livrable 1 --------------------------------
def test_captures_are_valid_rawcapture(tmp_path: Path) -> None:
    gen.generate(42, tmp_path, 30)
    caps = _capture_files(tmp_path)
    assert caps
    for path in caps:
        # Validation stricte : passer par le JSON (les datetimes/énumérations y
        # sont des chaînes, que le mode strict n'accepte que depuis du JSON).
        RawCapture.model_validate_json(path.read_text(encoding="utf-8"))


# --- Vérité terrain : positions exactes --------------------------------------
def test_ground_truth_positions_match(tmp_path: Path) -> None:
    gen.generate(42, tmp_path, 40)
    truths = sorted((tmp_path / "captures").glob("*.truth.json"))
    assert truths
    for truth_path in truths:
        truth = _load(truth_path)
        capture = _load(tmp_path / "captures" / f"{truth['capture_id']}.json")
        text = capture["raw_text"]
        assert truth["planted"]
        for item in truth["planted"]:
            assert text[item["start"]:item["end"]] == item["value"]
            assert item["form"] in gen.FORMS


def test_a_masquer_flag_matches_type(tmp_path: Path) -> None:
    gen.generate(42, tmp_path, 40)
    to_mask = gen.TYPES_A_MASQUER
    truths = sorted((tmp_path / "captures").glob("*.truth.json"))
    assert truths
    seen_true = seen_false = False
    for truth_path in truths:
        for item in _load(truth_path)["planted"]:
            assert item["a_masquer"] == (item["type"] in to_mask)
            seen_true |= item["a_masquer"]
            seen_false |= not item["a_masquer"]
    assert seen_true and seen_false  # les deux cas sont réellement présents


def test_address_planted_fr_and_ar(tmp_path: Path) -> None:
    # Une adresse précise (numéro + voie) est une donnée à masquer (a_masquer=true),
    # plantée en français et en arabe dans une partie des captures.
    gen.generate(42, tmp_path, 220)
    langs_with_address = set()
    count = 0
    for truth_path in sorted((tmp_path / "captures").glob("*.truth.json")):
        truth = _load(truth_path)
        for item in truth["planted"]:
            if item["type"] == "ADDRESS":
                assert item["a_masquer"] is True
                langs_with_address.add(truth["lang"])
                count += 1
    assert count >= 20, "trop peu d'adresses plantées"
    assert {"fr", "ar"} <= langs_with_address


# --- Homonymes et volume -----------------------------------------------------
def test_min_labeled_pairs_and_both_classes(tmp_path: Path) -> None:
    stats = gen.generate(42, tmp_path, 220)
    assert stats["labeled_pairs"] >= 200
    assert stats["by_concern"]["user"] > 0
    assert stats["by_concern"]["homonym"] >= 30


def test_all_three_forms_present(tmp_path: Path) -> None:
    stats = gen.generate(42, tmp_path, 220)
    for form in ("standard", "translitteree", "arabizi"):
        assert stats["planted_by_form"][form] > 0


# --- Le garde-fou PII reste vert sur les données générées --------------------
def test_pii_guard_passes(tmp_path: Path) -> None:
    gen.generate(42, tmp_path, 60)
    guard = ROOT / "infra" / "ci" / "check_fixtures_pii.py"
    result = subprocess.run(
        [sys.executable, str(guard), str(tmp_path)],
        capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
