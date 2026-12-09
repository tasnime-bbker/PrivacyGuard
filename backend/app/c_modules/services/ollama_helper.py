"""Shared helper for fast probing of locally installed Ollama models."""
from __future__ import annotations

import json
import urllib.request

from app.c_modules.core.config import settings


def pick_installed_ollama_model(preferred_model: str | None = None) -> str | None:
    """Probe local Ollama `/api/tags` (<0.4s) and return the best installed model, or None."""
    try:
        req = urllib.request.Request(f"{settings.ollama_base_url}/api/tags", method="GET")
        with urllib.request.urlopen(req, timeout=0.4) as resp:
            if resp.status != 200:
                return None
            payload = json.loads(resp.read().decode("utf-8"))
            names = [m.get("name", "") for m in payload.get("models", []) if m.get("name")]
            if not names:
                return None

            candidates = [
                preferred_model or settings.ollama_model,
                "qwen2.5:1.5b",
                "qwen2.5:3b",
                "llama3.2:1b",
                "llama3.2:3b",
                "gemma2:2b",
                "phi3:mini",
            ]
            for cand in candidates:
                if cand in names:
                    return cand
                base = cand.split(":")[0]
                match = next((n for n in names if n == base or n.startswith(f"{base}:")), None)
                if match:
                    return match
            return names[0]
    except Exception:
        return None
