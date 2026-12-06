from __future__ import annotations

from datetime import datetime
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from .scan_archive import canonical_json, digest


class RawCaptureV2(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    user_id: UUID
    platform: str = Field(min_length=1)
    url: str
    mode: str = Field(pattern="^(profile|public_search|verified_email)$")
    collected_at: AwareDatetime
    content_hash: str = Field(pattern="^[a-f0-9]{64}$")
    text: str
    metadata: dict


def raw_captures(scan_id: str, user_id: str, collected_at: str, snapshot: dict) -> list[RawCaptureV2]:
    captures = []

    def add(platform: str, url: str, mode: str, content: dict, text: str) -> None:
        value = {"platform": platform, "url": url, "mode": mode, "text": text, "metadata": content}
        content_hash = digest(canonical_json(value))
        captures.append(RawCaptureV2(id=uuid5(NAMESPACE_URL, f"{scan_id}:{content_hash}"), user_id=UUID(user_id),
                                    collected_at=datetime.fromisoformat(collected_at), content_hash=content_hash, **value))

    for candidate in snapshot["selected_candidates"]:
        add("IDCrawl", candidate.get("profile", ""), "profile", candidate, candidate.get("display_name", ""))
    if idcrawl := snapshot.get("idcrawl_data"):
        add("IDCrawl", "", "public_search", idcrawl, "")
    for run in snapshot["agent_runs"]:
        add(run.get("platform", run["source"]), run.get("profile", ""), "profile", run, run.get("message") or "")
    for result in snapshot["results"]:
        add("Public Search", result.get("url", ""), "public_search", result,
            "\n".join(value for value in (result.get("title"), result.get("snippet")) if isinstance(value, str)))
    for result in snapshot.get("email_checks", []):
        add(result["provider"], "", "verified_email", result, result["status"])
    return captures
