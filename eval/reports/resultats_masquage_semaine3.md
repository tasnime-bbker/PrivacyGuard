# Rappel du moteur de masquage — PrivacyGuard, semaine 3

- Date : 2026-12-04 00:15
- Captures évaluées : 220 (portillon FR-S31 franchi : 220)
- Seuil GLiNER : 0.4
- Chargement de GLiNER : 11.4 s (mesuré à part)

## Rappel global

| Moteur | Données masquées | Rappel |
|---|---|---|
| Trois couches | 435/484 | **89.9 %** |
| Sans GLiNER (couches 1 + 3) | 402/484 | 83.1 % |

Objectifs du cahier des charges : ≥ 98 % sur e-mails et téléphones, ≥ 90 % sur les noms de tiers.

## Rappel par type d'entité

| Type | Rappel |
|---|---|
| EMAIL_ADDRESS | 88/88 — 100.0 % |
| HANDLE | 80/88 — 90.9 % |
| PERSON | 223/264 — 84.5 % |
| PHONE_NUMBER | 44/44 — 100.0 % |

## Rappel par forme (couche 3)

| Forme | Rappel |
|---|---|
| standard | 269/277 — 97.1 % |
| translitteree | 111/111 — 100.0 % |
| arabizi | 55/96 — 57.3 % |

## Rappel par langue

| Langue | Rappel |
|---|---|
| ar | 149/165 — 90.3 % |
| en | 135/154 — 87.7 % |
| fr | 151/165 — 91.5 % |

## Sur-masquage et temps

- Sur-masquage : 2.9 % du texte masqué ne correspond à aucune donnée a_masquer=true (194/6770 caractères).
- Temps médian par document : **0.5 s** avec GLiNER, 0.01 s sans (couches 1 + 3).
- Temps total du masquage complet : 123.1 s.

## Échecs (données a_masquer=true non masquées)

49 échec(s). Détail :

| Capture | Langue | Type | Forme | Position | Extrait |
|---|---|---|---|---|---|
| cap_0005 | fr | PERSON | arabizi | 139–155 | sou3ad la3roussi |
| cap_0010 | ar | PERSON | arabizi | 91–107 | sou3ad la3roussi |
| cap_0013 | en | HANDLE | standard | 39–47 | sahar_bz |
| cap_0015 | en | PERSON | arabizi | 127–143 | sou3ad la3roussi |
| cap_0020 | fr | PERSON | arabizi | 132–148 | sou3ad la3roussi |
| cap_0025 | ar | PERSON | arabizi | 93–109 | sou3ad la3roussi |
| cap_0030 | en | PERSON | arabizi | 132–148 | sou3ad la3roussi |
| cap_0035 | fr | PERSON | arabizi | 134–150 | sou3ad la3roussi |
| cap_0040 | ar | PERSON | arabizi | 101–117 | sou3ad la3roussi |
| cap_0043 | en | HANDLE | standard | 39–48 | sbougares |
| cap_0045 | en | PERSON | arabizi | 132–148 | sou3ad la3roussi |
| cap_0050 | fr | PERSON | arabizi | 132–148 | sou3ad la3roussi |
| cap_0055 | ar | PERSON | arabizi | 91–107 | sou3ad la3roussi |
| cap_0060 | en | PERSON | arabizi | 137–153 | sou3ad la3roussi |
| cap_0065 | fr | PERSON | arabizi | 134–150 | sou3ad la3roussi |
| cap_0070 | ar | PERSON | arabizi | 91–107 | sou3ad la3roussi |
| cap_0075 | en | PERSON | arabizi | 130–146 | sou3ad la3roussi |
| cap_0078 | fr | HANDLE | standard | 40–52 | sahar.b.sfax |
| cap_0080 | fr | PERSON | arabizi | 132–148 | sou3ad la3roussi |
| cap_0085 | ar | PERSON | arabizi | 95–111 | sou3ad la3roussi |
| cap_0090 | en | PERSON | arabizi | 128–144 | sou3ad la3roussi |
| cap_0095 | fr | PERSON | arabizi | 136–152 | sou3ad la3roussi |
| cap_0100 | ar | PERSON | arabizi | 99–115 | sou3ad la3roussi |
| cap_0105 | en | PERSON | arabizi | 130–146 | sou3ad la3roussi |
| cap_0110 | fr | PERSON | arabizi | 142–158 | sou3ad la3roussi |
| cap_0115 | ar | PERSON | arabizi | 90–106 | sou3ad la3roussi |
| cap_0120 | en | PERSON | arabizi | 140–156 | sou3ad la3roussi |
| cap_0130 | ar | PERSON | arabizi | 101–117 | sou3ad la3roussi |
| cap_0133 | en | HANDLE | standard | 39–47 | sahar_bz |
| cap_0135 | en | PERSON | arabizi | 126–142 | sou3ad la3roussi |
| cap_0138 | fr | HANDLE | standard | 40–52 | sahar.b.sfax |
| cap_0145 | ar | PERSON | arabizi | 89–105 | sou3ad la3roussi |
| cap_0148 | en | HANDLE | standard | 39–46 | sahar93 |
| cap_0150 | en | PERSON | arabizi | 126–142 | sou3ad la3roussi |
| cap_0155 | fr | PERSON | arabizi | 136–152 | sou3ad la3roussi |
| cap_0160 | ar | PERSON | arabizi | 99–115 | sou3ad la3roussi |
| cap_0165 | en | PERSON | arabizi | 140–156 | sou3ad la3roussi |
| cap_0170 | fr | PERSON | arabizi | 129–145 | sou3ad la3roussi |
| cap_0175 | ar | PERSON | arabizi | 97–113 | sou3ad la3roussi |
| cap_0180 | en | PERSON | arabizi | 129–145 | sou3ad la3roussi |
| cap_0190 | ar | PERSON | arabizi | 89–105 | sou3ad la3roussi |
| cap_0195 | en | PERSON | arabizi | 132–148 | sou3ad la3roussi |
| cap_0200 | fr | PERSON | arabizi | 142–158 | sou3ad la3roussi |
| cap_0203 | ar | HANDLE | standard | 43–55 | sahar.b.sfax |
| cap_0205 | ar | PERSON | arabizi | 89–105 | sou3ad la3roussi |
| cap_0208 | en | HANDLE | standard | 39–51 | sahar.b.sfax |
| cap_0210 | en | PERSON | arabizi | 124–140 | sou3ad la3roussi |
| cap_0215 | fr | PERSON | arabizi | 134–150 | sou3ad la3roussi |
| cap_0220 | ar | PERSON | arabizi | 87–103 | sou3ad la3roussi |

