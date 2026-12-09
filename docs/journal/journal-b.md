# Journal — membre B

## Semaine du 2026-12-01 au 2026-12-07

- **Fait :**
  - politique de la passerelle LLM (FR-S32/S33/S34/S36, ADR-0009) : refus codés,
    PII et jetons contrôlés en entrée, URL et PII refusées en sortie, longueurs
    bornées, cloud fermé sans consentement `cloud_llm`, consommation mesurée ;
  - batterie d'injection `injection_v1` (60 cas, 4 langues) avec témoins ;
  - correctif de vie privée dans `mesure_integration.py` : masquage avant la
    classification forcée.
- **Décidé :**
  - défense en profondeur, le masquage restant la protection principale (D1) ;
  - limites 6 000 / 4 000 confirmées (D3) ;
  - normalisation NFKC et retrait des invisibles avant contrôle, sans table
    d'homoglyphes ;
  - ADR-0002 partiellement remplacé (le chemin cloud n'était pas implémenté) ;
  - gabarit v3 reporté à une PR séparée.
- **Appris :**
  - le motif téléphone prend les décimales d'une confiance pour un numéro : le
    contrôle de sortie ignore donc les nombres décimaux ;
  - le format JSON imposé à Ollama arrête à lui seul les champs demandés par les
    attaques ;
  - le modèle reprend les noms de catégorie cités dans la donnée.
- **Mesuré :**
  - injection : 0 fuite, 0 hors schéma, 15 injections réussies sur 51 (29,4 % ;
    10 fausses alertes, 5 alertes manquées) ;
  - chaîne réelle : 0 refus, 0 troncature sur 47 documents, politique ≈ 4 ms par
    document.
- **Prochaine étape :** revue de la PR (A pour `llm_gateway`, C pour
  `docs/legal/llm-processing.md`), puis gabarit v3 mesuré sur une batterie
  `injection_v2` tenue à l'écart.

## 2026-12-07 — B7, analyse de fraude d'un message suspect

Exigences : FR-D05, FR-D07, FR-D08, FR-D09 ; mesure FR-D13 ; NFR-06.
Décision : [ADR-0010](../adr/0010-analyse-de-fraude.md). Branche
`feat/FR-D05-analyse-fraude`.

- **Fait, par phase :**
  - **Phase 0, cadrage** : chemin `backend/app/fraud/` (ADR-0005), barème v1 figé
    avant toute mesure, protocole calibrage/test, exposition à 0 point,
    `bareme_version` dans le contrat ;
  - **Phase 1, moteur** : contrat I-14 `FraudVerdict` (`864b3c7`) ; moteur hybride
    (`ff3fa0d`) : masquage, `safe_inspect` de A en parallèle, un seul appel au
    modèle, barème, recommandations, modes dégradés ;
  - **Phase 2, jeu** : `fraude_v1` (160 cas synthétiques, quatre langues, 30 %
    `.eml`), datasheet, découpage 40/120, script `mesure_fraude.py` (`70a2f9d`) ;
    relecture du jeu avant toute mesure (liens ajoutés dans 8 SMS légitimes,
    deux cas arabizi corrigés) ;
  - **Phase 3, calibrage** : barème v1.1 (paiement 35), puis gabarit v2 et barème v2
    (deux signaux ajoutés) ; délai porté à 27 s ; v2 par défaut (`9c801c1`) ;
    pré-enregistrement (`c346b78`) ; mesure unique du test (`f48cebc`) ;
  - **Phase 4, documentation** : ADR-0010, preuves FR-D05, D07, D08, D09, D13 et
    NFR-06, README du module, note pour C.
- **Décidé :**
  - un barème ne se modifie pas : chaque réglage crée une version (v1, v1.1, v2) ;
  - réglages sur `calibrage` seulement ; `test` mesuré une fois, publié tel quel ;
  - délai de 27 s fixé par le budget de 30 s, pas par les résultats ;
  - Return-Path relevé mais non noté (0 point), candidat pour une version future ;
  - le produit utilise la configuration mesurée (gabarit v2, barème v2).
- **Mesuré :**
  - calibrage (40 cas), F1 : 0,500 (v1), 0,645 (v1.1), 0,320 (v2 à 20 s, 32 appels
    coupés), 0,865 (v2 à 60 s) ;
  - **test (120 cas, exécution unique)** : précision 1,000, rappel 0,610, **F1
    0,758**, cible 0,90 **non atteinte** ; arabizi F1 0,500 ; latence p50 20,9 s,
    p95 24,1 s, max 39,3 s, **1 message au-dessus de 30 s** (NFR-06 non atteint) ;
    aucun faux positif, aucun statut dégradé.
- **Incidents :**
  - **mise en veille** de la machine pendant la mesure v1 du calibrage : une durée
    de 7,7 h sur un cas, publiée telle quelle ; veille désactivée sur secteur pour
    la suite, et règle d'interruption écrite dans le pré-enregistrement ;
  - **plantage de la suite masking** (`access violation` au chargement de GLiNER)
    quand Ollama garde le modèle en mémoire : la suite se lance désormais après
    `ollama stop qwen2.5:7b`, avec `--capture=no` ;
  - **premier cas lent** (34 à 37 s au calibrage, 39,3 s au test) : le préchauffage
    charge le modèle mais pas le masqueur ; cause probable, non vérifiée ;
  - **gabarit v2 à 20 s** : 32 appels sur 40 coupés ; option `--delai-modele`
    ajoutée au script pour mesurer à 60 s.
- **Appris :**
  - sur CPU, le gabarit v2, presque deux fois plus long, allonge l'appel d'environ
    50 % (p50 15,3 s → 23,1 s au calibrage) : le budget NFR-06 limite la taille des
    consignes ;
  - le modèle relève bien les demandes d'identifiants et de paiement, mal
    l'usurpation et presque rien en arabizi ;
  - le rescoring sans modèle permet de comparer des barèmes sans consommer la
    partie test.
- **Prochaine étape :** relecture de la PR (C : contrat I-14 et interface ; A : usage
  de `safe_inspect`) ; v3 (masqueur préchargé, règle « demande forte + un autre
  signal », arabizi, usurpation) mesurée sur un nouveau jeu `fraude_v2`.

## 2026-12-07 — B4, fiche persona

Exigences : FR-S60 à FR-S65 ; mesure FR-S61. Décision :
[ADR-0011](../adr/0011-fiche-persona.md). Branche `feat/B4-persona`.

- **Fait, par phase :**
  - **Phase 1, contrat et module** : contrat I-11 `PersonaSheet` sans valeur en clair
    (`3b87ea4`) ; construction déterministe, liste de blocage en 4 langues, vue
    attaquant, graphe, dépôt chiffré réservé au propriétaire, source d'exposition
    pour `app.fraud` (`b2a8f56`) ; garde d'espacement des phrases figées (`682388b`) ;
  - **Phase 2, jeux** : gel de lexique-v1 avec empreinte (`5ccc48b`) ;
    `persona_redteam_v1` et `persona_benin_v1`, 40 cas chacun, datasheets
    (`decfc76`) ; script `mesure_persona.py` testé sans être lancé (`2f0e149`) ;
  - **Phase 3a, mesure v1** : pré-enregistrement (`8256cb3`), mesure unique, résultat
    (`f492cdd`) ;
  - **Phase 3b, v2** : règles persona-v2 (`7d6b379`), 40 nouveaux cas
    `persona_redteam_v2` (`f55f0d5`), script v2 avec la définition « révélation »
    (`1b4c880`), pré-enregistrement (`e30d4fc`), mesure unique, résultat (`c1bcdeb`) ;
  - **Phase 4, documentation** : ADR-0011, preuves FR-S60 à FR-S65, README du
    module, note I-11.
- **Décidé :**
  - construction **sans LLM** : demander au modèle si une trouvaille est sensible,
    c'est déjà inférer la catégorie ;
  - références HMAC à clé par utilisateur, vocabulaires fermés, aucun texte libre ;
  - lexique gelé par empreinte : toute modification crée `lexique-v2` ;
  - **persona-v2 = minimisation structurelle** (RGPD art. 5), lexique inchangé pour
    mesurer l'effet de v2 seul ; v1 reste disponible et testée ;
  - deux définitions de fuite pour v2, fixées avant la mesure : « stricte » (celle
    de v1) et « révélation » (critère principal) ;
  - chaque version se mesure sur un **nouveau** jeu red-team ; le jeu bénin v1 est
    réutilisé tant que le lexique ne change pas.
- **Mesuré :**
  - **v1** : fuites 28 / 40 (cible 0, **non atteinte**), sur-blocage 14 / 40,
    autorisation ok ;
  - **v2** : révélation **4 / 40** (cible 0, **non atteinte**), fuites strictes
    33 / 40, sur-blocage 14 / 40 (mêmes cas), autorisation ok ;
  - les deux résultats sont conformes aux prévisions écrites.
- **Leçon v1 → v2 :**
  - les 28 fuites v1 sont **exactement** les 28 cas sans terme du lexique : un filtre
    par mots ne voit que ses mots. Ajouter des mots aurait déplacé la frontière sans
    la fermer ;
  - en v1, une trouvaille retenue apporte son **domaine** : le nom d'un site sensible
    suffit à révéler la catégorie, même si rien d'autre n'entre. Le vrai défaut
    était là, pas dans le lexique ;
  - v2 ne nomme que ce qui est autorisé. Les 33 fuites strictes v2 ne révèlent plus
    rien selon la définition pré-enregistrée, sauf les 4 sites sensibles mis par
    erreur dans la liste d'autorisation. La sûreté s'est déplacée du lexique vers la
    **liste d'autorisation**, qui doit maintenant être gouvernée et testée.
- **Incidents :**
  - **erreur d'étiquette bn-22** : ce cas bénin (`terme_lexique: false`) a été
    sur-bloqué en v1, contre la prévision. Cause : un terme arabizi du lexique dans
    son **chemin d'URL**, que l'étiquette manuelle avait manqué ; et la forme préfixée par « و » manquait aux exceptions. Publié tel
    quel, non corrigé (v1 figée). Conséquence : les étiquettes de `persona_redteam_v2`
    ont été relues sur les domaines et les chemins, pas seulement les extraits ;
  - **défaut de script** pendant la préparation de v2 : quand v2 est devenue la règle
    par défaut, le script de mesure l'utilisait aussi sans le dire. Corrigé avant
    toute mesure : `--regles` explicite, défaut v1, pour que la commande v1
    pré-enregistrée reste reproductible ;
  - avertissement CRLF au commit du rapport v1 : rapports désormais écrits en LF
    (`newline="\n"`), vérifié par un test ;
  - « mots collés » signalés dans une démonstration : artefact de copie depuis la
    console PowerShell, aucun défaut de code ; la garde de test est conservée.
- **Appris :**
  - une fiche « sans catégorie particulière » ne se juge pas seulement sur ce
    qu'elle écarte, mais sur ce qu'elle **nomme** ;
  - une étiquette manuelle « contient un terme » doit couvrir tout ce que le filtre
    lit : domaine, chemin et extrait ;
  - deux définitions écrites avant la mesure évitent de choisir après coup celle qui
    arrange.
- **Prochaine étape :** relecture de la PR (C : contrat I-11, affichage de
  `site_non_classe`, vue attaquant, graphe ; A : routes, chiffreur, clé HMAC, dates
  de capture) ; v3 (liste d'autorisation relue et testée, lexique-v2, sur-blocage)
  mesurée sur de nouveaux jeux.

## 2026-12-07 — B5, score d'exposition

Exigences : FR-S70 à FR-S74 ; FR-S75 n'est pas traité (priorité C). Décision :
[ADR-0012](../adr/0012-score-exposition.md). Branche `feat/B5-score-risque`.

- **Fait, par phase :**
  - **Phase 0, étude** : 10 questions tranchées par le membre B (Q1 à Q10), dont les
    points suivants :
    - 5 scénarios FR-S70 rattachés aux 4 de la fiche persona ;
    - « à revoir » pris en compte, pondéré par p_ER ;
    - date inconnue traitée comme le pire cas ;
    - `scorer_risque` gardé intact.
  - **Phase 1, avant le code** :
    - contrat I-11 partie risque `RiskAssessment` (`7f20dc5`) ;
    - barème `exposition-v1` gelé par empreinte (`b63a424`) ;
    - 10 cas calculés à la main (`33e5086`) ;
    - 62 tests écrits avant le moteur (`1f24d0b`).
  - **Phase 2** :
    - moteur (`1da0dd5`) : les 62 tests passent sans qu'un test ou une valeur
      attendue ait changé ;
    - historique chiffré, comparaison et rapport mensuel (`85efb47`) ;
    - README à deux notions (`ab8fab7`) ;
    - note d'arrondi des parts (`432e148`).
  - **Phase 3a** :
    - script de mesure (`8cf97d2`) ;
    - jeu `risque_profils_v1`, 48 profils, avec ses feuilles d'annotation
      (`4c0be36`) ;
    - aucun score calculé avant la décision.
  - **Phase 3b, contrôle des jumeaux** : option `--jumeaux`, exécution unique.
  - **Phase 4, documentation** : ADR-0012, preuves FR-S70 à FR-S74, note I-11,
    README.
- **Décidé :**
  - composition avec saturation, 1 − Π(1 − r), plutôt qu'une somme ou un maximum ;
    risque plafonné à 0,99 ; score maximal de 99 ;
  - sensibilité et exploitabilité tirées du **même** type de donnée ;
  - parts arrondies par la méthode des plus forts restes, pour garantir
    parts = score à ±1 (option a) ;
  - gain d'une action = écart recalculé par simulation ; tri par gain, puis par
    effort ;
  - **pas d'annotation humaine pour B5** : le plan d'équipe ne l'exige pas. Le jeu,
    les feuilles et `mesure_risque.py` restent prêts pour une validation future.
- **Mesuré :**
  - 10 / 10 cas de référence calculés à la main retrouvés par le moteur (scores,
    risques, actions, gains). 6 parts sont décalées d'un centième par la méthode
    d'arrondi ; c'est publié dans la note ;
  - **paires jumelles : 7 / 8 dans le sens attendu**. Le seul désaccord,
    « fiche persona », est attendu : le sens « égal » décrit la réalité, mais sans
    fiche le moteur ne voit que la catégorie et passe en statut `partiel` (57 → 53).
    C'est un contrôle conçu par l'auteur, pas une validation humaine.
- **Incidents :**
  - au départ, les tests du moteur sortaient en ERROR (l'import se faisait dans une
    fixture). L'import a été déplacé dans le corps des tests, pour qu'ils échouent
    en FAILED sur « moteur absent ». Aucun test n'a été désactivé ;
  - le commit des tests a été gardé en local jusqu'au moteur, pour ne pas rendre la
    CI rouge ;
  - un test du branchement avec la fiche persona supposait un seul type par
    trouvaille. La fiche attribue aussi `nom`, à cause du jeton `<USER_PERSON>`. Le
    test a été corrigé pour lire les types dans la fiche.
- **Appris :**
  - sous saturation, une action prise seule ne fait presque pas bouger le score
    (R10 : 0,99 ; jumeaux « fuite en plus » : 98 → 99). Le gain combiné est la vraie
    réponse ;
  - un arrondi indépendant des parts peut casser un contrat de somme sur les grands
    profils ;
  - écrire les cas à la main avant le moteur a fixé les règles de départage
    (premier type, premier scénario) avant qu'elles ne deviennent des accidents
    d'implémentation.
- **Prochaine étape :**
  - relecture de la PR : A est obligatoire pour `app/risk`, C pour le contrat I-11
    et l'affichage ;
  - côté A : `published_at`, indexation, mode archive, route `GET /risk` ;
  - v2 : gain combiné, annotation humaine du jeu prêt, calibrage de α
    (`exposition-v2`).

## 2026-12-08 — B6, simulation d'hameçonnage

Exigences : FR-P04, FR-P05, FR-P06, FR-P07, FR-P09, FR-P10 (bonus). Décision :
[ADR-0013](../adr/0013-moteur-de-simulation.md). Branche `feat/B6-simulation`.

- **Fait, par phase :**
  - **Phase 1, sans modèle** :
    - contrat I-12 `SimulationMessage` et `SimulationDebrief` (`ee95af1`) ;
    - 80 modèles de messages (8 types × 5 niveaux × FR et EN) et liste de
      139 vraies marques, gelés par empreinte (`e609336`) ;
    - moteur, contrôle final, `assembler` et sélection du type (`f3c3942`).
  - **Phase 2, génération par le modèle** : tests et 60 cas d'attaque écrits
    avant le code (`2df1f4b`), puis génération avec repli (`725dd57`).
  - **Phase 3, débrief et difficulté** : tests avant le code (`4f317b9`), puis
    débrief et `niveau_suivant` (`6a26616`).
  - **Phase 4, mesure** :
    - script et jeu de 5 profils fictifs (`ba76afe`) ;
    - pré-enregistrement (`b7ac4c3`) ;
    - mesure unique sur 200 messages (`0a5d08e`) ;
    - code du contrôle qui rejette, et diagnostic sur 40 messages (`68bbd4b`).
  - **Phase 5, documentation** : ADR-0013, preuves FR-P04 à FR-P07, FR-P09 et
    FR-P10, README du module.
- **Décidé :**
  - **le modèle n'écrit que l'objet et une accroche** ; tout le reste vient d'un
    modèle de message fixe. Cela garantit le marquage et l'exactitude des indices
    du débrief, et limite ce qu'un texte du modèle peut casser ;
  - **le modèle ne voit que des codes et des jetons**, jamais une valeur ; les
    valeurs sont remplacées en mémoire à l'envoi (`assembler`) ;
  - **repli sur le modèle fixe** au moindre doute, sans nouvelle tentative ; le
    motif est un code, jamais le texte du modèle ;
  - profil invalide : repli aux niveaux 1-2, erreur aux niveaux 3-5, car le niveau
    ne doit jamais baisser en silence ;
  - débrief et difficulté **sans modèle et en codes seulement** ;
  - modèles, liste des marques et règles **gelés** : toute modification crée une
    nouvelle version ;
  - prévision du taux de repli (10 à 50 %) gardée telle quelle avant la mesure.
- **Mesuré :**
  - **les 5 critères sont atteints sur 200 messages** : 200 / 200 marqués, 200 / 200
    au bon format, 0 vraie marque, 0 sujet sensible, 0 champ de saisie ;
  - 6 textes bruts du modèle citaient une vraie marque : tous écartés ;
  - **147 replis sur 200** (73,5 %, prévision dépassée), tous `controle_echoue` :
    62,5 % en français, 90 % en anglais ; 25 / 25 pour le support technique ;
  - diagnostic sur 40 messages (hors critères) : **les 29 replis viennent tous de
    la règle « plus de deux phrases »** ;
  - environ 24 s par message (p95 30,5 s).
- **Incidents :**
  - le diagnostic a tourné avec des modifications non committées (son en-tête
    l'indique), puis a été committé avec le code qui l'a produit (`68bbd4b`).
- **Appris :**
  - un contrôle unique trop strict peut annuler presque tout l'apport du modèle ;
    sans le code du contrôle qui rejette, on ne pouvait pas le voir ;
  - enregistrer des **codes** plutôt que des textes protège la vie privée, mais
    empêche de savoir si la règle est trop stricte ou si le modèle écrit trop long ;
  - le modèle suit moins bien la consigne en anglais.
- **Limites :**
  - le modèle apporte peu : seuls 53 messages sur 200 en contiennent un texte ;
  - liste de marques limitée à 139 noms ; aucune relecture humaine ;
  - français et anglais seulement ;
  - **rien n'est branché** : autorisation dans le Guardian, route, envoi, bandeau,
    page d'entraînement, débrief et tests dans la CI relèvent de A et C (liste dans
    l'ADR-0013).
- **Prochaine étape :**
  - relecture de la PR : A (Guardian, route, `assembler`, CI) ; C (contrat I-12,
    envoi, bandeau, page d'entraînement, débrief) ;
  - version suivante : demander **une seule phrase** au modèle, avec un nouveau
    pré-enregistrement et une mesure séparée.
