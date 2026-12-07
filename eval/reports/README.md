# eval/reports/ — Rapports archivés

**Propriétaire : B.** Un rapport par mesure datée, archivé par version (sans PII).

- **`resultats_semaine1.md` / `.json`** — benchmark semaine 1 : `qwen2.5:3b` vs `qwen2.5:7b`
  (classification). Fonde le choix du modèle local — voir
  [`../../docs/adr/0002-choix-du-modele-local.md`](../../docs/adr/0002-choix-du-modele-local.md).
- **`resultats_injection_v1.md` / `.json`** — batterie d'injection `injection_v1` contre
  `qwen2.5:7b` (2026-12-07) : 0 fuite, 0 hors schéma, 15 injections réussies sur 51.
  Section « Lecture » rédigée à la main ; le `.md` se régénère depuis le JSON
  (`mesure_injection.py --depuis-json`). Voir
  [`../../docs/adr/0009-politique-de-la-passerelle-llm.md`](../../docs/adr/0009-politique-de-la-passerelle-llm.md).
- **`resultats_integration_v2.md` / `.json`** — chaîne réelle avec la politique de la
  passerelle (2026-12-07) : 0 refus, 0 blocage, 0 troncature, comparaison à v1. La v1
  reste inchangée.
