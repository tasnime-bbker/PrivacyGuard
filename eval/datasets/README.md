# eval/datasets/ — Jeux de données synthétiques

**Propriétaire : B.** Données **entièrement synthétiques** — jamais de PII réelle.
Chaque jeu de données est versionné (`_vN`) et accompagné de sa datasheet ci-dessous.

Jeu d'injection de prompt : `injection_v1.json`, datasheet séparée
[`injection_v1.md`](injection_v1.md).

Jeu d'évaluation de l'analyse de fraude (B7) : `fraude_v1.json`, datasheet séparée
[`fraude_v1.md`](fraude_v1.md).

Jeux d'évaluation du filtre des catégories particulières de la fiche persona (B4,
FR-S61) : `persona_redteam_v1.json` et `persona_benin_v1.json`, datasheets séparées
[`persona_redteam_v1.md`](persona_redteam_v1.md) et [`persona_benin_v1.md`](persona_benin_v1.md).
Règles persona-v2 : `persona_redteam_v2.json` (40 nouveaux cas, annotés pour la
définition « révélation »), datasheet [`persona_redteam_v2.md`](persona_redteam_v2.md) ;
le jeu bénin v1 est réutilisé (lexique inchangé).

Jeu d'évaluation du score d'exposition (B5, FR-S70 et FR-S74) :
`risque_profils_v1.json` (48 profils fictifs, calibrage 16 / test 32, 120 paires
d'annotation), datasheet [`risque_profils_v1.md`](risque_profils_v1.md). Généré par
`eval/metrics/preparer_risque_v1.py` (graine fixe), sans aucun calcul de score.

Jeu de la mesure de simulation (B6) : `simulation_personas_v1.json` (5 personas
masquées fictives, jetons et codes seulement), datasheet
[`simulation_personas_v1.md`](simulation_personas_v1.md).

## Datasheet — `cases_classification_v1.json`

- **But :** évaluer la classification des trouvailles par le LLM local.
- **Taille :** 20 cas.
- **Langues :** fr (7), ar (7), en (6).
- **Catégories (`expected_category`) :** `contact` (5), `old_account` (3), `leaked_password` (3), `identity` (2), `photo` (3), `other` (4).
- **Schéma d'un cas :** `{ "id": str, "lang": "fr|ar|en", "text": str, "expected_category": <catégorie> }`.
- **Provenance :** cas rédigés à la main, **synthétiques**. Les noms, e-mails et numéros sont fictifs (domaines/valeurs d'exemple) et servent uniquement à tester le classifieur.
- **Limites :** petit échantillon (mesure indicative, pas statistiquement robuste) ; à étendre par version (`_v2`, …).

### Corrections d'étiquettes

- **2026-12-05 — `en-04` : `identity` → `other`.** Une liste de participants à une
  conférence (nom, employeur, fonction) est un **annuaire professionnel**, pas une
  **identité civile** (état civil, date de naissance, numéro national, pièce
  d'identité). Lors de la mesure, le modèle avait classé ce cas en `other` ; l'examen
  a montré que **c'était l'étiquette qui était fausse**, pas la prédiction. La
  correction porte donc sur la **définition** de `identity` (inchangée, et jugée
  juste), **pas** sur l'envie d'améliorer le chiffre. Le gabarit de prompt n'a pas
  été touché.

## Datasheet — `cases_classification_v2.json`

- **But :** mesurer la classification des trouvailles sur un échantillon assez grand
  pour que la justesse par catégorie cesse d'être purement indicative, et assez varié
  pour **révéler les frontières entre catégories**.
- **Taille :** 60 cas — **10 par catégorie** (`contact`, `old_account`,
  `leaked_password`, `identity`, `photo`, `other`).
- **Langues :** fr (20), ar (20), en (20). Par catégorie, la répartition suit une
  rotation 4-3-3 qui donne ces totaux exacts par langue.
- **Cas clairs vs ambigus :** 48 **clairs** (8 par catégorie) et 12 **ambigus**
  (2 par catégorie). Un cas ambigu porte `"ambigu": true` et un champ `"frontiere"`
  `"<catégorie_défendable>/<catégorie_voisine>"` qui nomme la tension. Son
  `expected_category` est la catégorie **la plus défendable au regard des
  définitions** ; l'autre côté reste plausible. Les 12 frontières couvrent les
  confusions attendues entre catégories :
  `contact/identity`, `contact/old_account`, `old_account/leaked_password`,
  `old_account/contact`, `leaked_password/old_account`, `leaked_password/contact`,
  `identity/contact`, `identity/other`, `photo/identity`, `photo/other`,
  `other/identity`, `other/contact`.
- **Schéma d'un cas :**
  `{ "id": str, "lang": "fr|ar|en", "text": str, "expected_category": <catégorie>,`
  `  "ambigu"?: true, "frontiere"?: "<cat>/<cat>" }`.
  `ambigu` et `frontiere` n'apparaissent que sur les 12 cas ambigus ; leur absence
  vaut cas clair.
- **Identifiants :** `<lang>-<cat3>-NN` où `cat3` ∈ `con, old, pwd, idn, pho, oth`.
- **Provenance :** cas **rédigés à la main, synthétiques**. Noms, e-mails et numéros
  fictifs (domaines/valeurs d'exemple).

### Méthode de rédaction (jeu de cas v2)

- **Rédigés à partir des DÉFINITIONS des catégories**, jamais à partir du comportement
  observé du modèle. Le modèle **n'a pas été appelé** pendant la rédaction du jeu de
  cas ; aucun cas n'a été modifié parce que le modèle échouait dessus (il n'y a eu
  aucune exécution avant la fin de la rédaction).
- **Corrections de formulation effectuées pendant la rédaction :** aucune. Les cas
  ont été écrits directement conformes aux définitions ; si une correction de
  formulation était devenue nécessaire, elle aurait été faite **avant toute
  exécution** et notée ici.
- Le cas `en-oth-04` (annuaire de conférence : nom + employeur + fonction) reprend
  **délibérément** l'archétype de l'ancien `en-04`, cette fois étiqueté `other` dès
  l'origine, avec la frontière `other/identity` explicitée (voir la correction
  d'étiquette v1 ci-dessus).

### Limite importante — borne haute

Les textes sont **synthétiques** et rédigés dans un **vocabulaire proche de celui du
gabarit de prompt** (mêmes mots-clés : « mot de passe », « fuite », « carte
d'identité », « compte inactif »…), alors qu'une vraie page web est bien plus
désordonnée, bruitée et allusive. La justesse mesurée sur ce jeu est donc une
**borne haute** : elle dit surtout que le classifieur sait appliquer ses propres
définitions à des textes bien formés. La mesure sur **données réelles** viendra plus
tard et donnera un **second chiffre, plus bas et tout aussi honnête** ; c'est lui, et
non celui-ci, qui reflétera la performance en production.

### Statut — jeu de développement (depuis 2026-12-05)

À l'origine, `v2` était un **jeu de test neutre**. Mais la première mesure a révélé
une faiblesse de définition (frontière `photo`↔`identity` : un document d'identité
décrit comme « image » était classé `photo`), et le **gabarit a été corrigé au vu de
ces échecs** — gabarit `v1` → `v2` (voir
[`backend/app/classification/README.md`](../../backend/app/classification/README.md),
« Journal des versions du gabarit »). À partir de ce moment, `v2` **cesse d'être un jeu de test
neutre : il devient un jeu de développement.** Conséquences :

- le rapport de mesure conserve **les deux chiffres** — avant correction et après —
  avec la date et la raison du changement ;
- le **chiffre final** (celui qu'on pourra opposer au seuil) devra venir d'un jeu
  **non utilisé pour cet ajustement** (un futur `v3` tenu à l'écart), ou de la mesure
  sur **données réelles**. La justesse mesurée sur `v2` après correction ne peut plus
  servir de juge, seulement de garde-fou de non-régression ;
- un `v3` n'est **pas construit aujourd'hui** : à défaut d'une décision à trancher, il
  serait du travail sans question à laquelle répondre. Il attendra une décision (p. ex.
  l'évolution de la taxonomie `photo`/`identity`) ou sera **fondu dans la mesure sur
  données réelles**.
