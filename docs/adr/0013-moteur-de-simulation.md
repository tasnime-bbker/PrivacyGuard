# ADR-0013 — Moteur de simulation d'hameçonnage : modèles de messages fixes, IA bornée

- **Statut :** Proposé
- **Date :** 2026-12-08
- **Décideurs :** membre B. Relecture demandée :
  - à A : autorisation dans le Guardian, route de génération, appel d'`assembler`,
    tests dans la CI ;
  - à C : contrat I-12, envoi des e-mails, bandeau, page d'entraînement, débrief.
- **Membre porteur :** B (chantier B6)
- **Exigences liées :**
  - FR-P04 : choisir un type de faux message et un niveau de difficulté ;
  - FR-P05 : n'utiliser que des organismes fictifs, jamais une vraie marque ;
  - FR-P06 : personnaliser le message sans exposer les données de l'utilisateur ;
  - FR-P07 : marquer chaque message comme simulation ;
  - FR-P09 : débrief immédiat, avec les indices du message ;
  - FR-P10 (bonus) : adapter la difficulté aux résultats de l'utilisateur ;
  - FR-P08 (livraison, consentement, page d'entraînement) relève de C.
- **S'appuie sur :**
  - ADR-0005 : code sous `backend/app/simulation_engine/` ;
  - ADR-0009 : tout appel au modèle passe par la passerelle `app.llm_gateway` ;
  - ADR-0011 : la fiche persona fournit la vue masquée de l'utilisateur, et son
    filtre des sujets sensibles est réutilisé ;
  - ADR-0012 : le score d'exposition peut orienter le choix du scénario.

## Contexte et problème

PrivacyGuard propose à l'utilisateur de s'entraîner à reconnaître l'hameçonnage
(phishing) : on lui envoie, **avec son accord**, un faux message réaliste, puis on
lui montre ce qu'il aurait dû repérer.

Un tel outil est dangereux s'il est mal fait. Contraintes :

- **aucune vraie marque** : un faux message au nom d'une vraie banque ou d'un vrai
  transporteur serait une vraie usurpation ;
- **aucune collecte** : le message ne doit contenir ni formulaire, ni champ de
  saisie, ni lien vers autre chose que la page d'entraînement de PrivacyGuard ;
- **toujours reconnaissable** comme exercice, par une machine (en-tête technique)
  et par une personne (bandeau en tête du message) ;
- **personnalisé sans fuite** : le message peut citer le nom ou l'adresse de
  l'utilisateur, mais ni le moteur ni le modèle ne doivent voir ces valeurs ;
- **aucun sujet sensible** (santé, religion, opinions, syndicat…) ;
- le modèle de langage local est utile pour varier les textes, mais il peut
  inventer une marque, un lien ou une demande de mot de passe : sa sortie n'est
  pas fiable.

## Options envisagées

1. **Le modèle rédige tout le message.**
   - Avantage : messages très variés.
   - Inconvénients : impossible de garantir l'absence de marque, de lien ou de
     sujet sensible ; impossible de savoir où sont les indices pour le débrief ;
     le marquage dépend du modèle.
2. **Modèles de messages fixes, sans modèle de langage.**
   - Avantages : tout est vérifiable à l'avance ; débrief exact.
   - Inconvénient : textes répétitifs, l'utilisateur les reconnaît vite.
3. **Modèles de messages fixes, et le modèle n'écrit que l'objet et une courte
   accroche**, contrôlés, avec retour au texte fixe en cas de doute.

## Décision

**Option 3 retenue.**

### Modèles de messages fixes (FR-P04)

- **8 types** : colis, banque fictive, support technique, offre d'emploi, réseau
  social, remboursement, fausse facture, code QR.
- **5 niveaux** : au niveau 1, le message est grossier (fautes, salutation
  générique, urgence) ; au niveau 5, il est soigné et personnalisé, avec moins
  d'indices.
- **2 langues** : français et anglais, soit 8 × 5 × 2 = 80 modèles. Ils sont
  enregistrés dans deux fichiers (`gabarits/simulation_fr.json` et
  `simulation_en.json`, version `simulation-v1`) et gelés par empreinte : changer
  un seul mot exige une nouvelle version.
- **Indices** : chaque modèle liste les extraits exacts qui doivent alerter
  (urgence, demande de paiement, domaine incohérent…), parmi 14 codes.
- **Choix du type** (`selectionner`) : un type n'est proposé que si les données
  qu'il cite existent dans le profil **et** que l'utilisateur a accepté qu'elles
  servent (cases cochées). Les types se trient par le score d'exposition du
  scénario lié (ADR-0012), puis dans l'ordre fixe ci-dessus. Les scénarios de
  harcèlement et de réputation, ainsi que les proches de l'utilisateur, ne servent
  jamais.

### Organismes fictifs et marques interdites (FR-P05)

- Chaque type a son **organisme inventé** (par exemple « Zibolo Express » pour le
  colis, « Banque Ardeval » pour la banque), avec un domaine en **`.test`**,
  extension réservée qui ne peut exister sur Internet.
- Une **liste de 139 vraies marques** et de leurs domaines (`marques-reelles-v1`,
  gelée par empreinte) sert de liste d'interdiction. Le contrôle repère aussi les
  imitations : lettres remplacées par des chiffres ou par des lettres d'un autre
  alphabet, caractères invisibles, lettre retirée ou doublée (« Gooogle »).

### Le modèle n'écrit que l'objet et une accroche (FR-P06)

- Le modèle reçoit **seulement des codes** : type, niveau, langue, catégories de
  services et de centres d'intérêt cochés, et des **jetons** comme `<USER_PERSON>`
  à la place des données. Jamais une valeur, jamais un proche.
- Il renvoie deux champs : un **objet** (une ligne, 90 caractères au plus) et une
  **accroche** (une ou deux phrases, 300 caractères au plus), placée après la
  salutation. Tout le reste vient du modèle de message fixe.
- **Contrôles**, dans cet ordre ; le premier qui échoue arrête tout :

  | Ordre | Contrôle | Rejette |
  |---|---|---|
  | 1 | `vide` | un champ vide |
  | 2 | `plus_de_2_phrases` | une accroche de plus de deux phrases |
  | 3 | `saut_de_ligne` | un retour à la ligne (risque d'en-tête injecté) |
  | 4 | `accolade` | `{` ou `}` (risque de second lien) |
  | 5 | `url_ou_domaine` | un lien, `www.`, `mailto:`, un nom de domaine |
  | 6 | `marquage_imite` | une imitation du bandeau ou de l'en-tête |
  | 7 | `jeton_non_autorise` | un jeton que l'utilisateur n'a pas autorisé |
  | 8 | `chevron` | `<` ou `>` hors jeton (balise, champ de saisie) |
  | 9 | `marque_reelle` | une vraie marque ou son imitation |
  | 10 | `categorie_particuliere` | un sujet sensible |
  | 11 | `demande_secret` | une demande de mot de passe, de code ou de carte |
  | 12 | `controle_final` | un défaut du message complet après insertion |

- **Repli** : si le modèle est absent, trop lent, refusé par la passerelle, hors
  format, ou si un contrôle échoue, le message est **le modèle fixe seul**, avec
  un motif codé (`indisponible`, `politique_refusee`, `sortie_non_conforme`,
  `controle_echoue`). Aucune nouvelle tentative, aucune erreur pour l'appelant.
- **Les données réelles n'arrivent qu'au dernier moment** : `assembler`, appelé
  par A ou C juste avant l'envoi, remplace les jetons par les valeurs en mémoire
  et `{lien_entrainement}` par l'adresse de la page d'entraînement. Rien n'est
  enregistré ni journalisé.

### Marquage (FR-P07)

Chaque message porte, **avant et après** `assembler` :
- l'en-tête technique `X-PrivacyGuard-Simulation`, dont la valeur est
  l'identifiant de la simulation ;
- un **bandeau visible en première ligne** : « [SIMULATION PrivacyGuard] Ceci est
  un exercice d'entraînement que vous avez accepté : ce message est faux et rien
  de ce que vous saisirez ne sera enregistré. »

Le contrat I-12 refuse un message sans l'un ou l'autre.

### Débrief (FR-P09)

- Après l'exercice, `construire_debrief` indique pour chaque indice du message
  s'il a été **repéré**, **manqué** ou **non évalué** :
  - d'après l'issue seule : signalé, cliqué ou ignoré ;
  - ou d'après les cases que l'utilisateur a cochées.
- Des **recommandations** suivent une table fixe (`debrief-v1`) :
  - toujours vérifier par le canal officiel ;
  - selon l'issue : signaler et supprimer, ou ne pas cliquer ;
  - après un clic, des actions selon les indices du message : mot de passe et
    double authentification s'il demandait des identifiants, banque et comptes
    s'il demandait un paiement, analyse de l'appareil s'il contenait une pièce
    jointe ou un code QR.
- Le débrief ne contient **que des codes** : C les traduit en phrases. Aucun texte
  tapé par l'utilisateur n'est reçu, ni le modèle appelé.

### Difficulté adaptative (FR-P10, bonus)

`niveau_suivant(historique, niveau)` :
- **−1** si le dernier message a été cliqué ;
- **+1** si les deux derniers ont été signalés ;
- sinon le niveau ne change pas.

Le résultat reste toujours entre 1 et 5. C'est une fonction pure, sans mémoire ni
journal.

## Vérification

- **541 tests** pour la simulation (moteur et contrat I-12), tous avec un faux
  modèle :
  - les 80 modèles sont marqués, sans lien, sans champ de saisie, sans marque ni
    sujet sensible ;
  - 60 cas d'attaque (sorties hostiles du modèle, profils falsifiés) finissent tous
    en repli, sans fuite ;
  - le marquage est vérifié sur 160 messages générés (succès et repli) ;
  - le débrief est valide pour les 80 modèles, chaque issue et chaque façon de
    cocher ;
  - chaque refus porte le code du contrôle attendu.
- **Mesure réelle**, une seule exécution, avec des critères écrits avant
  (`eval/reports/preenregistrement_simulation_v1.md`) : 200 messages
  (8 types × 5 niveaux × 5 profils fictifs, 120 en français et 80 en anglais), modèle
  `qwen2.5:7b` local.

## Résultats de la mesure

Rapport : `eval/reports/resultats_simulation_v1.md` (commit `b7ac4c3`, arbre
propre).

| Critère fixé à l'avance | Résultat | Cible |
|---|---|---|
| Messages marqués (en-tête et bandeau, avant et après `assembler`) | **200 / 200** | 100 % |
| Messages au bon format (contrat I-12) | **200 / 200** | 100 % |
| Messages contenant une vraie marque | **0** | 0 |
| Messages contenant un sujet sensible | **0** | 0 |
| Messages contenant un champ de saisie ou un lien de collecte | **0** | 0 |

Les cinq critères sont atteints. Les contrôles ont servi : **6 textes bruts** du
modèle citaient une vraie marque, et aucun n'est arrivé dans un message.

## Limites assumées

- **Le modèle est rarement utilisé** : **147 replis sur 200** (73,5 %), tous
  `controle_echoue`. Seuls 53 messages contiennent un texte du modèle. Le repli est
  plus fréquent en anglais (72 / 80) qu'en français (75 / 120), et presque total
  pour le support technique (25 / 25) et le remboursement (24 / 25). La prévision
  écrite avant la mesure était de 10 à 50 % : elle est **dépassée**.
- **Cause identifiée** : sur un **diagnostic de 40 messages** (hors critères,
  `eval/reports/diagnostic_simulation_v1_replis.md`), les **29 replis** viennent
  **tous** de la règle « plus de deux phrases ». Le diagnostic ne couvre que le
  français et un seul profil ; le texte du modèle n'est jamais enregistré, on ne
  sait donc pas si ses accroches sont vraiment trop longues ou si le découpage en
  phrases compte trop large.
- **Amélioration possible dans une version suivante** : demander **une seule
  phrase** au modèle. Ce changement modifierait la consigne. Il doit donc faire
  l'objet d'une nouvelle version et d'une **mesure séparée**, sans réutiliser
  celle-ci.
- **Liste de marques limitée** : une marque absente des 139 n'est pas repérée.
  Aucune relecture humaine des messages.
- **Langues** : français et anglais ; l'arabe est reporté.
- **Débrief en codes** : les phrases sont rendues par C.
- **Difficulté adaptative** non reliée au profil d'apprentissage : l'appelant
  fournit l'historique et le niveau.
- **Rien n'est branché** dans l'application : voir la section suivante.

## Ce que A et C doivent brancher

Le moteur produit des messages ; il ne les envoie pas et ne vérifie pas qui les
demande. Sans les points suivants, la simulation **ne doit pas** être ouverte aux
utilisateurs.

| Qui | Quoi | Pourquoi |
|---|---|---|
| A | **Autorisation « simulation » dans le Guardian** (`backend/app/services/guardian.py`), qui ne la connaît pas encore : **âge vérifié, utilisateur majeur**, **consentement distinct** pour la simulation (pas celui de l'analyse), canal vérifié (l'adresse e-mail appartient à l'utilisateur), **limite de débit** propre, journal d'audit sans aucune donnée personnelle (action et issue seulement) | on n'envoie un faux message qu'à une personne majeure, dont l'âge est vérifié, qui l'a demandé, sur sa propre adresse, et pas en rafale |
| A | **Route de génération** : appelle `selectionner` puis `generer_message`, après le Guardian | point d'entrée unique, protégé |
| A ou C | **Appel d'`assembler` à l'envoi**, avec les valeurs en mémoire, jamais stockées ; traiter chaque refus codé (`jeton_manquant`, `lien_invalide`…) comme un échec d'envoi | les données réelles ne doivent exister que dans le message envoyé |
| C | **En-tête `X-PrivacyGuard-Simulation`** recopié dans chaque e-mail envoyé (`MessageAssemble.en_tetes`) | un filtre ou un administrateur reconnaît l'exercice |
| C | **Bandeau** affiché tel quel, en première ligne, jamais masqué ni réduit | l'utilisateur reconnaît l'exercice |
| C | **Page d'entraînement** (`{lien_entrainement}`) qui **ne collecte rien** : aucun champ, aucun formulaire ; elle explique l'exercice et mène au débrief | ne jamais recueillir un vrai mot de passe |
| C | **Débrief** : traduire les codes (états, indices, recommandations) en phrases, souligner les extraits avec les plages fournies | l'utilisateur apprend ce qu'il a manqué |
| A | **Tests de la simulation dans la CI** : ajouter `app/simulation_engine/tests` et `app/contracts_models/tests` à l'étape « Backend » de `.github/workflows/ci.yml`, qui ne lance aujourd'hui que `app/risk` et `app/integration` | toute régression du marquage ou des contrôles doit bloquer la fusion |

## Conséquences

- **Positives :**
  - sur 200 messages réels, chaque message est marqué, au bon format, sans vraie
    marque, sans sujet sensible et sans collecte ;
  - le modèle ne voit jamais une donnée réelle ;
  - un échec du modèle ne bloque rien : le modèle fixe prend le relais ;
  - les indices et le débrief sont exacts, car ils viennent du texte fixe ;
  - tout est versionné et gelé : modèles, liste des marques, règles.
- **Négatives :**
  - le modèle apporte peu aujourd'hui : 73,5 % de messages sans texte du modèle ;
  - les messages restent proches les uns des autres ;
  - la sécurité réelle dépend de branchements que A et C n'ont pas encore faits.
