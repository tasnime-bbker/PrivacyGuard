# Classification des signalements — PrivacyGuard, chantier B2

- Date : 2026-12-05 03:03
- Modèle : `qwen2.5:7b` (via la passerelle, un seul appel, reprise=False)
- Cas évalués : 20 / 20 (masquage préalable ; 0 non masquable(s))

> **Portée de la mesure — échantillon réduit.** Ce résultat porte sur 20 cas (2 à 5 par catégorie). Une seule erreur fait varier la justesse globale d'environ 5.0 points. Les justesses par catégorie et par langue sont donc **indicatives, non concluantes** — à lire comme un contrôle de non-régression, pas comme une mesure fiable par catégorie. Extension prévue à ≥ 10 cas par catégorie.

## Justesse globale

**100.0 %** (20/20).

Référence ADR-0002 : 90 % sur ces 20 cas.

## Justesse par catégorie

| Catégorie attendue | Justesse |
|---|---|
| contact | 5/5 — 100.0 % |
| old_account | 3/3 — 100.0 % |
| leaked_password | 3/3 — 100.0 % |
| identity | 2/2 — 100.0 % |
| photo | 3/3 — 100.0 % |
| other | 4/4 — 100.0 % |

## Justesse par langue

| Langue | Justesse |
|---|---|
| ar | 7/7 — 100.0 % |
| en | 6/6 — 100.0 % |
| fr | 7/7 — 100.0 % |

## Repli déterministe (sortie non exploitable → `other`, confiance 0)

- Taux de repli : **0.0 %** (0/20).
- Motifs : erreur de passerelle = 0 ; catégorie inconnue = 0.

> Les cas en repli sont comptés dans la colonne `other` de la matrice : un repli n'est pas une décision du modèle mais une sortie écartée.

## Latence de classification

- Médiane : **7.06 s** · 95e centile : **8.204 s** · max : 8.919 s.
- Mesurée avec un délai de 120.0 s (hors réchauffement) pour ne pas masquer la justesse ; en production le budget est de 25.0 s sans reprise.
- **0** cas dépasseraient ce budget de 25.0 s (ils repliraient sur `other` en production).
- (La latence du masquage préalable n'est pas comptée ici.)

## Matrice de confusion

Lignes = catégorie **réelle** (attendue) ; colonnes = catégorie **prédite**. La diagonale est le succès ; hors diagonale, qui est confondu avec qui.

| réel \ prédit | contact | old_account | leaked_password | identity | photo | other |
|---|---|---|---|---|---|---|
| **contact** | 5 | 0 | 0 | 0 | 0 | 0 |
| **old_account** | 0 | 3 | 0 | 0 | 0 | 0 |
| **leaked_password** | 0 | 0 | 3 | 0 | 0 | 0 |
| **identity** | 0 | 0 | 0 | 2 | 0 | 0 |
| **photo** | 0 | 0 | 0 | 0 | 3 | 0 |
| **other** | 0 | 0 | 0 | 0 | 0 | 4 |

## Erreurs (catégorie obtenue ≠ attendue)

Aucune erreur.

