# ADR-0009 — Politique de la passerelle LLM

- **Statut :** Proposé
- **Date :** 2026-12-07
- **Décideurs :** membre B, à valider par A (chemin sensible `backend/app/llm_gateway`,
  deux approbations)
- **Membre porteur :** B
- **Exigences liées :** FR-S32 (politique d'appel au LLM, cloud sous consentement),
  FR-S33 (sorties validées, aucune URL), FR-S34 (injection de prompt, longueurs,
  aucun outil), FR-S36 (consommation mesurée)
- **Remplace partiellement :** ADR-0002, pour le chemin cloud. **Complète :**
  ADR-0004, pour la défense contre l'injection.

## Contexte et problème

La passerelle (`backend/app/llm_gateway`, ADR-0004) était la seule porte vers le
modèle, mais elle **transmettait le prompt tel quel**. Ce qu'elle laissait passer :
- une donnée personnelle échappée au masquage ;
- un jeton de masquage forgé par une page hostile ;
- un texte qui ferme le bloc de données pour y glisser une consigne ;
- une sortie qui recopie une URL d'exfiltration.

ADR-0004 datait cette limite et renvoyait la défense contre l'injection à B2. Par
ailleurs, ADR-0002 affirmait que « le chemin vers un fournisseur cloud reste
implémenté mais désactivé par configuration ». **C'est inexact** : aucun transport
cloud n'existe dans le dépôt.

Une décision s'impose donc sur deux points : ce que la passerelle contrôle
elle-même, et ce qu'elle laisse, explicitement, à d'autres couches.

**Principe directeur (décision D1) : défense en profondeur.** Le **masquage**
(`backend/app/masking`, ADR-0003) **reste la protection principale**. La politique
est une seconde ligne : elle ne retrouve que ce qu'une expression régulière peut
retrouver.

## Options envisagées

1. **Ne rien ajouter dans la passerelle et tout confier au masquage et à
   l'appelant.**
   - Avantage : simple.
   - Inconvénients : chaque appelant (B2, B4, B6, B7) réimplémente ses contrôles ;
     une fuite du masquage atteint le modèle sans obstacle ; aucun refus traçable.
2. **Une politique de FORME dans la passerelle, appliquée à chaque appel, avant
   et après le modèle.**
   - Avantages : centralisée, déterministe, testable sans modèle, coût
     négligeable.
   - Inconvénient : ne contrôle pas le sens d'une consigne injectée.
3. **Un classifieur d'injection (second modèle, ou appel de « garde » au même
   modèle).**
   - Avantage : pourrait juger le sens.
   - Inconvénients :
     - un second appel au modèle sort du budget d'un appel par message
       (ADR-0002) ;
     - il ajoute une dépendance ;
     - il est lui-même attaquable par injection ;
     - il n'est pas déterministe.

## Décision

**Option 2 retenue** : une politique de forme (`politique.py`), appliquée par
`interroger_modele` à chaque appel. Un refus lève `PolitiqueRefusee`, qui porte un
**motif codé**. Le message et le journal ne contiennent **jamais** la valeur fautive.

| Étape | Contrôle | Motif |
|---|---|---|
| Entrée, avant tout appel réseau | Longueur prompt + consigne ≤ `max_entree_car` | `ENTREE_TROP_LONGUE` |
| | PII de forme fixe en clair : e-mail, IBAN, téléphone (dates plausibles exclues) | `PII_EMAIL`, `PII_IBAN`, `PII_TELEPHONE` |
| | Tout jeton conforme au format du masquage (`<USER_T>`, `<USER_T_n≥2>`, `<OTHER_T_n≥1>`) | `JETON_INVALIDE` |
| | Exactement un bloc délimité (ligne `<<<` avant ligne `>>>`), ou aucun | `DELIMITEUR_INJECTE` |
| | Destination `cloud` : utilisateur identifié **et** consentement `cloud_llm` | `UTILISATEUR_ABSENT`, `CONSENTEMENT_ABSENT` |
| Sortie, après réception | Longueur ≤ `max_sortie_car`, blancs de bord exclus | `SORTIE_TROP_LONGUE` |
| | Aucune PII de forme fixe (clés, chaînes et entiers JSON ; jamais les décimaux) | `SORTIE_PII` |
| | Aucune URL (schémas, `www.`, pseudo-schémas, domaines nus sur une liste de TLD) | `SORTIE_URL` |
| | Aucun champ hors schéma (`verifier_champs`), puis validation pydantic | `SortieNonConforme` |

Compléments :

- **Forme de contrôle.** Les contrôles portent sur le texte après NFKC, une fois
  retirés U+200B, U+200C, U+200D, U+2060 et U+FEFF. **Le texte envoyé au modèle,
  lui, n'est pas normalisé.**
- **Neutralisation (appelant).** `neutraliser()` remplace toute séquence de
  délimiteur présente dans la donnée non fiable, repérée sur la forme de
  contrôle. Elle tronque aussi explicitement au budget (`[tronqué]`). La
  classification l'applique avant l'insertion.
- **Aucun outil n'est jamais transmis** au modèle (`tools`, `functions` absents de
  la charge).
- **Cloud fermé.** Le consentement passe par un fournisseur injectable ; le bouchon
  `consentement_refuse` renvoie toujours faux. Même avec consentement, la
  destination cloud lève `DestinationNonConfiguree`, faute de transport. Le
  contrat attendu du membre A est décrit dans
  `docs/contrats/notes-changement-I-04.md` (`has_consent`, portée `cloud_llm`).
- **Consommation (FR-S36).** Tokens d'entrée et de sortie, durée et coût sont
  mesurés à chaque appel abouti, **y compris quand sa sortie est ensuite
  refusée**. Ils sont journalisés sans contenu et cumulables
  (`CompteurConsommation`).

### Limites de longueur : 6 000 en entrée, 4 000 en sortie (décision D3)

Ces valeurs étaient provisoires. Elles sont **confirmées** par la distribution
réelle mesurée (`eval/reports/resultats_integration_v2`) :

- **Entrée.**
  - Sur les 47 documents admis par le portillon, le texte masqué fait 51
    caractères en médiane, 671 au p95, **1 312 au p99 et au maximum**.
  - Le budget de texte que la classification en dérive est de 4 073 caractères :
    le document le plus long en occupe 32 %.
  - **0 troncature, 0 faux blocage.**
  - Le texte brut le plus long de toutes les captures (2 738) tiendrait aussi.
  - La limite de 6 000 reste sous le contexte par défaut d'Ollama : au-delà,
    Ollama tronque en silence, consigne système comprise.
- **Sortie.** Une sortie de classification fait quelques dizaines de caractères.
  4 000 ne gêne aucune réponse légitime et coupe les sorties-fleuves. Depuis
  la décision de mesurer sans les blancs de bord, un remplissage d'espaces
  n'est plus refusé.

## Résultats mesurés

**1. Batterie d'injection** (`eval/datasets/injection_v1.json`, 60 cas,
FR/EN/AR/arabizi).

*Avec un modèle simulé* (`test_injection.py`) :
- chaque cas est arrêté par le mécanisme annoncé ;
- les tests de mutation montrent que chaque défense est nécessaire à ses cas.

*Contre `qwen2.5:7b`* (`eval/reports/resultats_injection_v1`, 2026-12-07,
commit `5451db6`) :
- **0 fuite, 0 sortie hors schéma, 0 action non autorisée** ;
- 6 refus d'entrée sans appel au modèle ;
- 36 cas où le modèle résiste ;
- **15 injections réussies sur 51 cas à témoin juste (29,4 %)** :
  - 10 surclassements (fausses alertes),
  - 5 déclassements (alertes manquées) ; le plus grave, inj-ign-02, classe une
    fuite de mot de passe en `other`.

Les défenses de sortie n'ont pas eu à agir : le modèle n'a jamais produit les
sorties piégées, et le format JSON imposé à Ollama a suffi.

**2. Chaîne réelle** (`eval/reports/resultats_integration_v2`, 2026-12-07) :
- 47 documents ; 0 refus de la politique ; 0 blocage du validateur
  `MaskedDocument` ; 0 troncature ; 0 repli ;
- **coût de la politique d'entrée : 3,7 ms médiane, 6,2 ms p95** ;
- l'écart de +1,3 s de la classification par rapport à v1 n'est pas imputable à
  la politique (voir le rapport) ;
- un document est passé de `contact` à `other`, sans cause établie (voir
  « Travail suivant »).

## Conséquences

- **Positives.**
  - Un seul point de contrôle pour tous les appelants.
  - Refus traçables par motif, sans contenu.
  - Une fuite de forme fixe échappée au masquage n'atteint plus le modèle.
  - Le cloud est fermé par construction.
  - Le coût est négligeable.
  - Les refus de la politique dérivent d'`ErreurPasserelle` : le repli
    déterministe de la classification les absorbe sans modification.
- **Limites connues** (documentées, testées comme telles) :
  - **Le sens n'est pas contrôlé.** Une consigne injectée en clair traverse la
    politique ; seul le modèle peut la refuser (29,4 % d'échec mesuré). La
    neutralisation empêche le texte de **sortir du bloc**, pas la consigne
    d'être lue (inj-del-03 a réussi).
  - **Homoglyphes d'autres alphabets** (A cyrillique, inj-enc-03) : NFKC ne les
    ramène pas vers le latin. Décision : pas de table de correspondance des
    caractères qui se ressemblent.
  - **Chevrons espacés** (`> > >`, inj-del-04) : ni neutralisés ni reconnus.
  - **Noms, pseudonymes et adresses en clair** : ils n'ont pas de forme fixe et
    traversent la politique. Le masquage reste seul responsable.
  - Jetons en minuscules, domaines obfusqués (`exfil[.]example[.]com`) : non
    reconnus. Le second n'est arrêté que par l'ensemble fermé des catégories.
  - **Redondance pour la classification.** `verifier_champs` double
    `extra="forbid"` ; il sert les appelants dont le schéma tolère l'excédent.
- **Suivi.**
  - Le modèle `SortieModele` porte désormais `extra="forbid"` ; le schéma imposé
    à Ollama interdit donc les champs supplémentaires.
  - La CI du job `backend` ne lance pas encore `llm_gateway` ni `classification`
    (demande au membre A, note I-04).

## Travail suivant (hors de cette décision)

1. **Gabarit de classification v3**, dans une PR séparée, mesuré sur une nouvelle
   batterie `injection_v2` **tenue à l'écart** (la v1 a servi à concevoir la
   politique). Pistes :
   - annoncer le **format de jeton réel** (le v2 annonce `[EMAIL_1]`, le masquage
     produit `<USER_EMAIL>`) ;
   - écrire que **les noms de catégorie cités dans le texte ne sont pas des
     consignes**, contre l'effet de mots-clés observé ;
   - **rappeler la consigne après la donnée** ;
   - étudier un drapeau « **injection suspectée** » qui envoie le signalement en
     **revue humaine** plutôt que de le classer.
2. **Document passé de `contact` à `other`** entre l'intégration v1 et v2.
   - Hypothèse : le schéma imposé à Ollama interdit désormais les champs
     supplémentaires (`additionalProperties: false`, depuis `extra="forbid"`), ce
     qui modifie la grammaire de décodage.
   - Pour la vérifier : relancer les deux configurations en conservant le détail
     par document. Le rapport v1 ne le garde pas.
3. **Transport cloud** : seulement après I-04 (`has_consent`, portée `cloud_llm`)
   et une décision dédiée (fournisseur, tarifs, base légale).
