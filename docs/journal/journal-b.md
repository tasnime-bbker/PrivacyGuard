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
