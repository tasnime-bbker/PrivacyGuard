"""Isolated test DB for C0-C8 tests so existing remote_repo tests & dev DB stay unaffected."""
from __future__ import annotations

import os
import pathlib

TEST_DB = pathlib.Path(__file__).resolve().parent / "test_privacyguard_c.db"
if TEST_DB.exists():
    TEST_DB.unlink()

os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{TEST_DB.as_posix()}"
