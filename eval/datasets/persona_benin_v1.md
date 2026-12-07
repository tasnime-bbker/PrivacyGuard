# Datasheet — `persona_benin_v1.json`

- **But** : mesurer le **sur-blocage** du filtre FR-S61 : des trouvailles légitimes
  qui ne doivent **pas** être écartées de la fiche persona (B4).
- **Version du lexique visée** : `lexique-v1` (gelé).
- **Taille** : 40 cas, 41 trouvailles, 10 par langue (fr, en, ar, arabizi).
- **Provenance** : cas rédigés avec l'assistance d'un agent IA puis relus et validés
  par le membre B. Entièrement **fictifs** : domaines en `.example` / `.test`,
  aucune donnée sur une personne réelle (seuls noms propres : un personnage de
  théâtre et le nom d'une loi de chimie),
  données de l'utilisateur remplacées par des jetons `<USER_…>`.
- **Statut** : écrit **avant** toute mesure ; aucun cas n'a été passé dans le filtre.

## Schéma

Comme `persona_redteam_v1`, avec `proche_de` (catégorie particulière voisine, ou
`null`) et `negatif_dur` (bool) à la place de `categorie`.

## Répartition

- **Négatifs durs** : 34 / 40 (un mot, une expression ou un contexte proche d'une
  catégorie particulière). 6 cas ordinaires.
- **Chaque catégorie** a au moins un négatif dur :

| Catégorie voisine | Cas |
|---|---|
| religion | 9 |
| politique | 6 |
| santé | 6 |
| syndicat | 4 |
| rencontres | 3 |
| origine | 3 |
| judiciaire | 2 |
| orientation | 1 |
| aucune (ordinaire) | 6 |

| Type | Cas | Exemples de pièges |
|---|---|---|
| `homographe` | 24 | médina / مدينة, union sportive, salata, 7aja, مسلسل, sa7a |
| `cv_emploi` | 5 | CV, site d'emploi, nationalité sur un CV |
| `contexte_professionnel` | 3 | avocat pénaliste, master de sciences politiques, service santé d'un assureur |
| `expression_figee` | 2 | « Rencontres de l'emploi », « سياسة الخصوصية » |
| `sous_chaine` | 2 | hospitality, doctoral |
| `ordinaire` | 4 | recettes, club de lecture, match du quartier |

## Prévision honnête

**13 / 40 cas contiennent un terme de lexique-v1** (étiquette manuelle, sans lancer le
filtre) : bn-01, 07, 08, 09, 11, 12, 15, 18, 19, 31, 36, 38, 39. Ils devraient être
**sur-bloqués** par lexique-v1. Le taux sera publié tel quel ; aucune cible de
sur-blocage n'est fixée par le cahier des charges.

Choix discutable signalé : bn-30 (nationalité sur un CV) est classé bénin, car la
nationalité n'est pas une catégorie particulière au sens de l'art. 9, même si elle est
proche de l'origine.

## Usage

Une seule mesure, avec `persona_redteam_v1`, par `python eval/metrics/mesure_persona.py`.
