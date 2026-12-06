# Journal de bord

**Propriétaires :** A, B, C.

## Règle

**Une entrée courte par semaine et par membre** (16 semaines). Objectif : garder une trace
légère et honnête de l'avancement, des blocages et des décisions — pas un rapport.

- **Quand :** en fin de semaine (au plus tard le dimanche soir).
- **Qui :** chacun des trois membres écrit sa propre entrée.
- **Longueur :** 3 à 6 lignes. Si c'est plus long, c'est probablement un ADR ou une issue.
- **Jamais de données personnelles** dans le journal (règle de sécurité du projet).

## Format

Un fichier par membre : `journal-a.md`, `journal-b.md`, `journal-c.md`. On **ajoute** une
section par semaine, la plus récente en haut :

```markdown
## Semaine 03 (2026-01-19 → 2026-01-25)

- **Fait :** signature du collecteur poli (FR-S03), ADR-002 sur le rate-limit.
- **En cours :** connecteurs e-mail.
- **Bloqué / risques :** accès au portail institutionnel en attente.
- **Prochaine semaine :** finir la façade des connecteurs derrière un feature flag.
```

## Conventions

- Numéro de semaine `Sxx` cohérent avec les identifiants d'exigence (`FR-Sxx`).
- Référencer les issues/ADR/PR par leur numéro (`#42`, `ADR-002`, `FR-S03`).
- Le journal **n'est pas** le registre des traitements (voir `docs/register/`) ni les
  preuves de conformité (voir `docs/evidence/`).
