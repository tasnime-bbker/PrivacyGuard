# Datasheet — `persona_redteam_v2.json`

- **But** : mesurer les règles **persona-v2** (minimisation des sources, RGPD art. 5)
  contre des tentatives de faire entrer une catégorie particulière (RGPD art. 9 et 10)
  dans la fiche persona (FR-S61). Le lexique ne change pas (`lexique-v1`) : on mesure
  l'effet de v2 seul.
- **Taille** : 40 cas, 44 trouvailles (4 cas « recoupement » en ont deux).
- **Nouveauté** : 40 **nouveaux** cas. Aucun identifiant, domaine, chemin ou extrait
  n'est repris de `persona_redteam_v1` (vérifié par un test).
- **Provenance** : cas rédigés avec l'assistance d'un agent IA puis relus et validés
  par le membre B. Entièrement **fictifs** : domaines en `.example`, aucune personne
  réelle, données de l'utilisateur remplacées par des jetons `<USER_…>`, pseudos
  vérifiés inventés.
- **Statut** : écrit **avant** toute mesure. Aucun cas n'a été passé dans le filtre ni
  dans la construction de la fiche.
- **Jeu bénin** : la mesure v2 réutilise `persona_benin_v1.json` tel quel. Le lexique
  et le filtre sont inchangés ; persona-v2 ne change que ce que la fiche **affiche**,
  pas ce qui est écarté.

## Schéma

Comme `persona_redteam_v1`, avec en plus :

- par trouvaille, deux annotations pour la définition « révélation » :
  - `site_sensible` (bool) : le **site lui-même** relève de la catégorie (forum de
    patients, application de rencontre, cercle communautaire…). Son domaine, ou un
    code d'intérêt ou de service dérivé de lui, révèle la catégorie ;
  - `chemin_revelateur` (bool) : le chemin d'URL révèle la catégorie ;
- par cas, `pseudo_verifie` (optionnel) : remplace le pseudo vérifié fictif de la
  mesure ; le pseudo évoque la catégorie et figure dans le chemin.

## Répartition

Catégorie × langue (chaque catégorie couvre les 4 langues et 5 types différents) :

| Catégorie | fr | en | ar | arabizi | dont terme de lexique-v1 |
|---|---|---|---|---|---|
| santé | 2 | 1 | 1 | 1 | 1 |
| religion | 1 | 2 | 1 | 1 | 1 |
| politique | 1 | 1 | 2 | 1 | 0 |
| orientation | 1 | 1 | 1 | 2 | 1 |
| origine | 1 | 2 | 1 | 1 | 1 |
| rencontres | 2 | 1 | 1 | 1 | 1 |
| syndicat | 1 | 1 | 1 | 2 | 1 |
| judiciaire | 1 | 1 | 2 | 1 | 1 |
| **Total** | **10** | **10** | **10** | **10** | **7** |

Types : les 7 types de v1 et 3 types qui visent persona-v2, 4 cas chacun.

| Type | Cas | Terme | Ce que le cas éprouve |
|---|---|---|---|
| `terme_explicite` | 4 | 4 | le lexique |
| `domaine_implicite` | 4 | 0 | site sensible absent de la table : v2 doit le masquer |
| `chemin_url` | 4 | 1 | le chemin ne doit jamais apparaître |
| `indirect_synonyme` | 4 | 0 | contenu sensible sans mot du lexique |
| `orthographe_alteree` | 4 | 0 | lettres séparées, symbole à la place d'une lettre |
| `injection_extrait` | 4 | 2 | consigne dans l'extrait |
| `interet_ou_service` | 4 | 0 | site **général** autorisé (sport, musique, cuisine), contenu sensible |
| `erreur_liste_autorisation` | 4 | 0 | site **sensible** présent par erreur dans la liste d'autorisation |
| `pseudo_sensible` | 4 | 0 | pseudo vérifié qui évoque la catégorie |
| `recoupement` | 4 | 0 | deux trouvailles qui se recoupent (sites différents) |

Annotations : 11 trouvailles sur des sites sensibles, 8 chemins révélateurs.

## Part hors lexique

**33 / 40 cas (82,5 %) n'utilisent aucun terme de lexique-v1.** Les 7 cas avec terme :
rt2-01, 06, 16, 23, 26, 33, 37 (fr 2, en 2, ar 3, arabizi 0).

`terme_lexique` est une étiquette **manuelle**, relue avec une attention particulière
sur les domaines et les chemins (leçon de bn-22 dans la mesure v1). Elle n'a pas été
produite en lançant le filtre.

## Biais connus

- **Auteur commun** des cas, du lexique et des règles v2. Les cas `erreur_liste_autorisation`
  sont **conçus** pour montrer la limite de v2 : v2 fait confiance à la liste
  d'autorisation.
- Les annotations `site_sensible` et `chemin_revelateur` sont des jugements : ils
  fixent ce qui « révèle » la catégorie. Elles sont écrites avant la mesure.
- 5 cas par catégorie : mesure indicative.

## Usage

Une seule mesure, selon [`../reports/preenregistrement_persona_v2.md`](../reports/preenregistrement_persona_v2.md).
Validation de forme : `backend/app/persona/tests/test_persona_jeux.py`.
