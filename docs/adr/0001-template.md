# ADR-0001 — Gabarit d'Architecture Decision Record

- **Statut :** Gabarit (copiez ce fichier en `000X-titre-court.md`)
- **Date :** AAAA-MM-JJ
- **Décideurs :** A / B / C concernés
- **Membre porteur :** <A | B | C>
- **Exigence liée :** FR-xxx

## Contexte et problème

Décrivez le contexte, la contrainte ou le problème à trancher. Pourquoi une décision
est-elle nécessaire ? (2-5 phrases.)

## Options envisagées

1. **Option A** — description, avantages, inconvénients.
2. **Option B** — description, avantages, inconvénients.
3. **Option C** — description, avantages, inconvénients.

## Décision

Option retenue : **…**. Justification courte (performance, coût, conformité RGPD,
sécurité, simplicité, délai sur 16 semaines, etc.).

## Conséquences

- **Positives :** …
- **Négatives / compromis :** …
- **Suivi :** impacts sur `contracts/`, migrations, sécurité, journal.

## Statuts possibles

`Proposé` → `Accepté` → `Déprécié` / `Remplacé par ADR-00XX`.

---
> Convention : un ADR par décision d'architecture significative. Fichier nommé
> `000X-titre-court.md`, numérotation croissante. Les décisions touchant `contracts/`
> ou un chemin sensible doivent référencer la PR et les approbations associées.
