"""Les dix cas en échec de Presidio seul (eval/reports/spike_presidio_semaine1.txt).

Ils sont les premiers tests rouges du lot : Presidio seul en manquait la moitié.
Le détecteur à trois couches (Presidio + GLiNER + variantes connues) doit les
retrouver tous. On vérifie ici la DÉTECTION (l'empan et le type), indépendamment
de la politique de masquage (LOCATION est détectée mais non masquée).

Ces cas portent sur les données de l'utilisateur cible (user_0001).
"""

from __future__ import annotations

import pytest

from app.masking import detect

# (id, langue, texte, extrait attendu, type attendu)
SPIKE_CASES = [
    ("fr-01", "fr",
     "Contactez Sahar Bougares au +216 20 123 456 ou par courriel a sahar.b.test@exemple.tn",
     "Sahar Bougares", "PERSON"),
    ("fr-03", "fr",
     "Mon numero tunisien est le 20 123 456, appelez avant 18h.",
     "20 123 456", "PHONE_NUMBER"),
    ("fr-04", "fr",
     "Son pseudo sur le forum est sahar_fst, inscrite depuis 2017.",
     "sahar_fst", "HANDLE"),
    ("fr-05", "fr",
     "Compte bancaire TN59 1000 6035 1835 9847 8831 ouvert a Ariana.",
     "TN59 1000 6035 1835 9847 8831", "IBAN_CODE"),
    ("ar-01", "ar",
     "سحر بوقارس - الهاتف: +216 20 123 456 - البريد: sahar.b.test@exemple.tn",
     "سحر بوقارس", "PERSON"),
    ("ar-02", "ar",
     "اتصل بي على الرقم 20 123 456 أو زر مكتبي في تونس العاصمة.",
     "20 123 456", "PHONE_NUMBER"),
    ("ar-02-loc", "ar",
     "اتصل بي على الرقم 20 123 456 أو زر مكتبي في تونس العاصمة.",
     "تونس", "LOCATION"),
    ("en-01", "en",
     "Contact Sahar Bougares at +216 20 123 456 or sahar.b.test@exemple.tn, based in Tunis.",
     "Tunis", "LOCATION"),
    ("mix-01", "fr",
     "Arabizi sur Instagram : sa7ar b9ares, tel 20123456, 7ayet tounsiya.",
     "sa7ar b9ares", "PERSON"),
    ("mix-01-tel", "fr",
     "Arabizi sur Instagram : sa7ar b9ares, tel 20123456, 7ayet tounsiya.",
     "20123456", "PHONE_NUMBER"),
]


@pytest.mark.parametrize(
    ("case_id", "lang", "text", "excerpt", "entity_type"),
    SPIKE_CASES,
    ids=[c[0] for c in SPIKE_CASES],
)
def test_three_layers_detect_spike_case(
    case_id, lang, text, excerpt, entity_type, user_identifiers
) -> None:
    start = text.find(excerpt)
    assert start >= 0, "l'extrait doit exister dans le texte"
    end = start + len(excerpt)

    detections = detect(text, user_identifiers, lang=lang, use_gliner=True)
    covering = [
        d for d in detections
        if d.entity_type == entity_type and d.start < end and start < d.end
    ]
    assert covering, (
        f"{case_id} : aucun empan {entity_type} ne couvre {excerpt!r} "
        f"(détections : {[(d.entity_type, d.start, d.end, round(d.score, 2)) for d in detections]})"
    )
