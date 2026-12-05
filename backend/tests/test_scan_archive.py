import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import pytest

from app.services.raw_capture import RawCaptureV2, raw_captures
from app.services.scan_archive import ArchiveError, MockArchive, ScanArchive


def test_mock_mirror_verifies_bytes_excludes_credentials_and_deletes_remote_only(tmp_path):
    account = str(uuid4())
    scan = str(uuid4())
    source = tmp_path / "session"
    source.mkdir()
    image = source / "image.jpg"
    image.write_bytes(b"synthetic binary image")
    (source / "fb_cookies.json").write_text("synthetic restricted artifact", encoding="utf-8")
    (source / "progress.log").write_text('Authorization: Bearer synthetic-token-12345', encoding="utf-8")
    snapshot = {"selected_candidates": [], "agent_runs": [], "results": [{"url": "https://example.org/scan"}]}

    async def exercise():
        store = MockArchive()
        archive = ScanArchive(store, bytes(32), 30)
        await archive.mirror(scan, account, datetime.now(timezone.utc).isoformat(), source, snapshot)
        row = await store.get(scan, account)
        assert row["archive_state"] == "complete"
        assert set(entry["path"] for entry in row["excluded_files"]) == {"fb_cookies.json", "progress.log"}
        assert store.objects == {"session/image.jpg": image.read_bytes()}
        index = next(iter(store.tables["scrape_results"].values()))
        assert "https://example.org" not in str(index)
        await archive.delete(scan, str(uuid4()))
        assert await store.get(scan, account) is not None
        row["expires_at"] = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
        await store.put("scan_sessions", row)
        await archive.cleanup()
        assert store.objects == {}
        assert store.tables["scrape_results"] == {}
        assert await store.get(scan, account) is None
        assert image.exists()

    asyncio.run(exercise())


def test_archive_reports_checksum_failure(tmp_path):
    class MismatchedArchive(MockArchive):
        async def download(self, key):
            return b"wrong bytes"

    async def exercise():
        store = MismatchedArchive()
        archive = ScanArchive(store, bytes(32), 30)
        (tmp_path / "results.json").write_bytes(b"{}")
        scan, owner = str(uuid4()), str(uuid4())
        with pytest.raises(ArchiveError, match="SHA-256 mismatch"):
            await archive.mirror(scan, owner, datetime.now(timezone.utc).isoformat(), tmp_path,
                                 {"selected_candidates": [], "agent_runs": [], "results": []})
        assert (await store.get(scan, owner))["archive_state"] == "failed"

    asyncio.run(exercise())


def test_raw_capture_contract_and_adapter():
    fixture = Path(__file__).resolve().parents[2] / "fixtures/raw_capture_v2_example.json"
    RawCaptureV2.model_validate_json(fixture.read_bytes())
    snapshot = {"selected_candidates": [], "agent_runs": [], "results": [{"url": "https://example.org/", "title": "Synthetic"}]}
    scan, owner = str(uuid4()), str(uuid4())
    now = datetime.now(timezone.utc).isoformat()
    first, = raw_captures(scan, owner, now, snapshot)
    second, = raw_captures(scan, owner, now, snapshot)
    assert first == second and first.mode == "public_search"
