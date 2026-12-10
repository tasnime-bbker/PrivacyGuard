from __future__ import annotations

from typing import Any, Literal

RUN_FIELDS = ("source", "platform", "state", "message", "profile", "record_count", "image_count", "facebook_profile_access")
PROFILE_FIELDS = {
    "Instagram": ("name", "username", "bio", "category", "followers", "following", "post_count"),
    "LinkedIn": ("fullName", "headline", "companyName", "addressWithCountry", "about"),
    "Facebook": ("name", "about", "about_work_and_education", "about_places"),
}
PREVIEW_FIELDS = ("url", "kind", "title", "snippet", "name_in_preview", "tag_in_preview", "group_or_page_name")
INTERACTION_FIELDS = ("post_owner_name", "post_owner_linkedin_url", "post_linkedin_url", "post_caption", "commentary")
COMMENT_FIELDS = ("commenter_name", "comment_text", "comment_date", "post_url", "comment_url")


def select_fields(row: dict, fields: tuple[str, ...]) -> dict:
    return {field: row[field] for field in fields if field in row}


def select_rows(rows: Any, fields: tuple[str, ...]) -> list[dict]:
    return [select_fields(row, fields) for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def interaction_preview(record: dict) -> dict:
    preview = select_fields(record, INTERACTION_FIELDS)
    # Older LinkedIn archives may contain the original nested fields only.
    if isinstance(post := record.get("post"), dict):
        preview["post"] = select_fields(post, ("linkedinUrl", "shareLinkedinUrl", "content"))
        if isinstance(author := post.get("author"), dict):
            preview["post"]["author"] = select_fields(author, ("name", "linkedinUrl"))
    return preview


def run_preview(run: dict) -> dict:
    preview = select_fields(run, RUN_FIELDS)
    platform = run.get("platform")
    if isinstance(profile := run.get("profile_data"), dict):
        preview["profile_data"] = select_fields(profile, PROFILE_FIELDS.get(platform, PROFILE_FIELDS["Facebook"]))
    if platform == "Instagram":
        preview["records"] = select_rows(run.get("records"), ("url", "date", "kind", "caption"))
    elif platform == "LinkedIn":
        preview["records"] = select_rows(run.get("records"), PROFILE_FIELDS["LinkedIn"])
        preview["linkedin_post_comments"] = select_rows(run.get("linkedin_post_comments"), COMMENT_FIELDS)
        actors = run.get("actors")
        for actor in actors if isinstance(actors, list) else []:
            if isinstance(actor, dict) and (actor.get("key") == "interactions" or actor.get("label") == "LinkedIn Interactions"):
                rows = actor.get("records")
                if isinstance(rows, list):
                    preview["actors"] = [{**select_fields(actor, ("key", "label")), "records": [
                        interaction_preview(row) for row in rows if isinstance(row, dict)
                    ]}]
                break
    if isinstance(dork := run.get("dork"), dict) and "previews" in dork:
        preview["dork"] = {
            **select_fields(dork, ("pages_searched", "results_seen", "state", "message")),
            "previews": select_rows(dork["previews"], PREVIEW_FIELDS),
        }
    return preview


def scan_page_state(
    summary: dict, session: dict | None,
) -> Literal["start", "profiles", "collecting", "ready"]:
    platform_capture = any(
        run.get("state") in {"complete", "partial"}
        for run in summary.get("agent_runs", [])
        if isinstance(run, dict)
    )
    public_capture = summary.get("search_status") == "complete" or bool(summary.get("results"))
    if session is None:
        return "ready" if public_capture or platform_capture else "start"

    stopped = session.get("stopped")
    tasks = session.get("tasks", {})
    if not stopped and any(not task.done() for task in tasks.values()):
        return "collecting"
    if platform_capture or (public_capture and (
        session.get("public_results_requested") or session.get("platform_collection_done") or stopped
    )):
        return "ready"
    if stopped or not (session.get("discovery_state") or session.get("search_started")):
        return "start"
    return "profiles"


def results_page(summary: dict, state: str) -> dict:
    if state != "ready":
        return {"state": state, "results": [], "agent_runs": []}
    fields = ("results", "sources", "search_status", "search_error", "search_queries")
    return {
        **select_fields(summary, fields),
        "state": state,
        "agent_runs": [run_preview(run) for run in summary.get("agent_runs", [])],
    }
