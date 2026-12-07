# ADR-0002 — Choix du modèle de langage local

- **Statut :** Proposé — **partiellement remplacé par [ADR-0009](0009-politique-de-la-passerelle-llm.md)** pour le chemin cloud (voir la note du 2026-12-07 en fin de document)
- **Date :** 2026-12-03
- **Décideurs :** membre B, à valider par A et C
- **Membre porteur :** B
- **Exigences liées :** FR-S32 (politique de choix du LLM), FR-S33 (sorties JSON validées par schéma), NFR-06 (performance), NFR-15 (coût)

## Contexte et problème

Le principe P4 du cahier des charges impose qu'un modèle de langage ne reçoive jamais de données personnelles réelles lorsque c'est évitable, et qu'un modèle local soit utilisé par défaut pour les traitements qui nécessitent des données brutes. Le choix du modèle local conditionne donc l'ensemble du pipeline d'analyse : la qualité de la classification des trouvailles, le temps de réponse perçu par l'utilisateur, et la charge que la passerelle LLM (chantier B0) devra assumer pour rattraper les sorties mal formées.

Deux exigences s'opposent. Le modèle doit être assez capable pour classer correctement une trouvalle en français, en arabe et en anglais, et assez léger pour tourner sur le matériel dont dispose l'équipe, sans GPU exploitable.

Il fallait donc mesurer plutôt que supposer.

## Options envisagées

1. **Qwen2.5 3B (quantifié)** — 1,9 Go. Déjà présent sur la machine de développement, issu d'un projet antérieur. Hypothèse de départ : trop petit pour un raisonnement fiable.
2. **Qwen2.5 7B (quantifié)** — 4,7 Go. Candidat principal du plan d'exécution.
3. **Llama 3.1 8B (quantifié)** — 4,9 Go. Second candidat du plan d'exécution. **Non testé** : l'espace disque disponible sur la machine de développement (9,3 Go libres au moment de la mesure) ne permettait pas d'héberger simultanément les trois modèles. Voir la section Limites.

## Protocole de mesure

Un harnais reproductible (`eval/metrics/bench_models.py`) soumet à chaque modèle 20 extraits de pages web synthétiques — 7 en français, 7 en arabe, 6 en anglais — avec une tâche représentative du projet : classer la trouvaille en renvoyant uniquement un objet JSON conforme à un schéma strict (`category`, `severity`, `reason`).

Quatre grandeurs sont mesurées : la latence par requête, le taux de réponses qui sont du JSON valide dès la première tentative, le taux de réponses conformes au schéma attendu, et l'exactitude de la catégorie par rapport à une vérité terrain annotée.

Le premier appel à chaque modèle est un échauffement non compté, car il inclut le chargement en mémoire. Température fixée à 0 et graine fixe, pour que la mesure soit reproductible. Le mode JSON imposé d'Ollama est volontairement désactivé, afin de mesurer l'adhérence naturelle du modèle au format et non celle que l'outil lui impose.

**Configuration de référence :** 23,7 Go de RAM, Intel Core i7-1255U (10 cœurs), NVIDIA GeForce MX550 avec 2 Go de mémoire vidéo, Windows 11 build 26200, Ollama, Python 3.11.9. Les 2 Go de mémoire vidéo ne suffisent pas à héberger un modèle de 7 milliards de paramètres : l'essentiel du calcul s'effectue sur le processeur.

## Résultats

| Modèle | Latence médiane | p95 | JSON valide du 1er coup | Conforme au schéma | Catégorie exacte |
|---|---|---|---|---|---|
| Qwen2.5 3B | 5,86 s | 7,34 s | 100 % | 100 % | 65 % |
| Qwen2.5 7B | 10,06 s | 11,78 s | 95 % | 95 % | 90 % |

Lecture : le modèle 3B respecte parfaitement le format demandé tout en se trompant de catégorie une fois sur trois. Le modèle 7B classe correctement 18 trouvailles sur 20, au prix d'un temps de réponse multiplié par 1,7. L'unique sortie non conforme du 7B porte sur le cas `ar-06`, rédigé en arabe.

Observation secondaire, contre-intuitive et notable : le petit modèle est plus discipliné sur le format que le grand. C'est un comportement connu — les modèles plus capables ont davantage tendance à encadrer leur réponse de commentaire. Le respect du format et la justesse du raisonnement sont donc deux qualités distinctes, et mesurer la première seule aurait conduit à retenir le 3B à tort.

## Décision

**Qwen2.5 7B quantifié est retenu comme modèle local par défaut.**

L'écart de 25 points d'exactitude de catégorie est structurel et ne se corrige pas par un meilleur prompt : il relève de la capacité du modèle. Le surcoût de 4 secondes par requête reste compatible avec les cibles de performance du projet, sous la réserve décrite ci-dessous.

## Conséquences

**Positives.** Un seul modèle couvre les trois langues du projet avec une exactitude de 90 % sur l'échantillon mesuré. Aucun coût d'exploitation : le modèle est gratuit, local, et aucune donnée ne quitte la machine. Le chemin vers un fournisseur cloud reste implémenté mais désactivé par configuration, ce qui préserve à la fois le budget et la promesse de confidentialité du produit.

**Contraintes acceptées.** À 10 secondes par appel, la cible « analyser un message suspect en moins de 30 secondes » (chantier B7) n'est tenable que si le pipeline effectue **un seul** appel au modèle par message. Toute architecture enchaînant deux ou trois appels sortirait de la cible. Cette contrainte est intégrée dès la conception du pipeline.

**Charge pour la passerelle.** 5 % des sorties ne respectent pas le schéma. La passerelle LLM (B0) doit donc imposer le schéma au niveau de l'API Ollama plutôt que de se contenter de le demander dans le prompt, valider systématiquement la sortie, et rejeter sans réessai infini ce qui reste non conforme.

**Matériel.** L'absence de GPU exploitable est une limite du poste de développement, pas du produit. Une machine équipée d'une carte graphique de 6 Go ou plus diviserait les temps mesurés par un facteur important. Les chiffres ci-dessus doivent donc être lus comme un plancher de performance, et c'est ainsi qu'ils seront présentés.

## Limites de cette mesure

L'échantillon de 20 cas suffit à départager deux modèles dont l'écart global est de 25 points, mais pas à conclure par langue : avec 6 ou 7 cas par langue, un seul cas fait varier le pourcentage de 15 points. Les écarts observés entre le français, l'arabe et l'anglais ne sont donc **pas** interprétés dans cette décision.

Un seul passage par cas a été effectué. Les latences sont indicatives et seront reconfirmées sur plusieurs passages lors des mesures de performance de la semaine 13.

Le troisième candidat prévu par le plan, Llama 3.1 8B, n'a pas pu être évalué faute d'espace disque sur la machine disponible. Si cet espace se libère, le test sera conduit avec le même harnais et cette décision sera révisée si les résultats le justifient.

## Suivi

La mesure sera reconduite sur le jeu de données étendu lors de la constitution du harnais complet (chantier B8, semaine 13), avec un nombre de cas permettant une analyse par langue. Si l'exactitude par langue révèle une faiblesse marquée sur l'arabe, la stratégie de repli consiste à s'appuyer sur des signaux abstraits et des règles déterministes plutôt que sur du texte libre pour cette langue, et à l'annoncer comme une limite du produit.

**Données brutes :** `eval/reports/resultats_semaine1.md` et `eval/reports/resultats_semaine1.json`.
**Harnais :** `eval/metrics/bench_models.py`, jeu de cas `eval/datasets/cases_classification_v1.json`.

## Note du 2026-12-07 — chemin cloud : affirmation corrigée par ADR-0009

La section « Conséquences » ci-dessus affirme que « le chemin vers un fournisseur
cloud reste implémenté mais désactivé par configuration ». **C'est inexact.**
Aucun transport cloud n'existe dans le dépôt. Le texte d'origine est conservé tel
quel, pour l'historique.

Depuis [ADR-0009](0009-politique-de-la-passerelle-llm.md) :
- la passerelle connaît une destination `cloud`, **fermée par défaut** ;
- elle exige un utilisateur identifié **et** son consentement de portée
  `cloud_llm` ;
- même avec ce consentement, elle lève `DestinationNonConfiguree`, faute de
  fournisseur branché.

Le choix du modèle **local** (qwen2.5:7b) et ses paramètres restent décidés par
le présent ADR. Seul le chemin cloud est remplacé.
