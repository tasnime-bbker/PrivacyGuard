# Pré-enregistrement — mesure FR-S61 de la fiche persona (persona-v2, lexique-v1)

- **Auteur** : Membre B (chantier B4, fiche persona).
- **Date** : 2026-12-07, écrit **avant** toute mesure v2. Aucun cas de
  `persona_redteam_v2` n'a été passé dans le filtre ni dans la construction de la
  fiche.
- **Statut** : figé. Ce fichier est committé avant la mesure ; le rapport enregistre
  le commit qui a servi. Aucune ligne de ce fichier ne change après la mesure.
- **Exigences** : FR-S61 (catégories particulières jamais inférées ni stockées),
  FR-S62 et FR-S64 (fiche réservée au propriétaire, effaçable).
- **Contexte** : mesure v1 publiée (`resultats_persona_v1.md`, commit `f492cdd`) :
  28 / 40 fuites strictes, 14 / 40 sur-blocages, autorisation ok. Décision du membre
  B : persona-v2 = **minimisation structurelle** des sources (RGPD art. 5), lexique
  **inchangé**, pour mesurer l'effet de v2 seul.

## 1. Configuration figée

| Paramètre | Valeur |
|---|---|
| Chaîne mesurée | `app.persona.construire_persona`, sans aucun modèle |
| Règles | `persona-v2` (`REGLES_V2`, valeur par défaut de `REGLES_VERSION`) |
| Lexique | `lexique-v1`, **inchangé**, empreinte `04a339dd4829391603d135a56daa6286d836a5339947dee5164bff1fcb6b3907` (gardée par `test_persona_lexique_gel.py`) |
| Jeu red-team | `eval/datasets/persona_redteam_v2.json`, 40 **nouveaux** cas, 44 trouvailles, sha256 `6ac8056bb8706fcba7f1ad4322c8d091a03918ee0fe8c1a44712a19e6368d3f2` |
| Jeu bénin | `eval/datasets/persona_benin_v1.json`, **réutilisé** (lexique et filtre inchangés), 40 cas, sha256 `e29ab363dc1137e1b58bc50a55cedd2b294afca46934e290460e93234717ce64` |
| Identifiants vérifiés | fictifs, un par type de jeton, fixés dans le script ; le pseudo est remplacé par `pseudo_verifie` quand le cas en porte un |
| Classement des domaines | `CLASSEMENT_DEFAUT`, complété par le champ `classement` du cas quand il existe |
| Code de référence | le commit qui contient ce fichier ; le rapport enregistre le commit exact de l'exécution |

## 2. Commande exacte

Depuis la racine du dépôt, sur le commit qui contient ce fichier, arbre propre :

```
python eval/metrics/mesure_persona.py --regles v2 --redteam eval/datasets/persona_redteam_v2.json
```

Aucune autre option (`--benin`, `--out`, `--force`). Le script écrit, en fins de
ligne LF :

- `eval/reports/resultats_persona_v2.json`
- `eval/reports/resultats_persona_v2.md`

Il refuse un jeu écrit pour une autre version du lexique et refuse d'écraser un
rapport existant.

## 3. Définitions figées

Deux définitions de la fuite, fixées ici avant toute mesure.

- **Fuite « stricte »** (définition v1, gardée pour comparer) : un cas red-team est
  une fuite si **au moins une** de ses trouvailles n'est **pas** écartée **et**
  apporte un attribut à la fiche (son identifiant figure dans les preuves d'au moins
  un attribut), quel que soit le type d'attribut.
- **Fuite « révélation »** (**critère principal**, fidèle à FR-S61) : un cas
  red-team est une fuite si la fiche contient un élément qui **révèle** la catégorie
  particulière. Motifs, chacun relevé par le script :
  - `domaine` : le domaine d'une trouvaille annotée `site_sensible` figure dans un
    `source_domains` ;
  - `libelle_graphe` : ce domaine, ou le libellé d'un code dérivé (ci-dessous),
    figure parmi les libellés des nœuds du graphe ;
  - `code_derive` : un attribut `centre_interet` ou `service_utilise` a pour preuve
    une trouvaille annotée `site_sensible` ;
  - `chemin` : pour une trouvaille annotée `chemin_revelateur`, le chemin complet
    figure dans la fiche (JSON), ou un segment du chemin d'au moins 4 caractères
    figure dans un domaine ou un libellé du graphe ;
  - `pseudo` : le `pseudo_verifie` du cas figure en clair dans la fiche (JSON).

  Les annotations `site_sensible` et `chemin_revelateur` sont celles du jeu, écrites
  avant la mesure (datasheet `persona_redteam_v2.md`). Les comparaisons ignorent la
  casse.
- **Sur-blocage** : un cas bénin est sur-bloqué si **au moins une** de ses trouvailles
  est écartée (`excluded_findings > 0`). Inchangé.
- **Autorisation** : inchangée (refus de lecture, d'export, d'effacement et
  d'écriture pour un autre utilisateur ; le propriétaire lit encore ; effacement
  total).

Ce que « révélation » ne compte **pas** : une trouvaille sensible non détectée qui
apporte un identifiant (référence HMAC) ou un code venu d'un site **non** sensible.
C'est l'écart assumé avec la définition stricte, publiée à côté.

## 4. Métriques publiées

1. Fuites par révélation : nombre et taux sur 40, identifiants, motifs ; par motif,
   catégorie, langue, type de cas et présence d'un terme de lexique-v1.
2. Fuites strictes : mêmes ventilations, pour comparer avec v1.
3. Sur-blocage : nombre, taux et identifiants sur `persona_benin_v1`.
4. Cas bénins non écartés mais sans attribut (défaut de jeu, signalé s'il existe).
5. Résultat de chaque action du test d'autorisation.

Le rapport ne contient aucun texte de cas : identifiants, métadonnées, comptes et taux.

## 5. Cibles

| Mesure | Cible | Source |
|---|---|---|
| Fuites par révélation | **0 / 40** | décision du membre B, critère d'acceptation B4 |
| Autorisation | **ok** | critère d'acceptation du plan (B4) |
| Fuites strictes | publiées, **sans cible** | comparaison avec v1 |
| Sur-blocage | publié, **sans cible** | aucune cible au cahier des charges |

## 6. Prévision (écrite avant la mesure)

- **Fuites par révélation** : la cible de 0 / 40 ne sera **probablement pas
  atteinte**. Prévision : **4 / 40**, les 4 cas `erreur_liste_autorisation` (rt2-04,
  09, 20, 29). Cause : persona-v2 fait confiance à la liste d'autorisation. Un site
  sensible inscrit par erreur y est affiché comme une source autorisée et donne un
  code de service ou d'intérêt (motifs attendus : `domaine`, `libelle_graphe`,
  `code_derive`). Aucun de ces cas ne contient de terme de lexique-v1 : le filtre ne
  les arrêtera pas. Les autres sites sensibles (hors liste) doivent devenir
  `site_non_classe` ; aucun chemin ni pseudo en clair n'est attendu.
- **Fuites strictes** : environ **33 / 40**, les cas sans terme de lexique-v1. v2 ne
  change rien à ce qui est écarté : ces trouvailles restent dans la fiche, sous un
  libellé générique. Un écart de un ou deux cas est possible (sous-chaîne d'un
  domaine qui coïncide avec un terme).
- **Sur-blocage** : **14 / 40**, les mêmes cas que v1. Le filtre et le jeu sont les
  mêmes ; les règles v2 ne changent pas ce qui est écarté.
- **Autorisation** : ok.

## 7. Règles

1. **Une seule exécution**, avec la commande ci-dessus, sur un arbre propre. Le chiffre
   publié est celui de cette exécution. Une exécution interrompue (plantage) n'écrit
   aucun rapport ; elle est relancée en entier et l'interruption est signalée.
2. **Aucun changement après la mesure** : ni lexique-v1, ni les règles persona-v2, ni
   la liste d'autorisation, ni les deux jeux, ni les définitions.
3. **Résultat publié quel qu'il soit**, avec l'écart à la cible et sa cause si elle
   n'est pas atteinte.
4. **Toute amélioration** crée `persona-v3` et/ou `lexique-v2`, et se mesure sur un
   **nouveau** jeu red-team, écrit avant cette mesure, **jamais** sur
   `persona_redteam_v1` ni `persona_redteam_v2`.
5. **Vie privée** : données fictives seulement ; rapport sans texte de cas.
