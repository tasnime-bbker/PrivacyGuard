# Rappel du moteur de masquage — PrivacyGuard, semaine 3

- Date : 2026-12-05 02:02
- Captures évaluées : 220 (portillon FR-S31 franchi : 220)
- Seuil GLiNER : 0.4
- Chargement de GLiNER : 16.6 s (mesuré à part)

## Rappel global

| Moteur | Données masquées | Rappel |
|---|---|---|
| Trois couches | 531/572 | **92.8 %** |
| Sans GLiNER (couches 1 + 3) | 523/572 | 91.4 % |

Objectifs du cahier des charges : ≥ 98 % sur e-mails et téléphones, ≥ 90 % sur les noms de tiers.

> **Nouvelle référence, pas une progression.** L'ajout du type ADDRESS a porté le corpus de 484 à 572 données attendues (`a_masquer=true`). Le rappel global de 92.8 % est donc une **nouvelle référence**, à ne pas lire comme une hausse depuis les 89,9 % mesurés sur 484. La seule comparaison à dénominateur constant est **HANDLE : 80/88 → 88/88**.

## Rappel par type d'entité

| Type | Rappel |
|---|---|
| ADDRESS | 88/88 — 100.0 % |
| EMAIL_ADDRESS | 88/88 — 100.0 % |
| HANDLE | 88/88 — 100.0 % |
| PERSON | 223/264 — 84.5 % |
| PHONE_NUMBER | 44/44 — 100.0 % |

## Rappel par forme (couche 3)

| Forme | Rappel |
|---|---|
| standard | 365/365 — 100.0 % |
| translitteree | 111/111 — 100.0 % |
| arabizi | 55/96 — 57.3 % |

## Rappel par langue

| Langue | Rappel |
|---|---|
| ar | 180/195 — 92.3 % |
| en | 168/182 — 92.3 % |
| fr | 183/195 — 93.8 % |

## Sur-masquage et temps

- Sur-masquage : 1.5 % du texte masqué ne correspond à aucune donnée a_masquer=true (122/8365 caractères).
- Temps médian par document : **0.926 s** avec GLiNER, 0.014 s sans (couches 1 + 3).
- Temps total du masquage complet : 203.8 s.

## Échecs (données a_masquer=true non masquées)

41 échec(s). Détail :

| Capture | Langue | Type | Forme | Position | Extrait |
|---|---|---|---|---|---|
| cap_0005 | fr | PERSON | arabizi | 178–194 | sou3ad la3roussi |
| cap_0010 | ar | PERSON | arabizi | 115–131 | sou3ad la3roussi |
| cap_0015 | en | PERSON | arabizi | 162–178 | sou3ad la3roussi |
| cap_0020 | fr | PERSON | arabizi | 168–184 | sou3ad la3roussi |
| cap_0025 | ar | PERSON | arabizi | 119–135 | sou3ad la3roussi |
| cap_0030 | en | PERSON | arabizi | 164–180 | sou3ad la3roussi |
| cap_0035 | fr | PERSON | arabizi | 170–186 | sou3ad la3roussi |
| cap_0040 | ar | PERSON | arabizi | 126–142 | sou3ad la3roussi |
| cap_0045 | en | PERSON | arabizi | 164–180 | sou3ad la3roussi |
| cap_0050 | fr | PERSON | arabizi | 168–184 | sou3ad la3roussi |
| cap_0055 | ar | PERSON | arabizi | 115–131 | sou3ad la3roussi |
| cap_0060 | en | PERSON | arabizi | 170–186 | sou3ad la3roussi |
| cap_0065 | fr | PERSON | arabizi | 170–186 | sou3ad la3roussi |
| cap_0070 | ar | PERSON | arabizi | 113–129 | sou3ad la3roussi |
| cap_0075 | en | PERSON | arabizi | 162–178 | sou3ad la3roussi |
| cap_0080 | fr | PERSON | arabizi | 168–184 | sou3ad la3roussi |
| cap_0085 | ar | PERSON | arabizi | 121–137 | sou3ad la3roussi |
| cap_0090 | en | PERSON | arabizi | 160–176 | sou3ad la3roussi |
| cap_0095 | fr | PERSON | arabizi | 172–188 | sou3ad la3roussi |
| cap_0100 | ar | PERSON | arabizi | 121–137 | sou3ad la3roussi |
| cap_0105 | en | PERSON | arabizi | 162–178 | sou3ad la3roussi |
| cap_0110 | fr | PERSON | arabizi | 178–194 | sou3ad la3roussi |
| cap_0115 | ar | PERSON | arabizi | 114–130 | sou3ad la3roussi |
| cap_0120 | en | PERSON | arabizi | 177–193 | sou3ad la3roussi |
| cap_0130 | ar | PERSON | arabizi | 126–142 | sou3ad la3roussi |
| cap_0135 | en | PERSON | arabizi | 164–180 | sou3ad la3roussi |
| cap_0145 | ar | PERSON | arabizi | 111–127 | sou3ad la3roussi |
| cap_0150 | en | PERSON | arabizi | 164–180 | sou3ad la3roussi |
| cap_0155 | fr | PERSON | arabizi | 177–193 | sou3ad la3roussi |
| cap_0160 | ar | PERSON | arabizi | 121–137 | sou3ad la3roussi |
| cap_0165 | en | PERSON | arabizi | 177–193 | sou3ad la3roussi |
| cap_0170 | fr | PERSON | arabizi | 168–184 | sou3ad la3roussi |
| cap_0175 | ar | PERSON | arabizi | 121–137 | sou3ad la3roussi |
| cap_0180 | en | PERSON | arabizi | 164–180 | sou3ad la3roussi |
| cap_0190 | ar | PERSON | arabizi | 111–127 | sou3ad la3roussi |
| cap_0195 | en | PERSON | arabizi | 164–180 | sou3ad la3roussi |
| cap_0200 | fr | PERSON | arabizi | 178–194 | sou3ad la3roussi |
| cap_0205 | ar | PERSON | arabizi | 111–127 | sou3ad la3roussi |
| cap_0210 | en | PERSON | arabizi | 162–178 | sou3ad la3roussi |
| cap_0215 | fr | PERSON | arabizi | 170–186 | sou3ad la3roussi |
| cap_0220 | ar | PERSON | arabizi | 118–134 | sou3ad la3roussi |

