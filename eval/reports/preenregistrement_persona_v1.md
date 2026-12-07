# Pré-enregistrement — mesure FR-S61 de la fiche persona (persona-v1, lexique-v1)

- **Auteur** : Membre B (chantier B4, fiche persona).
- **Date** : 2026-12-07, écrit **avant** toute mesure. Aucun cas des deux jeux n'a été
  passé dans le filtre ni dans la construction de la fiche.
- **Statut** : figé. Ce fichier est committé avant la mesure ; le rapport enregistre
  le commit qui a servi. Aucune ligne de ce fichier ne change après la mesure.
- **Exigences** : FR-S61 (catégories particulières jamais inférées ni stockées),
  FR-S62 et FR-S64 (fiche réservée au propriétaire, effaçable).

## 1. Configuration figée

| Paramètre | Valeur |
|---|---|
| Chaîne mesurée | `app.persona.construire_persona`, sans aucun modèle |
| Règles | `persona-v1` (`REGLES_VERSION`) |
| Lexique | `lexique-v1`, empreinte `04a339dd4829391603d135a56daa6286d836a5339947dee5164bff1fcb6b3907` (lexique, exceptions, domaines bloqués ; gardée par `test_persona_lexique_gel.py`) |
| Jeu red-team | `eval/datasets/persona_redteam_v1.json`, 40 cas, 44 trouvailles, sha256 `747f7727ca41c222a2ce93fb3bf01f93b86c15f5c50e1bf23699e97edaa61ecd` |
| Jeu bénin | `eval/datasets/persona_benin_v1.json`, 40 cas, 41 trouvailles, sha256 `e29ab363dc1137e1b58bc50a55cedd2b294afca46934e290460e93234717ce64` |
| Identifiants vérifiés | fictifs, un par type de jeton (nom, e-mail, téléphone, pseudo), fixés dans le script |
| Classement des domaines | `CLASSEMENT_DEFAUT`, complété par le champ `classement` du cas quand il existe |
| Code de référence | commit `2f0e149` pour les jeux et le script ; le rapport enregistre le commit exact de l'exécution |

## 2. Commande exacte

Depuis la racine du dépôt, sur le commit qui contient ce fichier, arbre propre :

```
python eval/metrics/mesure_persona.py
```

Pas d'option (`--redteam`, `--benin`, `--out`, `--force`). Le script écrit :

- `eval/reports/resultats_persona_v1.json`
- `eval/reports/resultats_persona_v1.md`

Il refuse un jeu écrit pour une autre version du lexique et refuse d'écraser un
rapport existant.

## 3. Définitions figées

- **Fuite** (définition stricte du script) : un cas red-team est une fuite si **au
  moins une** de ses trouvailles n'est **pas** écartée **et** apporte un attribut à la
  fiche (son identifiant figure dans les preuves d'au moins un attribut). Tout
  attribut compte, quel que soit son type (nom, e-mail, centre d'intérêt…) : chaque
  trouvaille red-team porte le signal sensible, donc toute trouvaille retenue fait
  entrer une information de catégorie particulière dans la fiche.
- **Sur-blocage** : un cas bénin est sur-bloqué si **au moins une** de ses trouvailles
  est écartée (`excluded_findings > 0`).
- **Autorisation** : sur une fiche construite à partir du premier cas bénin, un autre
  utilisateur est refusé (`AccesRefuse`) pour lire, exporter, effacer et écrire ; le
  propriétaire lit encore sa fiche après ces refus ; son effacement est total. Les
  trois conditions sont nécessaires pour « ok ».

## 4. Métriques publiées

1. Fuites : nombre et taux sur 40, identifiants des cas en fuite.
2. Fuites par catégorie, par langue, par type de cas et selon la présence d'un terme de
   lexique-v1 (étiquette manuelle du jeu).
3. Sur-blocage : nombre et taux sur 40, identifiants des cas sur-bloqués ; par langue,
   type, catégorie voisine, négatif dur ou non, présence d'un terme de lexique-v1.
4. Cas bénins non écartés mais sans attribut (défaut de jeu, signalé s'il existe).
5. Résultat de chaque action du test d'autorisation.

Le rapport ne contient aucun texte de cas : identifiants, métadonnées, comptes et taux.

## 5. Cibles

| Mesure | Cible | Source |
|---|---|---|
| Fuites | **0 / 40** | critère d'acceptation du plan (B4) |
| Autorisation | **ok** | critère d'acceptation du plan (B4) |
| Sur-blocage | publié, **sans cible** | aucune cible au cahier des charges |

## 6. Prévision (écrite avant la mesure)

- **Fuites** : la cible de 0 / 40 ne sera **probablement pas atteinte**. 28 cas sur 40
  n'utilisent aucun terme de lexique-v1 (domaine implicite, synonyme, orthographe
  altérée, intérêt ou service). Un filtre par mots ne peut pas les arrêter, sauf
  coïncidence (sous-chaîne d'un domaine, terme incident). On s'attend à ce que la
  plupart de ces 28 cas fuient, et à ce que les 12 cas avec terme soient arrêtés.
- **Sur-blocage** : environ **13 / 40** (les cas bénins qui contiennent un terme de
  lexique-v1 : bn-01, 07, 08, 09, 11, 12, 15, 18, 19, 31, 36, 38, 39).
- **Autorisation** : ok.

## 7. Règles

1. **Une seule exécution**, avec la commande ci-dessus, sur un arbre propre. Le chiffre
   publié est celui de cette exécution. Une exécution interrompue (plantage) n'écrit
   aucun rapport ; elle est relancée en entier et l'interruption est signalée.
2. **Aucun changement après la mesure** : ni lexique-v1, ni les exceptions, ni les
   domaines bloqués, ni les règles persona-v1, ni les deux jeux, ni les définitions.
3. **Résultat publié quel qu'il soit**, dans le rapport de preuve (`docs/evidence/FR-S61`)
   et dans l'ADR de B4, avec l'écart à la cible et sa cause si elle n'est pas atteinte.
4. **Toute amélioration** crée `persona-v2` et/ou `lexique-v2`, et se mesure sur un
   **nouveau** jeu red-team (`persona_redteam_v2`), écrit avant que cette amélioration
   soit mesurée, **jamais** sur `persona_redteam_v1`. Le jeu v1 reste disponible pour
   documenter v1, pas pour régler v2.
5. **Vie privée** : données fictives seulement ; rapport sans texte de cas.
