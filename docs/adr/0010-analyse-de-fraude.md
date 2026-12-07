# ADR-0010 — Analyse de fraude d'un message suspect

- **Statut :** Proposé
- **Date :** 2026-12-07
- **Décideurs :** membre B ; relecture demandée à C (contrat I-14, interface) et à A
  (usage de `safe_inspect`)
- **Membre porteur :** B
- **Exigences liées :** FR-D05 (analyse linguistique), FR-D07 (corrélation avec
  l'exposition), FR-D08 (score 0-100, quatre niveaux, explication point par point),
  FR-D09 (recommandations, parcours « j'ai déjà cliqué »), FR-D13 (évaluation P/R/F1,
  cible F1 ≥ 0,90), NFR-06 (message analysé en moins de 30 s)
- **S'appuie sur :** ADR-0002 (modèle local), ADR-0003 (masquage), ADR-0004 et
  ADR-0009 (passerelle LLM et sa politique), ADR-0005 (organisation du dépôt).
- **Remplace :** le squelette `services/analysis/fraud.py` (`analyze_fraud`, qui lève
  `NotImplementedError`). Il est laissé tel quel dans le dépôt ; le moteur réel est
  `backend/app/fraud/` (`app.fraud`), conformément à ADR-0005.

## Contexte et problème

L'utilisateur colle un message suspect (SMS, WhatsApp, message direct) ou dépose un
courriel `.eml`. Il attend un verdict compréhensible : est-ce une fraude, pourquoi,
et que faire, y compris s'il a déjà cliqué ou répondu.

Contraintes :
- le message peut contenir des données personnelles, de l'utilisateur ou de tiers :
  rien ne doit atteindre le modèle en clair, ni sortir dans un journal ou un verdict ;
- un seul appel au modèle par message (ADR-0002), par la passerelle (ADR-0004,
  ADR-0009) ;
- un modèle local de 7 milliards de paramètres sur CPU : lent et imparfait ;
- 30 s au plus par message (NFR-06) ;
- un verdict explicable point par point (FR-D08), sans texte libre produit par le
  modèle ;
- l'outil `safe_inspect` de A (contrat I-13) analyse déjà liens et en-têtes, sans
  réseau.

## Options envisagées

1. **Tout confier au modèle** (verdict et score demandés au LLM).
   - Avantage : simple.
   - Inconvénients : score non traçable, non déterministe, sensible à l'injection ;
     un texte libre en sortie ; rien si le modèle est indisponible.
2. **Règles seules** (mots-clés, en-têtes, liens).
   - Avantages : rapide, déterministe.
   - Inconvénients : quatre langues dont l'arabizi, formulations variées ; les
     procédés de manipulation (urgence, autorité, usurpation) échappent aux
     mots-clés.
3. **Moteur hybride** : signaux techniques déterministes de `safe_inspect` + signaux
   linguistiques **booléens** relevés par le modèle, notés par un **barème additif
   versionné**.
   - Avantages : chaque point vient d'un signal nommé ; le modèle ne fait que cocher
     des cases dans un schéma strict ; un mode dégradé existe sans modèle.
   - Inconvénient : le score dépend du barème, qu'il faut calibrer et mesurer.

## Décision

**Option 3 retenue.**

### Chaîne de traitement (`app.fraud.analyser_message`)

1. **Extraction** : le texte collé, ou le sujet et le corps `text/plain` d'un `.eml`
   (HTML débalisé en repli, pièces jointes ignorées).
2. **Liens remplacés** par le marqueur `[lien]` : aucune URL n'atteint le modèle. Le
   marqueur n'a pas la forme d'un jeton de masquage et passe la politique d'ADR-0009.
3. **Masquage avant le modèle** : `app.masking.mask(use_gliner=False)`. Les données de
   l'utilisateur deviennent `<USER_T>`, celles des tiers `<OTHER_T_n>`. Si le masquage
   échoue, **le modèle n'est pas appelé**.
4. **Signaux techniques** : `safe_inspect` de A, lancé comme le fait `/api/safe-inspect`
   (sous-processus Python isolé `-I`, environnement réduit, 5 s au plus), **en
   parallèle** de l'appel au modèle. Seuls des drapeaux en sortent, jamais une URL ni
   un domaine. Le code de A n'est pas modifié.
5. **Un seul appel au modèle** par `interroger_modele_valide`, sans reprise, avec un
   schéma Pydantic strict (`extra="forbid"`, booléens seulement).
6. **Corrélation avec l'exposition** (FR-D07) : les jetons `<USER_T>` du message sont
   croisés avec les trouvailles **confirmées** de l'utilisateur. Information seulement,
   **0 point** : un message légitime cite aussi les données de l'utilisateur.
7. **Barème, niveau, explications figées, recommandations** ; le verdict suit le
   contrat I-14 `FraudVerdict`.

### Barème additif versionné, seuil 50

- Score = min(100, somme des points des signaux relevés). Le contrat le vérifie
  (`score == min(100, somme)`, signaux uniques).
- Quatre niveaux : `low` < 25 ≤ `medium` < 50 ≤ `high` < 75 ≤ `critical`.
- Décision binaire pour l'évaluation : **fraude si score ≥ 50**, fixée avant toute
  mesure.
- Chaque verdict porte `bareme_version`. Chaque signal porte une phrase d'explication
  **figée**, sans aucune donnée du message.

### Délai du modèle : 27 s

Fixé par le budget NFR-06, non par les résultats : 30 s moins 27 s laissent 3 s au
masquage, à l'extraction et au barème. `safe_inspect` tourne en parallèle et ne
s'ajoute pas.

### Modes dégradés

Aucun signal n'est jamais inventé :

| Situation | Statut | Effet |
|---|---|---|
| Modèle indisponible, délai dépassé, sortie non conforme | `linguistic_status = unavailable` | score sur les signaux techniques seuls |
| Politique de la passerelle refuse le prompt | `linguistic_status = refused` | idem ; motif codé journalisé, sans contenu |
| Masquage en échec | `unavailable` | le modèle n'est pas appelé |
| `safe_inspect` en échec ou hors délai | `technical_status = unavailable` | score sur les signaux linguistiques seuls |

### Vie privée

Le journal ne contient que le barème, le gabarit, le score, les statuts et la durée.
Le verdict ne contient aucun champ de contenu (ni texte, ni URL, ni domaine). Des
tests vérifient l'absence de fragments du message dans les deux.

## Historique du barème et du gabarit (calibrage seulement)

Tout réglage s'est fait sur la partie `calibrage` de `fraude_v1` (40 cas), jamais sur
la partie `test`. Rapports dans `eval/reports/`.

| Version | Contenu | Raison |
|---|---|---|
| Barème **v1** | identifiants 30, paiement 25, usurpation 20, urgence 15, autorité 10 ; identifiants_dans_url 25, ressemble_marque_connue 25, hote_mixte_ou_idn 20, hote_invalide 15, reply_to_different 15, authentification_declaree_en_echec 15, url_non_chiffree 10 | fixé avant toute mesure |
| Barème **v1.1** | paiement 25 → 35 | 8 des 14 faux négatifs du v1 relevaient un paiement avec au plus un autre procédé ; un paiement seul reste à 35 (< 50) |
| Gabarit **v2** + barème **v2** | v1.1 + `promesse_irrealiste` 20 + `secret_ou_isolement` 20 ; définitions précisées, consigne pour l'arabizi, aucun exemple tiré du jeu | procédés absents du v1 (faux gain, faux emploi, isolement) ; points fixés par B à partir du domaine, avant la mesure |

| Configuration (calibrage, 40 cas) | Délai | Précision | Rappel | F1 | Remarque |
|---|---|---|---|---|---|
| gabarit v1, barème v1 | 20 s | 1,000 | 0,333 | 0,500 | 1 statut `unavailable` |
| gabarit v1, barème v1.1 (rescoré) | 20 s | 1,000 | 0,476 | 0,645 | mêmes signaux, sans appel au modèle |
| gabarit v2, barème v2 | 20 s | 1,000 | 0,190 | 0,320 | 32 appels sur 40 coupés par le délai |
| gabarit v2, barème v1.1 (rescoré) | 60 s | 1,000 | 0,667 | 0,800 | |
| gabarit v2, barème v2 | 60 s | 1,000 | 0,762 | 0,865 | p95 24,7 s |

Le gabarit v2 est plus long (3 565 caractères contre 1 948) et le modèle met environ
23 s par message sur CPU : à 20 s, la plupart des appels étaient coupés. Le délai a
été porté à 27 s, la limite du budget. Estimation sur le calibrage à 27 s : F1 ≈ 0,83.

**Configuration retenue et livrée par défaut** : gabarit v2, barème v2, seuil 50,
délai 27 s, `qwen2.5:7b`. v1 et v1.1 restent disponibles et testés.

## Protocole d'évaluation

- Jeu `eval/datasets/fraude_v1.json` : 160 cas synthétiques, 80 fraudes et 80
  légitimes, fr, en, ar et arabizi, 70 % de texte collé et 30 % de `.eml`. Datasheet :
  `eval/datasets/fraude_v1.md`.
- Découpage stratifié (classe × langue × format), graine 20261207 : 40 cas de
  calibrage, 120 de test.
- **Pré-enregistrement** (`eval/reports/preenregistrement_fraude_v1_test.md`, commit
  `c346b78`) : configuration, commande, métriques, cibles et règles figées avant la
  mesure. Une seule exécution, aucun changement après, résultat publié quel qu'il soit.

## Résultat du test (mesure unique, commit `c346b78`)

Rapport : `eval/reports/resultats_fraude_v1_test_bareme_v2_gabarit_v2.md`.

| | Prédit fraude | Prédit légitime |
|---|---|---|
| Fraude (59) | 36 | 23 |
| Légitime (61) | 0 | 61 |

- Précision **1,000**, rappel **0,610**, **F1 0,758**.
- Par langue (F1) : ar 0,889 ; fr 0,800 ; en 0,783 ; arabizi **0,500** (rappel 0,333).
- Par format (F1) : `.eml` 0,882 ; texte 0,689.
- Latence : p50 20,9 s, p95 24,1 s, max 39,3 s ; **1 message sur 120 au-dessus de
  30 s** (le premier cas mesuré).
- Statuts dégradés : aucun (120 `ok` en linguistique comme en technique).

| Exigence | Cible | Mesuré | Verdict |
|---|---|---|---|
| FR-D13 | F1 ≥ 0,90 | 0,758 | **non atteinte** |
| NFR-06 | aucun message > 30 s | 1 sur 120 | **non atteinte** |

## Écart et plan

### Causes observées (identifiants et signaux seulement)

1. **Un procédé manque pour atteindre 50** : 17 des 23 faux négatifs ont entre 30 et
   45 points. Une demande forte (identifiants 30 ou paiement 35) est relevée seule,
   sans procédé de pression qui s'y ajoute.
2. **Arabizi** : 10 faux négatifs sur 15 fraudes ; 4 fraudes en arabizi n'ont aucun
   signal linguistique. Le modèle de 7 milliards de paramètres comprend mal l'arabe
   tunisien en lettres latines, malgré la consigne du gabarit v2.
3. **Usurpation peu relevée** : 7 fraudes sur 59 seulement.
4. **Promesse seule** : deux cas d'investissement ne relèvent que `promesse_irrealiste`
   (20 points).
5. **Latence** : le premier cas mesuré prend 39,3 s. Cause probable, non vérifiée : le
   préchauffage charge le modèle mais pas le masqueur ; le premier appel à `mask`
   charge alors la pile spaCy pendant la mesure. Le même effet était visible au
   calibrage (34 à 37 s sur le premier cas). En régime établi, p95 = 24,1 s.

### Pistes pour une v3 (NON implémentées)

- Précharger le masqueur au démarrage du service (cold start).
- Règle « demande forte + un autre signal » : une demande d'identifiants ou de paiement
  accompagnée d'au moins un autre signal franchit le seuil.
- Meilleure prise en charge de l'arabizi : translittération vers l'arabe avant
  l'analyse, ou modèle plus grand.
- Meilleur relevé de l'usurpation (définition, ou signal technique sur l'expéditeur).
- Nouveau jeu de test `fraude_v2`.

**Toute v3 se mesure sur une nouvelle partie de test.** La partie `test` de
`fraude_v1` est désormais vue : ses erreurs ont été analysées, elle ne peut plus
servir de mesure indépendante.

## Conséquences

- **Positives :**
  - verdict traçable point par point, sans texte du modèle ;
  - **aucun faux positif** au calibrage ni au test (précision 1,000) ;
  - aucun texte du message dans les journaux, le verdict ou les rapports ;
  - fonctionne en mode dégradé sans modèle ou sans `safe_inspect`.
- **Négatives :**
  - rappel de 0,61 au test : environ deux fraudes sur cinq passent sous le seuil ;
  - latence proche du budget sur CPU (p50 20,9 s), sans marge pour un gabarit plus
    long ;
  - deux valeurs ajoutées à `FraudSignalName` (note de changement pour C).

## Limites connues

- **Arabizi** : rappel de 0,333 au test.
- **Seuil** : une fraude à un seul procédé fort reste sous 50.
- **Usurpation** peu relevée par le modèle.
- **Marges minces sur les négatifs durs** : au test, un code OTP légitime atteint 45
  points (identifiants + urgence) et neuf messages légitimes (OTP, sécurité du compte,
  RH) sont à 30 points. Une règle plus sensible devra être mesurée sur ces catégories.
- **CPU** : `qwen2.5:7b` sur CPU met environ 21 s par message ; la latence dépend de
  la machine.
- **`ressemble_marque_connue`** ne compare qu'à la liste `OFFICIAL_DOMAINS` de A
  (marques réelles) : une marque fictive ou locale ne le déclenche jamais.
- **Authentification** : seul l'échec *déclaré* par les en-têtes est utilisé
  (`fail`, `softfail`) ; il n'est jamais vérifié.
- **Return-Path** : un Return-Path d'un autre domaine est relevé en interne
  (`return_path_different`) mais **non noté** (0 point). Il est fréquent dans les
  courriels légitimes (services d'envoi). Candidat pour une version future, à
  calibrer sur une nouvelle partie de calibrage.
- **Exposition** : la source des trouvailles est une interface injectable, vide par
  défaut. La fiche persona fournit `SourceExpositionPersona` (B4,
  [ADR-0011](0011-fiche-persona.md)), testée dans `test_persona_stockage.py`
  (`test_persona_source_feeds_fraud_correlation` et les 4 autres tests de la section
  « Source d'exposition pour app.fraud ») ; le branchement réel relève de A ou C.
- **Jeu synthétique** : textes courts et propres, probablement plus faciles que les
  vraies fraudes.
