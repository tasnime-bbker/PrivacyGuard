# Intégration amont + chaîne complète — PrivacyGuard

- Date : 2026-12-05 17:14
- Données : `donnees-amont` (sorties réelles du pipeline amont) — **lecture seule, aucune donnée personnelle ici**
- Chaîne : **adaptateur → masquage (`use_gliner=False`) → classification (qwen2.5:7b, Ollama local) → résolution d'entité → score de risque**
- Correction mesurée : **décision d'entité par provenance pour le contenu** (ADR-0008) ; le barème d'ER et son résultat (ADR-0007) sont inchangés.

> **Rien que des comptes, des taux, des noms de champs.** Aucun texte, nom, e-mail, pseudo ou URL d'une personne réelle. Le score de risque est un **score borné**, pas une probabilité.

## Ingestion (adaptateur)

- **491 captures** : **412 contenu** (posts/commentaires scrapés) + **79 découverte** (recherche, profils, agrégateur).
- Catégorie de domaine : `social network` 467 · `other website` 13 · `people-search / data broker` 11 (ces 11 alimentent l'amplificateur `source_fuite`).
- **Base64 écarté : 4 champs** (jamais dans `raw_text`, seulement signalés) — localisé, conforme au constat.
- **Date de publication normalisée : 412 / 412 du contenu**, **0 / 79 de la découverte** — exactement le partage attendu (le contenu est daté, la découverte ne l'est pas).

## Étape par étape — avant / après la correction (tâche 2)

Seules la **décision d'entité** et le **score de risque** changent ; tout le reste est identique.

| Étape | Avant | Après |
|---|---:|---:|
| Captures ingérées | 491 | 491 |
| — contenu / découverte | 412 / 79 | 412 / 79 |
| Sans texte exploitable (< 10 car.) | 60 | 60 |
| Franchissent le portillon de masquage | 47 | 47 |
| Classées par le modèle | 47 | 47 |
| **ER — `rejete`** | **489** | **77** |
| **ER — `a_revoir`** | **2** | **414** |
| **ER — `confirme`** | 0 | 0 |
| — dont contenu | `rejete` 412 | `a_revoir` 412 |
| **Signalements scorés (risque)** | **2** | **20** |
| — gravité | `medium` 2 | `low` 16 · `medium` 4 |

La correction fait exactement ce qu'elle doit : le contenu scrapé du profil du sujet passe de « rejeté » à **`a_revoir`**, jamais à `confirme` — **les trois profils de ce jeu sont `needs_confirmation`**. Les signalements en sortie passent de 2 à 20.

## Distribution des catégories — réel vs 48 cas de test

Sur les **47 captures classées** (celles qui franchissent le portillon), **0 repli** : toutes sont de vraies réponses du modèle.

| Catégorie | Réel (47 classées) | Jeu de test (48 cas) |
|---|---:|---:|
| `other` | 36 | 8 |
| `identity` | 6 | 8 |
| `contact` | 5 | 8 |
| `photo` | 0 | 8 |
| `old_account` | 0 | 8 |
| `leaked_password` | 0 | 8 |

Le réel est **écrasé par `other`** (36/47 ≈ 77 %), là où le jeu de test est uniforme par construction (8 par catégorie). Trois catégories (`photo`, `old_account`, `leaked_password`) n'apparaissent **jamais** sur ce corpus. Le jeu de test ne ressemble pas au réel : il équilibre les classes, le réel est déséquilibré et bruité. Note : le classifieur n'est **pas déterministe** d'un passage à l'autre (ce passage : 36/6/5 ; le précédent : 37/6/4).

## Dix premiers au score de risque (après correction)

Décrits par champs seulement — aucune donnée personnelle.

| Rang | Gravité | Score | Nature | Domaine | Catégorie | ER | source_fuite | page_active |
|---:|---|---:|---|---|---|---|---|---|
| 1 | medium | 0.39 | content | linkedin.com | identity | a_revoir | non | oui |
| 2 | medium | 0.36 | discovery | instagram.com | identity | a_revoir | non | non |
| 3 | medium | 0.36 | discovery | instagram.com | identity | a_revoir | non | non |
| 4 | medium | 0.27 | content | linkedin.com | contact | a_revoir | non | oui |
| 5–10 | low | 0.13 | content | linkedin.com | other | a_revoir | non | oui |

Aucun `critical` ni `high` : rien n'est `confirme` (tous les profils sont en attente), rien n'est sur une source de fuite, et aucune catégorie grave (`leaked_password`, `identity` confirmée) ne ressort. Le classement est cohérent : `identity` devant `contact` devant `other`, le contenu `page_active` légèrement devant à catégorie égale.

## Temps — budget de 25 s tenu

- **Classification : 7,58 s de moyenne, 7,47 s de médiane** par appel (modèle chaud) → **bien sous le budget de 25 s**.
- Le **tout premier** appel à froid dépasse, lui, le budget (chargement du modèle) : d'où le **pré-chauffage** avant la mesure.
- Par capture, toutes étapes confondues : **0,77 s de moyenne**, médiane ≈ 0 (la plupart des captures sont écartées au portillon et ne touchent jamais le modèle).
- Durée totale du passage : **743 s** (491 captures, 47 classées + 60 forcées).

## Portillon — le modèle sur du vide

Forcé sur les **60 captures sans texte exploitable** (celles que le portillon écarte normalement), le modèle répond :

| Réponse | Compte |
|---|---:|
| `identity` | **12** |
| `other` | 48 |

**`identity` 12 fois sur du vide** est un signal d'alarme : sans aucun texte, le modèle **invente** une catégorie « identité » une fois sur cinq. C'est précisément pourquoi le portillon doit rester en amont de la classification — sans lui, 60 captures creuses produiraient 12 faux `identity`.

## Portée et limites

- **Profil du sujet reconstruit** depuis les fiches amont (noms, e-mails, pseudos, ville, employeur, établissement) : 19 identifiants. L'ER et le portillon en dépendent.
- **`use_gliner=False`** : la couche 2 neuronale est désactivée (plantage natif Windows). La couche 1 (e-mail, téléphone, IBAN par regex) et la couche 3 (variantes connues de l'utilisateur) restent actives ; **noms, pseudos et adresses libres ne sont donc pas masqués** dans ce passage. À confronter à un passage GLiNER activé.
- **Un seul sujet réel**, trois profils, tous `needs_confirmation` : on ne mesure pas le cas `confirmed` → `confirme`.
- **Signalements de contenu limités par le portillon de masquage** : seules les 18 captures de contenu qui le franchissent sont scorées, bien que les 412 soient `a_revoir`. Dispenser le contenu du portillon est un changement séparé (ADR-0008, Suivi).
- Classifieur **non déterministe** d'un passage à l'autre ; chiffres indicatifs, pas reproductibles au signalement près.
