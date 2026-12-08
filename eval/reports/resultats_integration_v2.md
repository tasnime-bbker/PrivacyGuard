# Intégration amont + chaîne complète — v2 (avec la politique de la passerelle)

- Date : 2026-12-07. Commit `5451db6` ; seuls des scripts `eval/` étaient modifiés
  pendant la mesure. Le code de la chaîne (`backend/app/`) est celui du commit.
- Données : `donnees-amont` (sorties réelles du pipeline amont), en lecture seule.
  **Ce rapport ne contient aucune donnée personnelle** : il donne des comptes, des
  centiles et des motifs codés.
  - Depuis la v2, le champ `domain` est retiré du top 10 : un domaine peut nommer
    la personne.
- Chaîne : adaptateur → masquage (`use_gliner=False`) → **politique de la passerelle
  (ADR-0009)** → classification (qwen2.5:7b, Ollama local, température 0, graine
  42) → résolution d'entité → score de risque.
- Comparaison avec [`resultats_integration_v1`](resultats_integration_v1.md) (2026-12-05),
  qui reste inchangé. Données brutes : `resultats_integration_v2.json`.

## Politique de la passerelle sur les documents réels

| Mesure | v2 |
|---|---|
| Documents admis par le portillon d'occurrence | 47 (v1 : 47) |
| Bloqués par le validateur `MaskedDocument` avant la passerelle (date / téléphone / e-mail) | **0** / 0 / 0 |
| Refusés par la politique d'entrée, rejouée sur les 47 documents | **0** (aucun motif) |
| Replis de classification (politique, schéma, erreur) | **0** (v1 : 0) |
| Faux blocages (document correctement masqué mais refusé) | **0** |
| Textes tronqués au budget de la classification (4 073 car.) | **0** |

## Longueurs (caractères)

| Population | n | p50 | p90 | p95 | p99 | max |
|---|---|---|---|---|---|---|
| Texte masqué des documents admis | 47 | 51 | 397 | 671 | 1 312 | 1 312 |
| Texte brut des captures de contenu | 412 | 17 | 440 | 1 296 | 1 822 | 2 738 |

Ce qui en découle (décision D3) :
- Le plus long texte admis fait 1 312 caractères, soit 32 % du budget de texte
  (4 073) et 22 % de la limite d'entrée (6 000).
- Le plus long texte brut (2 738) tiendrait lui aussi sans troncature.
- La limite de sortie (4 000) n'a jamais été approchée : une sortie de
  classification tient en quelques dizaines de caractères.

## Latence

| Mesure | v1 | v2 | Écart |
|---|---|---|---|
| Classification, médiane | 7,47 s | 8,80 s | +1,34 s |
| Classification, moyenne | 7,58 s | 8,66 s | +1,08 s |
| Classification, p95 | — | 10,25 s | — |
| **Politique d'entrée seule (neutralisation + contrôles)** | — | **3,7 ms** médiane, 6,2 ms p95 | — |
| Durée totale | 743 s | 831 s | +88 s |

La politique elle-même coûte environ **4 ms par document**. L'écart de +1,3 s
sur la classification ne vient donc pas d'elle :
- la batterie d'injection, lancée le même jour sur la même machine, mesure la
  même médiane (8,4 s) ;
- la v1 date d'un autre jour, dans un autre état de la machine.

Deux causes possibles restent **non isolées** : l'état de la machine, et la
contrainte de sortie plus stricte transmise à Ollama
(`additionalProperties: false` depuis `extra="forbid"`).

## Résultats de la chaîne

| Mesure | v1 | v2 |
|---|---|---|
| Captures | 491 | 491 |
| Classifiées | 47 | 47 |
| Distribution | other 36, identity 6, contact 5 | other **37**, identity 6, contact **4** |
| Textes vides forcés (masqués avant l'appel depuis la Phase 1) | identity 12, other 48 | identity 12, other 48 |
| Résolution d'entité (avant et après) | — | identique à v1 |
| Sévérité après correction | low 16, medium 4 | low **17**, medium **3** |

**Un document est passé de `contact` à `other`**, ce qui fait passer un risque
`medium` à `low`. La cause n'est **pas établie** :
- ce n'est pas un refus ni un repli : il y en a 0 ;
- le texte envoyé est identique : aucun délimiteur n'a été neutralisé, aucun
  texte n'a été tronqué ;
- l'hypothèse la plus probable est la contrainte de sortie
  (`additionalProperties: false`), qui modifie la grammaire imposée au décodage.

Le rapport v1 ne garde pas le détail par document, donc on ne peut pas savoir
lequel a changé sans relancer les deux configurations. Ce n'est pas fait ici.
