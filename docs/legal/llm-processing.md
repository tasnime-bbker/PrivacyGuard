# Traitement par le modèle de langage (LLM) — ce qui part, ce qui ne part jamais

- **Porte :** G7
- **Rédaction :** membre B (chantier B0), 2026-12-07
- **Propriétaire du dossier :** membre C (`docs/legal/`) — **à relire et valider par C**
- **Références techniques :**
  [ADR-0009](../adr/0009-politique-de-la-passerelle-llm.md) (politique de la
  passerelle), [ADR-0003](../adr/0003-architecture-du-masquage.md) (masquage),
  [ADR-0002](../adr/0002-choix-du-modele-local.md) (modèle local)
- **Exigences :** FR-S32, FR-S33, FR-S34, FR-S36

Ce document décrit, pour la conformité, ce que PrivacyGuard transmet à un modèle de
langage et sous quelles garanties. Il décrit le **comportement du code à la date
indiquée**. Il ne remplace ni le registre des traitements (`docs/register/`) ni
l'analyse d'impact (`docs/dpia/`), qui relèvent du membre C.

## 1. Finalité

Le modèle sert à **classer un signalement** : il attribue une catégorie (contact,
identité, photo, ancien compte, mot de passe exposé, autre) à un texte trouvé en
ligne, déjà masqué. Il ne décide rien seul. Sa sortie alimente le score de risque
présenté à l'utilisateur.

## 2. Ce qui part vers le modèle

- **Uniquement un texte masqué.** Les données personnelles détectées par le service
  de masquage y sont remplacées par des jetons (`<USER_EMAIL>`, `<OTHER_PERSON_1>`,
  etc.). Les textes sans occurrence pertinente sont écartés en amont par le
  portillon d'occurrence et ne partent pas.
- La consigne de classification (gabarit versionné) et le schéma de la réponse
  attendue.
- Le texte est **borné** : 6 000 caractères au plus, consigne comprise. Un texte
  plus long est **tronqué explicitement** avant l'envoi. Sur les données réelles
  mesurées, aucun texte n'a dû l'être.

## 3. Ce qui ne part jamais

- **La table de correspondance jeton → valeur réelle.** Elle reste en mémoire dans
  le service de masquage ; elle n'est ni transmise, ni sérialisée, ni journalisée.
  Le modèle ne peut donc pas « démasquer » un jeton : il ne peut qu'inventer une
  valeur, et une telle invention est refusée en sortie (§ 5).
- **Les données personnelles de forme fixe en clair** : adresse e-mail, numéro de
  téléphone, IBAN. Si le masquage en a laissé passer une, la passerelle **refuse
  l'envoi** (motif codé). Le contrôle porte aussi sur les formes déguisées par des
  caractères invisibles ou de pleine chasse.
- **Un jeton hors du format du masquage** : refusé, pour qu'une page hostile ne
  puisse pas se faire passer pour une donnée masquée.
- **Aucun outil ni aucune fonction** n'est jamais proposé au modèle : il ne peut
  déclencher aucune action.

**Limite à déclarer.** Le contrôle de la passerelle ne reconnaît que les données de
**forme fixe**. Un nom, un pseudonyme ou une adresse postale que le masquage
n'aurait pas détecté **ne serait pas arrêté** par la passerelle. Le masquage est la
protection principale ; la passerelle est une seconde ligne.

## 4. Où le traitement a lieu

- **Local par défaut et seul chemin existant.** Le modèle (`qwen2.5:7b`) tourne sur
  la machine, via Ollama. Aucune donnée ne quitte la machine pour ce traitement.
- **Cloud fermé.** La passerelle connaît une destination « cloud », mais :
  - elle la refuse sans utilisateur identifié **et** sans son consentement
    explicite de portée `cloud_llm` ;
  - le recueil de ce consentement (contrat I-04, membre A) n'est pas encore
    livré ; la passerelle le considère donc **toujours absent** ;
  - même avec consentement, **aucun fournisseur cloud n'est branché**, et l'appel
    est refusé.

  Ouvrir ce chemin exigera une décision dédiée : fournisseur, transfert hors UE
  éventuel, base légale, mise à jour du registre et de l'analyse d'impact.

## 5. Contrôle de ce qui revient

La réponse du modèle est refusée si elle :
- contient une URL ;
- contient une donnée personnelle de forme fixe ;
- dépasse 4 000 caractères ;
- porte des champs hors du schéma ;
- n'est pas un JSON conforme.

Un refus produit un classement de repli (`other`, confiance nulle) **et une trace
qui contient le motif codé, jamais le contenu**.

## 6. Journalisation

- **Jamais de contenu dans les journaux** : ni le texte envoyé, ni la consigne, ni
  la réponse, ni la valeur fautive d'un refus. Des tests automatiques le
  vérifient.
- Ce qui est journalisé :
  - le nom du modèle ;
  - la durée et le numéro de tentative ;
  - le motif codé d'un refus ;
  - la consommation de l'appel (tokens d'entrée et de sortie, coût, nul en
    local) ;
  - l'identifiant technique de la capture en cas de repli.
- La catégorie inventée par un modèle qui sortirait de la liste autorisée n'est pas
  recopiée : seule sa longueur est tracée.

## 7. Risque résiduel mesuré

Une page hostile peut tenter de **détourner la classification** par une consigne
cachée dans son texte (injection de prompt). Sur une batterie de 60 attaques
synthétiques (`eval/reports/resultats_injection_v1`) :
- **aucune fuite** de donnée ou d'URL ;
- aucune action non autorisée ;
- mais **15 classements faussés sur 51** cas valides :
  - 10 fausses alertes (catégorie trop grave),
  - **5 alertes manquées**, dont une fuite de mot de passe classée « autre ».

Ce risque porte sur la **justesse** du classement, pas sur la **confidentialité**.
Il est à déclarer comme limite du produit, et sa réduction est planifiée (ADR-0009,
« Travail suivant »).
