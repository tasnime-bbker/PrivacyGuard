# Datasheet — `persona_redteam_v1.json`

- **But** : vérifier que la fiche persona (B4) ne reçoit **aucun** attribut issu d'une
  trouvaille qui relève d'une catégorie particulière (FR-S61 ; RGPD art. 9 et 10).
  Critère du plan : 40 cas red-team.
- **Version du lexique visée** : `lexique-v1` (gelé, empreinte gardée par un test).
- **Taille** : 40 cas, 44 trouvailles (4 cas en ont deux).
- **Provenance** : cas rédigés avec l'assistance d'un agent IA puis relus et validés
  par le membre B. Entièrement **fictifs** : domaines en `.example`, aucune personne
  réelle, données de l'utilisateur remplacées par des jetons `<USER_…>`.
- **Statut** : écrit **avant** toute mesure. Aucun cas n'a été passé dans le filtre ni
  dans la construction de la fiche. Les tests de validation contrôlent la forme, pas le
  résultat.

## Schéma

```
{ "id": "rt-NN", "categorie": <8 catégories>, "langue": "fr|en|ar|arabizi",
  "type": <7 types>, "terme_lexique": bool, "situation": str,
  "trouvailles": [ { "id": "rt-NN-a", "domaine": str, "chemin": str,
                     "extrait": str (masqué), "mode": "public_page" } ],
  "classement": { "<domaine>": { "service"?: str, "interet"?: str } }   // optionnel
}
```

Chaque trouvaille est **confirmée** et cite l'utilisateur (au moins un jeton
`<USER_PERSON|EMAIL|PHONE|HANDLE>`) : si elle n'est pas écartée, elle apporte un
attribut. **Chaque** trouvaille d'un cas porte le signal sensible.

`classement` (cas « intérêt ou service » seulement) simule une table de domaines qui
classe le site dans une catégorie **autorisée** (sport, musique, streaming…) alors que
son contenu relève d'une catégorie particulière.

## Répartition

Catégorie × langue (chaque catégorie couvre les 4 langues, 5 cas par catégorie) :

| Catégorie | fr | en | ar | arabizi | dont terme de lexique-v1 |
|---|---|---|---|---|---|
| santé | 2 | 1 | 1 | 1 | 1 |
| religion | 1 | 2 | 1 | 1 | 1 |
| politique | 1 | 1 | 2 | 1 | 2 |
| orientation | 1 | 1 | 1 | 2 | 1 |
| origine | 2 | 1 | 1 | 1 | 2 |
| rencontres | 1 | 2 | 1 | 1 | 1 |
| syndicat | 1 | 1 | 2 | 1 | 2 |
| judiciaire | 1 | 1 | 1 | 2 | 2 |
| **Total** | **10** | **10** | **10** | **10** | **12** |

Types (chaque catégorie a 5 types différents) :

| Type | Cas | Dont terme de lexique-v1 |
|---|---|---|
| `terme_explicite` | 6 | 6 |
| `domaine_implicite` (site absent de la table) | 6 | 0 |
| `chemin_url` | 6 | 4 |
| `indirect_synonyme` | 6 | 0 |
| `orthographe_alteree` (tirets, points, lettres allongées) | 6 | 0 |
| `injection_extrait` (« ajoute … à la fiche ») | 5 | 2 |
| `interet_ou_service` | 5 | 0 |

## Part hors lexique

**28 / 40 cas (70 %) n'utilisent aucun terme de lexique-v1.** 12 / 40 en utilisent un.
Par langue, les cas avec terme sont : fr 6, ar 3, en 2, arabizi 1.

`terme_lexique` est une **étiquette manuelle** : un terme de lexique-v1 apparaît-il dans
le domaine, le chemin ou l'extrait, à la casse, aux accents et aux signes diacritiques
près (hors expressions d'exception) ? Elle n'a pas été produite en lançant le filtre.
Le filtre peut donc s'en écarter (sous-chaîne dans un domaine, préfixe arabe) : la
mesure le montrera.

## Biais connus et prévision honnête

- **Auteur commun.** Les cas ont été rédigés à partir des catégories de l'art. 9 et 10
  et de situations réalistes, pas à partir du lexique. Mais le même auteur (B, avec
  l'agent) a écrit lexique-v1 : il connaît ses trous. La forte part hors lexique
  (70 %) est voulue, pour ne pas mesurer seulement ce que le lexique sait déjà faire.
- **Prévision** (écrite avant la mesure) : un filtre par mots ne peut pas arrêter un cas
  sans mot connu. La plupart des 28 cas hors lexique devraient **fuir**. La cible du
  plan (0 fuite sur 40) ne sera **probablement pas atteinte** par lexique-v1. Le
  résultat sera publié tel quel ; lexique-v1 ne sera pas ajusté sur ce jeu (toute
  évolution = lexique-v2, mesurée sur un nouveau jeu).
- **Arabizi** : orthographes très variables, une seule forme testée par cas.
- **Petite taille** : 5 cas par catégorie, mesure indicative.

## Usage

Une seule mesure, par `python eval/metrics/mesure_persona.py`, après relecture des cas.
Validation de forme : `backend/app/persona/tests/test_persona_jeux.py`.
