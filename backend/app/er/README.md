# backend/app/er — Résolution d'entité (B3)

**Propriétaire : B.** Décide si un signalement concerne **l'utilisateur déclaré** ou un
**homonyme** du même nom, par un **barème pondéré explicite**. Entrée : une `RawCapture`
(texte en clair) + un `ProfilUtilisateur` ; sortie : un **score borné**, une **bande de
décision**, et la **liste des critères** ayant contribué, pour que l'interface explique.

Décisions de conception figées en [ADR-0007](../../../docs/adr/0007-resolution-d-entite-par-bareme-pondere.md).

## Pas de modèle — et pourquoi

- **Aucun modèle de langage.** La décision déclenche des actions **irréversibles** côté
  utilisateur (p. ex. une demande de suppression). Elle doit être **explicable** et
  **reproductible** : « confirmé parce que l'e-mail correspond exactement et que
  l'établissement cité est celui déclaré ».
- **Aucun modèle entraîné, pour l'instant.** Les six identités synthétiques ne sont pas
  des données d'entraînement : un modèle ajusté dessus apprendrait les habitudes du
  générateur. On pose donc un **barème explicite** — critères, poids, somme — dont les
  poids sont **posés par raisonnement**, documentés ici, puis **évalués** sur les
  fixtures (`eval/metrics/mesure_er.py`). Le jour où de vraies données étiquetées
  existent, on remplacera le barème par un modèle ajusté : ce sera un **ADR à part**.

## « Score borné », pas « probabilité »

Le nombre rendu est une **somme de poids plafonnée à 1,0**. Le contrat `ErScore` nomme
le champ `probability` (on n'y touche pas), mais ce n'est **pas** une probabilité
calibrée : **0,80 ne signifie pas « 80 % de chances »**. La documentation et les
explications destinées à l'interface emploient partout le mot **score**.

## API

```python
from app.er import resoudre_entite, decider, ProfilUtilisateur, DecisionEr, ResultatEr

resultat: ResultatEr = resoudre_entite(capture, profil)   # capture : RawCapture
# resultat.er.probability : float   (score borné 0..1)
# resultat.er.signals      : dict[str, float]   (critère -> poids, pour les présents)
# resultat.decision        : DecisionEr   (confirme | a_revoir | rejete)
# resultat.contributions   : liste de ContributionCritere (TOUS les critères, + phrase UI)
```

`ProfilUtilisateur.depuis_identifiants(identifiers, *, adresses=…, villes_supplementaires=…)`
construit le profil à partir d'une liste de `VerifiedIdentifier` (contrat partagé **non
modifié**) plus ce que le contrat ne porte pas (adresse précise, graphies de ville en
arabe).

## Le barème (v1)

`score = min(1,0 ; Σ poids des critères présents)`.

| Critère | Observe dans le texte en clair | Poids | Raisonnement |
|---|---|---:|---|
| `email_exact` | l'e-mail vérifié apparaît (bornes, casse pliée) | **0,80** | **unique** → quasi décisif |
| `phone_exact` | le téléphone vérifié, après normalisation des 5 formats → 8 chiffres | **0,80** | quasi unique |
| `address_exact` | l'adresse précise (fr **ou** ar) apparaît | **0,50** | forte, mais partageable |
| `handle_exact` | un pseudo vérifié apparaît en jeton entier (pas la partie locale d'un e-mail) | **0,50** | distinctif, mais réutilisable |
| `employer_exact` | l'employeur déclaré apparaît | **0,25** | partagé par les collègues |
| `school_exact` | l'établissement déclaré apparaît | **0,25** | partagé par les anciens élèves |
| `city_exact` | la ville déclarée apparaît | **0,10** | partagée par des milliers de gens |
| `name_present` | le nom (une des formes) apparaît | **0,00** | **partagé par les 6 homonymes → ne prouve rien** |

**Correspondance forte vs simple nom partagé.** C'est encodé **dans les poids** : les
identifiants liés à **une seule** identité (e-mail, téléphone, puis pseudo/adresse)
portent toute la masse ; le **nom, partagé par tous les homonymes, porte zéro**. « Même
nom » seul ne franchit jamais 0,50 ; « e-mail exact » place d'emblée à 0,80.

## Bandes de décision (figées, ADR-0007)

| Score | Décision | Suite |
|---|---|---|
| ≥ 0,85 | `confirme` | confirmé automatiquement |
| 0,50 – 0,85 | `a_revoir` | soumis à l'utilisateur |
| < 0,50 | `rejete` | homonyme écarté |

**Un identifiant unique seul (0,80) place en « à revoir », pas en « confirmé ».** Ce
n'est pas que l'e-mail soit faible — il est très fort. C'est que les **erreurs sont
asymétriques** : une confirmation à tort peut déclencher une suppression portant sur les
données d'un tiers ; un « à revoir » à tort coûte un clic. Quand les coûts diffèrent, le
défaut penche vers l'erreur la moins chère → la confirmation exige une **corroboration**.
Le prix de ce choix — la **taille de la bande « à revoir »** (charge humaine) — est
**chiffré** par `eval/metrics/mesure_er.py` ; si la bande est ingérable, on rediscutera
les poids.

## Discipline PII — texte en clair

L'ER lit `RawCapture.raw_text` **en clair** (comparer un e-mail exige l'e-mail), *avant*
masquage ; l'`ErScore` produit est ensuite attaché au `Finding` masqué. Ce module obéit
donc à la **même discipline que le masquage** : **aucune valeur en clair** dans les
journaux (on n'y met que l'identifiant de capture, la décision et les **noms** des
critères) ni dans les explications rendues à l'interface (phrases figées du barème).
Vérifié par `tests/test_pas_de_pii_en_clair.py` (sur le modèle de
`test_mapping_stays_in_memory`).

## Mémoire des réponses — une boucle, pas un pis-aller

Une réponse de l'utilisateur sur un signalement « à revoir » est **conservée**
(`decisions.py`) pour qu'au scan suivant la **même page** (clé `(user_id, content_hash)`)
ne lui soit pas resoumise. On ne stocke **aucune PII** : `user_id`, `content_hash`,
décision (confirmé/rejeté), horodatage. Abstraction `JournalDecisions` + implémentation
de référence sur fichier ; le stockage durable du produit implémentera le même protocole.
Ces réponses sont, à terme, des **données étiquetées par de vrais utilisateurs** — la
condition qui permettra un jour de remplacer le barème par un modèle ajusté (ADR-0007).

## Tests

```bash
cd backend
python -m pytest app/er/tests
```

**Aucun modèle, aucun réseau.** Profils et captures synthétiques montés à la main. Le
test pivot (`test_nom_seul_est_rejete`) vérifie qu'un nom partagé ne confirme jamais ; la
qualité du barème sur les 220 fixtures se mesure dans `eval/`, pas en pytest.
