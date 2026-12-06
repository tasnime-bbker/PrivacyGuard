"""Optional Supabase SDK helper for Auth verification & Storage integration."""
from __future__ import annotations

from functools import lru_cache
from typing import Any

from app.c_modules.core.config import settings


def is_supabase_configured() -> bool:
    return bool(
        settings.supabase_url
        and settings.supabase_anon_key
        and not settings.supabase_url.startswith("https://your-project-ref")
    )


@lru_cache(maxsize=1)
def get_supabase_admin() -> Any | None:
    if not is_supabase_configured() or not settings.supabase_service_role_key:
        return None
    try:
        from supabase import create_client
        return create_client(settings.supabase_url, settings.supabase_service_role_key)
    except Exception:
        return None
