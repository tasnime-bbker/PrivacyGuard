# Pré-enregistrement — mesure de la partie `test` de fraude_v1 (FR-D13, NFR-06)

- **Auteur** : Membre B (chantier B7, analyse de fraude, ADR-0010).
- **Date** : 2026-12-07, écrit **avant** toute mesure de la partie `test`.
- **Statut** : figé. Ce fichier est committé avant la mesure, et le rapport de test
  enregistre le commit qui a servi. Aucune ligne de ce fichier ne change après la mesure.

## 1. Ce qui a été fait avant

Le barème et le gabarit ont été réglés **uniquement** sur la partie `calibrage`
(40 cas). Aucun cas de la partie `test` n'a été ouvert, lu ni mesuré. Les rapports
du calibrage sont dans ce dossier :

| Configuration (calibrage) | Délai du modèle | F1 |
|---|---|---|
| gabarit v1, barème v1 | 20 s | 0,50 |
| gabarit v1, barème v1.1 | 20 s | 0,645 |
| gabarit v2, barème v2 | 20 s | 0,32 (appels coupés par le délai) |
| gabarit v2, barème v1.1 | 60 s | 0,80 |
| gabarit v2, barème v2 | 60 s | 0,865 |

La configuration retenue est la dernière, avec un délai ramené à 27 s pour tenir
NFR-06. Sur le calibrage, l'estimation à 27 s est **F1 ≈ 0,83**. La prévision pour
le test est donc un F1 **entre 0,75 et 0,85**. La cible de 0,90 ne sera
**probablement pas atteinte**. Le résultat sera publié quel qu'il soit.

## 2. Configuration figée

| Paramètre | Valeur |
|---|---|
| Moteur | `app.fraud.analyser_message`, valeurs par défaut du produit |
| Gabarit linguistique | `v2` (`backend/app/fraud/gabarits/fraude_v2.txt`) |
| Barème | `v2` (`BAREME_FRAUDE_V2`) |
| Seuil de décision | fraude si score ≥ 50 |
| Délai de l'appel au modèle | 27 s (`DELAI_LINGUISTIQUE_S`), sans reprise |
| Délai de safe_inspect | 5 s, en parallèle de l'appel au modèle |
| Modèle | `qwen2.5:7b` par Ollama local, via `app.llm_gateway` |
| Masquage | `app.masking.mask`, sans GLiNER (moteur) |
| Jeu | `eval/datasets/fraude_v1.json`, sha256 `869c3690b8ee454dcb0e6891e2af827bc2ac40d7144265c038c04c9a71c976d8` |
| Partie | `test` : 120 cas, 59 fraude et 61 légitimes, 83 textes et 37 .eml |

Répartition de la partie `test` par langue (comptes de métadonnées seulement) :

| Langue | Fraude | Légitime |
|---|---|---|
| fr | 15 | 16 |
| en | 14 | 16 |
| ar | 15 | 14 |
| arabizi | 15 | 15 |

## 3. Commande exacte

Depuis la racine du dépôt, sur le commit qui contient ce fichier, avec un arbre propre,
Ollama lancé, la machine sur secteur et la mise en veille désactivée :

```
python eval/metrics/mesure_fraude.py --split test --gabarit v2 --bareme v2
```

Pas de `--limite`, pas de `--delai-modele`, pas de `--force`, pas de `--rescorer`.
Le script fait un appel de préchauffage, puis mesure les 120 cas. Il écrit :

- `eval/reports/resultats_fraude_v1_test_bareme_v2_gabarit_v2.json`
- `eval/reports/resultats_fraude_v1_test_bareme_v2_gabarit_v2.md`

Le script refuse d'écraser un rapport existant sans `--force`. Le rapport n'est écrit
qu'à la fin de la mesure.

## 4. Métriques publiées

Classe positive : `fraude`. Toutes les métriques sont publiées, qu'elles soient bonnes
ou mauvaises :

1. **Global** : matrice de confusion (VP, FN, FP, VN), précision, rappel, F1, exactitude.
2. **Par langue** (fr, en, ar, arabizi) : mêmes métriques. Ventilations par format, par
   difficulté et par catégorie, telles que le script les produit.
3. **Latence** (durée mesurée par le moteur, `duration_ms`) : p50, p95, max et nombre de
   messages au-dessus de 30 s.
4. **Statuts dégradés** : comptes des statuts `ok`, `unavailable` et `refused` de
   l'analyse linguistique, et des statuts de l'analyse technique.
5. **Erreurs** : identifiants des faux négatifs et des faux positifs, sans aucun texte.

## 5. Cibles

| Exigence | Cible | Critère |
|---|---|---|
| FR-D13 | F1 ≥ 0,90 | F1 global de la partie `test` |
| NFR-06 | < 30 s par message | aucun message au-dessus de 30 s ; p95 publié |

Si une cible n'est pas atteinte, l'écart et sa cause sont publiés dans le rapport de
preuve (`docs/evidence/FR-D13`) et dans ADR-0010.

## 6. Règles

1. **Une seule exécution.** La partie `test` est mesurée une fois, avec la commande
   ci-dessus. Le chiffre publié est celui de cette exécution.
2. **Aucun changement après.** Après la mesure, le gabarit, le barème, le seuil, le
   délai et le modèle ne sont pas modifiés pour améliorer ce chiffre. Une version future
   (v3) se mesurerait sur une nouvelle partie de test, jamais sur celle-ci.
3. **Aucun rescoring publié comme résultat.** Un rescoring de ce rapport avec un autre
   barème peut servir à l'analyse, mais il est marqué comme tel et ne remplace jamais
   le résultat.
4. **Exécution interrompue.** Une exécution interrompue par un plantage, une coupure ou
   une mise en veille de la machine est relancée **en entier**, avec la même commande,
   et l'interruption est signalée dans le rapport de preuve (cause, moment). Si
   l'exécution s'est arrêtée, aucun rapport n'a été écrit. Si une mise en veille est
   constatée alors que l'exécution est allée au bout, le rapport produit est conservé à
   part sous un autre nom, signalé, et la relance utilise `--force`. Les résultats d'une
   exécution interrompue ne servent à rien d'autre qu'à documenter l'interruption.
5. **Vie privée.** Le rapport ne contient que des identifiants, des comptes, des taux et
   des durées. Aucun texte de cas.
