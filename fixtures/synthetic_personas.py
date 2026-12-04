"""Synthetic Persona Generator (FR/AR/Latin names, +216 phones) — Zero real PII."""
from __future__ import annotations

import random

FIRST_NAMES = ["Amine", "Yasmine", "Mehdi", "Salma", "Nabil", "Ines", "Rami", "Kenza"]
LAST_NAMES = ["Ben Ali", "Trabelsi", "Gharbi", "Mansouri", "Jaziri", "Khelifi"]
CITIES = ["Tunis", "Sfax", "Sousse", "Ariana", "Bizerte", "Nabeul"]
EMPLOYERS = ["NovaTech Tunisie", "Atlas Cloud", "Méditerranée Digital", "Horizon FinTech"]
SCHOOLS = ["INSAT", "ENSI", "FST Tunis", "IHEC Carthage"]


def generate_synthetic_persona(seed: int = 42) -> dict[str, str]:
    rng = random.Random(seed)
    first = rng.choice(FIRST_NAMES)
    last = rng.choice(LAST_NAMES)
    full_name = f"{first} {last}"
    slug = f"{first.lower()}.{last.lower().replace(' ', '')}"
    phone_num = f"+216 {rng.choice([20, 22, 50, 55, 98])} {rng.randint(100, 999)} {rng.randint(100, 999)}"
    return {
        "name": full_name,
        "email": f"{slug}@example.tn",
        "phone": phone_num,
        "handle": f"@{first.lower()}_{rng.randint(10, 99)}",
        "city": rng.choice(CITIES),
        "employer": rng.choice(EMPLOYERS),
        "school": rng.choice(SCHOOLS),
    }
