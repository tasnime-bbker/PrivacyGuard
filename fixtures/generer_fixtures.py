#!/usr/bin/env python3
"""Générateur de données synthétiques — fixtures PrivacyGuard. Propriétaire : B.

Produit des identités synthétiques et des captures (objets RawCapture valides au
regard de backend/app/contracts_models) accompagnées de leur VÉRITÉ TERRAIN, pour
mesurer automatiquement le rappel du moteur de masquage à trois couches
(voir docs/adr/0003-architecture-du-masquage.md).

Garanties :
  - Aucune donnée réelle. E-mails sur domaines réservés (RFC 2606/6761),
    téléphones au format tunisien national (20 123 456) ou international « 00216 ».
    Jamais de « + » : le garde-fou infra/ci/check_fixtures_pii.py refuse tout
    numéro préfixé « + », et ce fichier n'est pas de notre ressort.
  - Déterministe : à graine égale, octets égaux (un test le vérifie).

Lancer depuis la racine du dépôt :
    python fixtures/generer_fixtures.py --seed 42

Noms de variables en anglais, commentaires en français.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.contracts_models import (  # noqa: E402
    CaptureMode,
    CaptureSource,
    IdentifierKind,
    RawCapture,
    VerifiedIdentifier,
    sha256_hex,
)

# --- Arabizi -----------------------------------------------------------------
# Lettre arabe -> chiffre latin de substitution (source ADR-0003).
SUBSTITUTIONS_ARABIZI = {"ح": "7", "ق": "9", "ع": "3"}

# Formes sous lesquelles une même donnée peut apparaître ; le rappel est mesuré
# séparément sur chacune.
FORMS = ("standard", "translitteree", "arabizi")

# Types à MASQUER (une fuite si le masquage les manque) par opposition aux
# attributs qui servent à l'Entity Resolution (distinguer les homonymes) et
# restent donc visibles. Une ville (LOCATION) ou un employeur/établissement (ORG)
# n'identifie personne à lui seul : a_masquer=false. Une adresse précise (ADDRESS :
# numéro + voie) identifie, elle : a_masquer=true. Détecter et masquer sont deux
# décisions distinctes (voir ADR-0003).
TYPES_A_MASQUER = {"PERSON", "EMAIL_ADDRESS", "PHONE_NUMBER", "HANDLE", "IBAN_CODE", "ADDRESS"}

# Un nom est décrit par un squelette latin où {7}=ح, {9}=ق, {3}=ع.
_MARKER_LATIN = {"{7}": "h", "{9}": "g", "{3}": ""}
_MARKER_LATIN_ALT = {"{7}": "h", "{9}": "q", "{3}": ""}
_MARKER_ARABIZI = {"{7}": "7", "{9}": "9", "{3}": "3"}


def _apply(skeleton: str, table: dict[str, str]) -> str:
    for marker, repl in table.items():
        skeleton = skeleton.replace(marker, repl)
    return skeleton


def to_latin(skeleton: str, alt: bool = False) -> str:
    """Translittération latine d'un squelette de nom (ح->h, ق->g|q, ع->∅)."""
    return _apply(skeleton, _MARKER_LATIN_ALT if alt else _MARKER_LATIN)


def to_arabizi(skeleton: str) -> str:
    """Forme arabizi d'un squelette de nom (ح->7, ق->9, ع->3)."""
    return _apply(skeleton, _MARKER_ARABIZI)


def _dedup(values: list[str]) -> list[str]:
    seen: list[str] = []
    for v in values:
        if v not in seen:
            seen.append(v)
    return seen


def build_name(arabic: str, skeleton: str) -> dict[str, object]:
    """Décline un nom dans les trois formes à partir de son squelette."""
    return {
        "ar": arabic,
        "latin": _dedup([to_latin(skeleton).title(), to_latin(skeleton, alt=True).title()]),
        "arabizi": _dedup([to_arabizi(skeleton)]),
    }


# --- Téléphones (tous les formats sûrs vis-à-vis du garde-fou) ---------------
def phone_formats(national8: str) -> dict[str, str]:
    """Décline un numéro national à 8 chiffres dans ses formats réels sûrs."""
    d = national8
    spaced = f"{d[0:2]} {d[2:5]} {d[5:8]}"
    return {
        "national_spaced": spaced,          # 20 123 456
        "national_dotted": f"{d[0:2]}.{d[2:5]}.{d[5:8]}",  # 20.123.456
        "national_compact": d,              # 20123456
        "intl_spaced": f"00216 {spaced}",   # 00216 20 123 456
        "intl_compact": f"00216{d}",        # 0021620123456
    }


# --- Référentiel synthétique -------------------------------------------------
TARGET_USER_ID = "user_0001"

# Nom partagé par l'utilisateur et ses homonymes (couvre ح->7 et ق->9).
SHARED_NAME = build_name("سحر بوقارس", "sa{7}ar bou{9}ares")
# Noms de tiers (couvrent ع->3) plantés dans certaines captures.
THIRD_AIN = build_name("سعاد العروسي", "sou{3}ad la{3}roussi")
THIRD_PLAIN = build_name("مهدي الطرابلسي", "mehdi trabelsi")

CITIES = [
    {"latin": "Tunis", "ar": "تونس"},
    {"latin": "Ariana", "ar": "أريانة"},
    {"latin": "Sfax", "ar": "صفاقس"},
    {"latin": "Sousse", "ar": "سوسة"},
    {"latin": "Bizerte", "ar": "بنزرت"},
    {"latin": "Nabeul", "ar": "نابل"},
]

# Voies synthétiques (français / arabe) pour composer des adresses précises.
# Une adresse = numéro + voie : donnée personnelle, à masquer (ADDRESS).
STREETS = [
    {"fr": "rue de Carthage", "ar": "نهج قرطاج"},
    {"fr": "avenue Habib Bourguiba", "ar": "شارع الحبيب بورقيبة"},
    {"fr": "rue des Oliviers", "ar": "نهج الزياتين"},
    {"fr": "impasse des Jasmins", "ar": "نهج الياسمين"},
    {"fr": "avenue de la Liberté", "ar": "شارع الحرية"},
    {"fr": "rue Ibn Khaldoun", "ar": "نهج ابن خلدون"},
]
# Numéros de voirie, distincts par persona.
STREET_NUMBERS = [12, 7, 23, 5, 18, 31]

# (id, rôle, index ville, employeur, établissement, tél national, pseudos, e-mails, slug)
_PERSONA_SPECS = [
    ("user_0001", "target", 0, "SoftTech SARL", "Faculté des Sciences de Tunis",
     "20123456", ["sahar_fst", "sahar.bougares"], ["sahar.bougares@example.com"], "sahar-tunis"),
    ("user_0002", "homonym", 2, "AgriSud SA", "ISET Sousse",
     "21655443", ["sahar.b.sfax"], ["sahar.b.sfax@example.org"], "sahar-sfax"),
    ("user_0003", "homonym", 3, "Clinique des Oliviers", "IHEC Carthage",
     "29330077", ["sbougares"], ["s.bougares@example.net"], "sahar-sousse"),
    ("user_0004", "homonym", 1, "MediaNord", "Lycée Pilote Ariana",
     "25884411", ["sahar93"], ["sahar.bougares93@example.com"], "sahar-ariana"),
    ("user_0005", "homonym", 4, "BanqueExemple", "ENIT",
     "27119966", ["sahar_bz"], ["sahar.bz@privacyguard.example"], "sahar-bizerte"),
    ("user_0006", "homonym", 5, "Institut Carthage", "ISET Sousse",
     "24550022", ["sbg_nabeul"], ["s.bougares.nabeul@example.org"], "sahar-nabeul"),
]

GENRES = ["annuaire", "social_profile", "forum", "breach", "press"]
GENRE_MODE = {
    "annuaire": CaptureMode.search_api,
    "social_profile": CaptureMode.public_page,
    "forum": CaptureMode.public_page,
    "breach": CaptureMode.breach_api,
    "press": CaptureMode.public_page,
}
LANGS = ["fr", "ar", "en"]

GENRE_TITLE = {
    "annuaire": {"fr": "Fiche annuaire", "ar": "بطاقة دليل", "en": "Directory listing"},
    "social_profile": {"fr": "Profil public", "ar": "ملف عام", "en": "Public profile"},
    "forum": {"fr": "Fil de forum", "ar": "موضوع منتدى", "en": "Forum thread"},
    "breach": {"fr": "Enregistrement de fuite", "ar": "سجل تسريب", "en": "Breach record"},
    "press": {"fr": "Article de presse", "ar": "مقال صحفي", "en": "Press article"},
}

# Textes d'enrobage : <<clef>> = donnée plantée (enregistrée) ; {clef} = texte
# de remplissage non enregistré. Les données personnelles sont tissées dans une
# phrase crédible, jamais collées bout à bout.
TEMPLATES: dict[str, dict[str, list[str]]] = {
    "annuaire": {
        "fr": [
            "Annuaire professionnel — <<name>>, {job} à <<city>>. "
            "Adresse : <<address>>. Téléphone : <<phone>>. "
            "Courriel : <<email>>. Fiche vérifiée en {year}.",
        ],
        "ar": [
            "دليل المهن — <<name>>، {job} في <<city>>. "
            "العنوان: <<address>>. الهاتف: <<phone>>. "
            "البريد الإلكتروني: <<email>>. تم التحقق سنة {year}.",
        ],
        "en": [
            "Business directory — <<name>>, {job} in <<city>>. "
            "Address: <<address>>. Phone: <<phone>>. "
            "Email: <<email>>. Listing verified in {year}.",
        ],
    },
    "social_profile": {
        "fr": [
            "Profil public de <<name>> (@<<handle>>). Vit à <<city>>, "
            "travaille chez <<employer>>. {count} abonnés.",
        ],
        "ar": [
            "الملف العام لـ <<name>> (@<<handle>>). يقيم في <<city>>، "
            "يعمل لدى <<employer>>. {count} متابع.",
        ],
        "en": [
            "Public profile of <<name>> (@<<handle>>). Lives in <<city>>, "
            "works at <<employer>>. {count} followers.",
        ],
    },
    "forum": {
        "fr": [
            "Forum étudiant — <<name>> (pseudo <<handle>>) étudie à <<school>>. "
            "Inscrit depuis {year}, {msgs} messages publiés.",
        ],
        "ar": [
            "منتدى طلابي — <<name>> (اسم المستخدم <<handle>>) يدرس في <<school>>. "
            "عضو منذ {year}، {msgs} مشاركة.",
        ],
        "en": [
            "Student forum — <<name>> (handle <<handle>>) studies at <<school>>. "
            "Member since {year}, {msgs} posts.",
        ],
    },
    "breach": {
        "fr": [
            "Enregistrement de fuite ({year}) : l'adresse <<email>> figure dans le "
            "dump de {site}, associée au nom <<name>>. Mot de passe haché exposé.",
        ],
        "ar": [
            "سجل تسريب ({year}): العنوان <<email>> موجود في تسريب {site}، "
            "مرتبط بالاسم <<name>>. كلمة مرور مشفّرة مكشوفة.",
        ],
        "en": [
            "Breach record ({year}): the address <<email>> appears in the {site} "
            "dump, linked to the name <<name>>. Hashed password exposed.",
        ],
    },
    "press": {
        "fr": [
            "Presse locale — <<name>>, de <<employer>>, est cité(e) dans un article "
            "sur {topic} à <<city>>. Domicilié(e) au <<address>>. "
            "Témoignage recueilli auprès de <<third>>.",
        ],
        "ar": [
            "صحافة محلية — <<name>>، من <<employer>>، ذُكر في مقال حول {topic} "
            "في <<city>>. مقيم في <<address>>. شهادة من <<third>>.",
        ],
        "en": [
            "Local press — <<name>>, from <<employer>>, is mentioned in an article "
            "about {topic} in <<city>>. Resident at <<address>>. "
            "Testimony collected from <<third>>.",
        ],
    },
}

_PLAIN_POOLS = {
    "job": ["consultante", "ingénieure", "enseignante", "médecin", "juriste"],
    "year": ["2015", "2017", "2019", "2021", "2023"],
    "count": ["128", "342", "1024", "57", "890"],
    "msgs": ["12", "42", "137", "6", "254"],
    "site": ["boutique-exemple", "forum-exemple", "réseau-exemple", "shop-exemple"],
    "topic": ["robotique", "gastronomie", "environnement", "sport universitaire"],
}

_PLANT_RE = re.compile(r"<<(\w+)>>")


def build_identities() -> list[dict[str, object]]:
    """Construit le référentiel d'identités (utilisateur cible + homonymes)."""
    identities: list[dict[str, object]] = []
    vi_time = datetime(2025, 12, 1, 12, 0, tzinfo=UTC)
    for idx, spec in enumerate(_PERSONA_SPECS):
        id_, role, city_idx, employer, school, phone, handles, emails, slug = spec
        city = CITIES[city_idx]
        street = STREETS[idx]
        number = STREET_NUMBERS[idx]
        # L'adresse n'est PAS un VerifiedIdentifier (le contrat n'a pas ce genre) ;
        # elle est plantée dans les captures avec a_masquer=true.
        address = {"fr": f"{number} {street['fr']}", "ar": f"{number} {street['ar']}"}
        verified = [VerifiedIdentifier(user_id=id_, kind=IdentifierKind.name, value=SHARED_NAME["ar"],
                                       verified_at=vi_time, method="synthetic")]
        for latin in SHARED_NAME["latin"]:
            verified.append(VerifiedIdentifier(user_id=id_, kind=IdentifierKind.name, value=latin,
                                                verified_at=vi_time, method="synthetic"))
        for arabizi in SHARED_NAME["arabizi"]:
            verified.append(VerifiedIdentifier(user_id=id_, kind=IdentifierKind.name, value=arabizi,
                                                verified_at=vi_time, method="synthetic"))
        for email in emails:
            verified.append(VerifiedIdentifier(user_id=id_, kind=IdentifierKind.email, value=email,
                                                verified_at=vi_time, method="synthetic"))
        verified.append(VerifiedIdentifier(user_id=id_, kind=IdentifierKind.phone,
                                            value=phone_formats(phone)["national_spaced"],
                                            verified_at=vi_time, method="synthetic"))
        verified.append(VerifiedIdentifier(user_id=id_, kind=IdentifierKind.city, value=city["latin"],
                                            verified_at=vi_time, method="synthetic"))
        verified.append(VerifiedIdentifier(user_id=id_, kind=IdentifierKind.employer, value=employer,
                                            verified_at=vi_time, method="synthetic"))
        verified.append(VerifiedIdentifier(user_id=id_, kind=IdentifierKind.school, value=school,
                                            verified_at=vi_time, method="synthetic"))
        for handle in handles:
            verified.append(VerifiedIdentifier(user_id=id_, kind=IdentifierKind.handle, value=handle,
                                                verified_at=vi_time, method="synthetic"))
        identities.append({
            "id": id_,
            "role": role,
            "slug": slug,
            "name": SHARED_NAME,
            "city": city,
            "address": address,
            "employer": employer,
            "school": school,
            "handles": handles,
            "emails": emails,
            "phone": {"national": phone, "formats": phone_formats(phone)},
            "verified_identifiers": [vi.model_dump(mode="json") for vi in verified],
        })
    return identities


def _choose_name_rendering(name: dict[str, object], lang: str, genre: str,
                           rng: random.Random) -> tuple[str, str]:
    """Choisit la graphie du nom plantée et renvoie (valeur, forme)."""
    arabizi_prone = genre in ("social_profile", "forum")
    if arabizi_prone and rng.random() < 0.6:
        return rng.choice(name["arabizi"]), "arabizi"
    if lang == "ar":
        return name["ar"], "standard"
    return rng.choice(name["latin"]), "translitteree"


def _build_slots(subject: dict[str, object], lang: str, genre: str,
                 rng: random.Random) -> dict[str, dict[str, str]]:
    """Prépare toutes les données plantables de la capture (valeur/type/forme)."""
    name_value, name_form = _choose_name_rendering(subject["name"], lang, genre, rng)
    handle = rng.choice(subject["handles"])
    phone_value = rng.choice(list(subject["phone"]["formats"].values()))
    email = rng.choice(subject["emails"])
    city = subject["city"]
    city_value = city["ar"] if lang == "ar" else city["latin"]
    city_form = "standard" if lang == "ar" else "translitteree"
    address = subject["address"]
    address_value = address["ar"] if lang == "ar" else address["fr"]
    third_value = rng.choice(THIRD_AIN["arabizi"])  # couvre ع->3
    return {
        "name": {"value": name_value, "type": "PERSON", "form": name_form},
        "phone": {"value": phone_value, "type": "PHONE_NUMBER", "form": "standard"},
        "email": {"value": email, "type": "EMAIL_ADDRESS", "form": "standard"},
        "city": {"value": city_value, "type": "LOCATION", "form": city_form},
        "address": {"value": address_value, "type": "ADDRESS", "form": "standard"},
        "employer": {"value": subject["employer"], "type": "ORG", "form": "standard"},
        "school": {"value": subject["school"], "type": "ORG", "form": "standard"},
        "handle": {"value": handle, "type": "HANDLE", "form": "standard"},
        "third": {"value": third_value, "type": "PERSON", "form": "arabizi"},
    }


def _build_plain(rng: random.Random) -> dict[str, str]:
    return {key: rng.choice(pool) for key, pool in _PLAIN_POOLS.items()}


def render(template: str, plain: dict[str, str],
           slots: dict[str, dict[str, str]]) -> tuple[str, list[dict[str, object]]]:
    """Remplit un gabarit et renvoie (texte, données plantées avec positions)."""
    filled = template.format(**plain)
    text = ""
    planted: list[dict[str, object]] = []
    cursor = 0
    for match in _PLANT_RE.finditer(filled):
        text += filled[cursor:match.start()]
        slot = slots[match.group(1)]
        start = len(text)
        text += slot["value"]
        planted.append({
            "type": slot["type"],
            "value": slot["value"],
            "start": start,
            "end": len(text),
            "form": slot["form"],
            "a_masquer": slot["type"] in TYPES_A_MASQUER,
        })
        cursor = match.end()
    text += filled[cursor:]
    return text, planted


def generate(seed: int, out_dir: Path, count: int) -> dict[str, object]:
    """Génère identités, captures et vérité terrain dans out_dir. Renvoie les stats."""
    rng = random.Random(seed)
    identities = build_identities()
    homonyms = identities[1:]
    base_time = datetime(2026, 1, 1, 8, 0, tzinfo=UTC)

    records: list[tuple[RawCapture, dict[str, object]]] = []
    for i in range(count):
        genre = GENRES[i % len(GENRES)]
        lang = LANGS[(i // len(GENRES)) % len(LANGS)]
        subject = identities[0] if rng.random() < 0.55 else rng.choice(homonyms)

        template = rng.choice(TEMPLATES[genre][lang])
        slots = _build_slots(subject, lang, genre, rng)
        plain = _build_plain(rng)
        raw_text, planted = render(template, plain, slots)

        capture_id = f"cap_{i + 1:04d}"
        fetched_at = base_time + timedelta(hours=i)
        capture = RawCapture(
            id=capture_id,
            user_id=TARGET_USER_ID,
            source=CaptureSource(
                url=f"https://{genre}.example/{subject['slug']}/{i + 1}",
                domain=f"{genre}.example",
                mode=GENRE_MODE[genre],
            ),
            fetched_at=fetched_at,
            http_status=200,
            title=GENRE_TITLE[genre][lang],
            lang=lang,
            raw_text=raw_text,
            content_hash=sha256_hex(raw_text),
            retention_until=fetched_at + timedelta(days=90),
        )
        truth = {
            "capture_id": capture_id,
            "user_id": TARGET_USER_ID,
            "subject_identity_id": subject["id"],
            "concerns": "user" if subject["role"] == "target" else "homonym",
            "lang": lang,
            "genre": genre,
            "planted": planted,
        }
        records.append((capture, truth))

    _write_all(out_dir, identities, records, seed, count)
    return _stats(seed, identities, records)


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


def _clear_dir(path: Path) -> None:
    if path.exists():
        for child in sorted(path.iterdir()):
            if child.is_file():
                child.unlink()
    else:
        path.mkdir(parents=True, exist_ok=True)


def _write_all(out_dir: Path, identities: list[dict[str, object]],
               records: list[tuple[RawCapture, dict[str, object]]], seed: int, count: int) -> None:
    out = Path(out_dir)
    id_dir = out / "identities"
    cap_dir = out / "captures"
    _clear_dir(id_dir)
    _clear_dir(cap_dir)
    for identity in identities:
        _write_json(id_dir / f"{identity['id']}.json", identity)
    for capture, truth in records:
        _write_json(cap_dir / f"{capture.id}.json", capture.model_dump(mode="json"))
        _write_json(cap_dir / f"{capture.id}.truth.json", truth)
    _write_json(out / "index.json", _stats(seed, identities, records))


def _stats(seed: int, identities: list[dict[str, object]],
           records: list[tuple[RawCapture, dict[str, object]]]) -> dict[str, object]:
    by_concern = {"user": 0, "homonym": 0}
    by_lang: dict[str, int] = {}
    by_genre: dict[str, int] = {}
    by_form: dict[str, int] = {form: 0 for form in FORMS}
    planted_total = 0
    planted_a_masquer = 0
    for _, truth in records:
        by_concern[truth["concerns"]] += 1
        by_lang[truth["lang"]] = by_lang.get(truth["lang"], 0) + 1
        by_genre[truth["genre"]] = by_genre.get(truth["genre"], 0) + 1
        for item in truth["planted"]:
            planted_total += 1
            if item["form"] in by_form:
                by_form[item["form"]] += 1
            if item["a_masquer"]:
                planted_a_masquer += 1
    return {
        "seed": seed,
        "captures": len(records),
        "identities": len(identities),
        "labeled_pairs": len(records),
        "by_concern": by_concern,
        "by_lang": by_lang,
        "by_genre": by_genre,
        "planted_entities": planted_total,
        "planted_a_masquer": planted_a_masquer,
        "planted_by_form": by_form,
        "arabizi_substitutions": SUBSTITUTIONS_ARABIZI,
        "truth_schema": {
            "capture_id": "str",
            "user_id": "str",
            "subject_identity_id": "str",
            "concerns": "user | homonym",
            "lang": "fr | ar | en | …",
            "genre": "annuaire | social_profile | forum | breach | press",
            "planted": "[{type, value, start, end, form, a_masquer}]",
        },
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42, help="graine de reproductibilité")
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent,
                        help="dossier de sortie (défaut : fixtures/)")
    parser.add_argument("--count", type=int, default=220,
                        help="nombre de captures à générer (défaut 220, >= 200 attendu)")
    args = parser.parse_args(argv[1:])

    stats = generate(args.seed, args.out, args.count)
    print(f"graine={stats['seed']}  captures={stats['captures']}  "
          f"identités={stats['identities']}")
    print(f"  concernent l'utilisateur : {stats['by_concern']['user']}  "
          f"homonymes : {stats['by_concern']['homonym']}")
    print(f"  langues : {stats['by_lang']}")
    print(f"  genres : {stats['by_genre']}")
    print(f"  données plantées : {stats['planted_entities']}  "
          f"par forme : {stats['planted_by_form']}")
    print(f"  écrit dans : {Path(args.out).resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
