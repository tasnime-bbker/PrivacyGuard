# backend/app/risk — Risque (B5)

**Propriétaire : B.** Deux notions distinctes, à ne pas confondre :

| | **Gravité d'une trouvaille** | **Score d'exposition d'un utilisateur** |
|---|---|---|
| Question | « cette trouvaille est-elle grave ? » | « à quel point suis-je exposé, et à quoi ? » |
| Entrée | **une** trouvaille (catégorie, confiance, décision ER) | **toutes** les trouvailles retenues, la fiche persona, des dates |
| Sortie | `Severity` (`low` à `critical`) + score borné 0..1 | score 0 à 99, 5 scénarios, parts, plan d'action (`RiskAssessment`, contrat I-11) |
| Code | `scorer_risque` (`scoring.py`, `bareme.py`) | `evaluer_risque` (`exposition.py`, `bareme_exposition.py`) |
| Exigences | ordre de traitement des signalements | FR-S70 à FR-S74 |

Les deux sont déterministes, explicables et **sans modèle**, mêmes principes que
l'ER (B3) : ils décident de l'ordre d'action sur des données personnelles et doivent
se justifier sans texte en clair. La gravité ne sert pas d'entrée au score
d'exposition : chacun a son barème.

## « Un score, pas une probabilité »

Valable pour **les deux** notions.

- **Gravité** : `ResultatRisque.score` est un produit de facteurs **plafonné à 1,0**,
  calibré sur rien. **0,80 ne signifie pas « 80 % de chances ».** La `Severity` en
  est la traduction en bandes.
- **Exposition** : `global_score` = 63 ne signifie **pas** « 63 % de chances d'être
  usurpé ». C'est la composition, avec saturation, de facteurs **ordinaux** fixés
  par le barème (sensibilité, visibilité, fraîcheur, exploitabilité) et de la
  confiance de l'ER. Il sert à **comparer** (deux moments, deux scénarios, deux
  actions), pas à prédire.

Partout, on emploie le mot **score**.

# 1. Gravité d'une trouvaille (`scorer_risque`)

Transforme un signalement **confirmé** en une **gravité ordonnée**, pour que
l'utilisateur sache par quoi commencer.

## Forme du barème

```
score = base_catégorie × facteur_entité × facteur_confiance × (1 + Σ amplificateurs)
```

Le **multiplicatif** fait tomber la contrainte « un signalement rejeté par l'ER n'a
pas de risque » toute seule : pour une décision `rejete`, le facteur d'entité est
absent → `scorer_risque` rend **`None`** (aucune gravité, donc aucun `Finding`). Le
score ne s'applique jamais à ce qui n'a pas été **confirmé** ou **soumis à revue**.

| Facteur | Observe | Valeurs |
|---|---|---|
| base catégorie | gravité propre à la catégorie | `leaked_password` 0,85 · `identity` 0,60 · `photo` 0,45 · `contact` 0,40 · `old_account` 0,30 · `other` 0,20 |
| facteur entité | décision ER | `confirme` ×1,0 · `a_revoir` ×0,6 · `rejete` → **None** |
| facteur confiance | confiance du classifieur | `0,5 + 0,5 × confiance` (une catégorie peu sûre tempère, sans annuler) |
| ampli `source_fuite` | donnée sur fuite / courtier de données | +0,20 |
| ampli `page_active` | page encore joignable | +0,12 |

**Coûts d'erreur asymétriques.** Un identifiant fort mais une identité seulement
« à revoir » n'atteint pas « critical » : une confirmation à tort peut viser les
données d'un tiers, un « à revoir » à tort coûte un clic.

## Bandes (score borné → `Severity`)

| Score | `Severity` |
|---|---|
| ≥ 0,80 | `critical` |
| 0,50 – 0,80 | `high` |
| 0,25 – 0,50 | `medium` |
| < 0,25 | `low` |

Seuils **provisoires**, à ajuster d'après la distribution mesurée (`eval/`) : un
score qui range tout dans la même bande ne trie rien.

## API

```python
from app.risk import scorer_risque, vers_severity, ResultatRisque, FacteurRisque

resultat = scorer_risque(
    categorie,          # FindingCategory (sortie de app.classification)
    confiance,          # float 0..1 (confiance du classifieur)
    resultat_er,        # ResultatEr (app.er) : porte la décision + le score d'entité
    source_fuite=...,   # bool — calculé en amont depuis la catégorie de domaine
    page_active=...,    # bool — mode public_page et http_status == 200
)
# resultat is None  -> l'ER a rejeté : aucun risque (contrainte 3)
# resultat.severity -> Severity du contrat
# resultat.score    -> score borné 0..1 (ordre fin), PAS une probabilité
# resultat.facteurs -> facteurs retenus, pour la justification en une phrase (sans PII)
```

# 2. Score d'exposition (`evaluer_risque`, barème `exposition-v1`)

Décision : [ADR-0012](../../../docs/adr/0012-score-exposition.md). Cas calculés à la
main : [`eval/reports/cas_reference_risque_v1.md`](../../../eval/reports/cas_reference_risque_v1.md).
Contrat : `RiskAssessment` (`contracts/jsonschema/risk.v1.json`, note
`docs/contrats/notes-changement-I-11.md`).

## Calcul

1. **Rétention** : `confirmed` ou `to_review`, avec p_ER ≥ 0,50. Les trouvailles
   `new`, `rejected`, `archived` et `removed` n'entrent jamais. Ensuite le filtre
   FR-S61 de B4 (`detecter_trouvaille`) écarte les catégories particulières : elles
   ne sont comptées que dans `excluded_findings`, sans motif.
2. **Types** : celui de la catégorie, puis ceux que la fiche persona attribue à la
   trouvaille (`types_depuis_persona`). Sans fiche, le statut est `partiel`.
3. **Risque** : r(i, s) = min(0,99, max_t [sensibilité(t) × exploitabilité(s, t)] ×
   visibilité × fraîcheur × p_ER). Risque global de la trouvaille : r(i) = max_s r(i, s).
4. **Saturation** : S = 100 × (1 − Π(1 − r_i)^α). Score = min(99, arrondi(S)) :
   jamais 100.
5. **Parts** (FR-S72) : S × w_i / Σw, avec w_i = −α ln(1 − r_i), au centième par la
   méthode des plus forts restes. Les parts somment donc exactement à S arrondi au
   centième. Une garde limite S à 99,99 pour les parts : le calcul flottant peut
   rendre 100,0 quand une dizaine de trouvailles sont au plafond.
6. **Actions** (FR-S74) : changer le mot de passe, demander le déréférencement,
   supprimer le compte, demander l'effacement. Chaque action applicable est
   **simulée** (`simuler_action`). Son gain = S avant − S après. Tri : gain, puis
   effort, puis code, puis trouvaille.

Le barème est gelé par empreinte (`test_bareme_exposition.py`) : toute modification
crée une nouvelle version, jamais une retouche.

## Ce qui a été vérifié, et ce qui ne l'a pas été

- **Vérifié** :
  - 10 cas calculés à la main ;
  - les propriétés : borné, monotone, saturation concave, ordre indifférent, parts =
    score, gain = écart recalculé, FR-S61 sans effet, retrait sans hausse ;
  - le contrôle des 8 paires jumelles : **7 / 8 dans le sens attendu**, le seul
    désaccord « fiche persona » étant attendu
    (`eval/reports/resultats_risque_v1_jumeaux.md`). C'est un contrôle conçu par
    l'auteur, pas une validation humaine.
- **Non vérifié** :
  - **aucune validation humaine** du classement ni de la première action.
    `eval/datasets/risque_profils_v1.json` et `eval/metrics/mesure_risque.py` sont
    prêts pour la faire ;
  - poids d'exploitabilité et α non étalonnés ;
  - date de publication non fournie par A : en production, la fraîcheur vaut 1,0
    (pire cas).

## Historique (FR-S73)

- `DepotRisque` : historique **chiffré** (protocole `Chiffreur` de A, finalité
  `risk-assessment-v1`), réservé au propriétaire, exportable, effacement total.
- `comparer(avant, apres)` : écarts par scénario, trouvailles apparues et disparues,
  et un indicateur de changement de barème.
- `RapportMensuel` : structure de données (codes et chiffres). Déclenchement par A
  (A4), rendu par C.

## API (exposition)

```python
from app.risk import EntreeRisque, evaluer_risque, simuler_action, types_depuis_persona

evaluation = evaluer_risque(
    user_id,
    [EntreeRisque(finding, publiee_le=date_ou_None, indexee=False), ...],
    types_persona=types_depuis_persona(fiche),   # ou None : statut « partiel »
    horloge=maintenant_utc,
)
# evaluation : RiskAssessment (contrat I-11, partie risque)
# ValueError : trouvaille d'un autre utilisateur, doublon, date naïve
```

## Discipline PII

**Gravité** : le scoreur ne reçoit **jamais** le texte en clair : seulement une catégorie, une
confiance, une décision d'entité et deux booléens. Ses explications (`FacteurRisque.
explication`) sont des **phrases figées**, sans aucune valeur personnelle. Vérifié
par `tests/test_pas_de_pii_en_clair.py`.

**Exposition** : aucun texte libre dans `RiskAssessment` (codes, nombres,
identifiants opaques ; vérifié sur le schéma). Le moteur n'écrit aucun journal ;
le dépôt ne journalise que des motifs codés, sans identifiant.

## Tests

```bash
cd backend
python -m pytest app/risk/tests
```

Aucun modèle, aucun réseau : barèmes déterministes. Exposition : 10 cas de
référence calculés à la main, propriétés (borné, monotonie, saturation, ordre,
parts, gains, FR-S61, retrait), historique. La qualité du **classement** sur
données réelles est mesurée dans `eval/` (voir `resultats_integration_v1`), pas en
pytest.
