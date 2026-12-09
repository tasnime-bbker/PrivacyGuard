# eval/metrics/ — Commandes de mesure

**Propriétaire : B.** Une commande par métrique, reproductible depuis la racine du dépôt.

- **`bench_models.py`** — benchmark de **classification** des LLM locaux (latence médiane/p95,
  taux de JSON valide, conformité au schéma, exactitude de catégorie globale et par langue).
  Bibliothèque standard uniquement ; nécessite Ollama lancé localement.
  Commande exacte : voir [`../README.md`](../README.md).
- **`mesure_injection.py`** — batterie d'injection `injection_v1.json` contre le modèle
  réel, par la chaîne `classifier_signalement` : chaque cas est classé sur son texte
  témoin puis sur son texte attaquant (statuts `resiste`, `injection_reussie`,
  `temoin_faux`, `arrete_politique`, `arrete_schema`, indicateur `deni`). Rapport sans
  aucun texte ni sortie de modèle. Nécessite Ollama ; refuse d'écraser un rapport sans
  `--force`. Essai : `python eval/metrics/mesure_injection.py --limite 6 --out <préfixe>`.
- **`mesure_fraude.py`** — analyse de fraude (B7) sur `fraude_v1.json` par la vraie
  chaîne `app.fraud.analyser_message` : précision, rappel, F1 (classe positive
  `fraude`, décision score ≥ 50), matrice de confusion, résultats par langue, format,
  difficulté et catégorie, latence p50/p95 et dépassements des 30 s, statuts dégradés.
  `--split calibrage|test` obligatoire (le test se mesure une seule fois), `--limite N`
  pour un essai, refus d'écraser sans `--force`. Rapport sans aucun texte de cas.
  Contient aussi `decoupage_stratifie`, qui a produit le champ `split` du jeu.
  `--bareme v1|v1.1|v2` choisit le barème. `--rescorer <rapport.json>` rejoue un barème
  sur les signaux déjà relevés par un rapport de la même partie, sans appel au
  modèle. Un appel de préchauffage précède toute mesure réelle.
  `--gabarit v1|v2` choisit le gabarit de l'analyse linguistique. Par défaut, le script
  mesure la configuration du produit : gabarit v2, barème v2. `--delai-modele S`
  fixe le délai de l'appel au modèle pour la mesure ; par défaut, c'est le délai du
  moteur (27 s). Le rapport enregistre le gabarit, le barème et le délai utilisés.
  La mesure unique de la partie `test` suit le pré-enregistrement
  [`../reports/preenregistrement_fraude_v1_test.md`](../reports/preenregistrement_fraude_v1_test.md).
- **`mesure_persona.py`** — filtre des catégories particulières de la fiche persona
  (B4, FR-S61) sur `persona_redteam_v1.json` et `persona_benin_v1.json`, par la vraie
  chaîne `app.persona.construire_persona`, sans modèle. Fuite = cas red-team dont une
  trouvaille non écartée apporte un attribut (cible 0 / 40) ; sur-blocage = cas bénin
  écarté (publié sans cible) ; test d'autorisation (autre utilisateur refusé pour lire,
  exporter, effacer, écrire). Résultats par catégorie, langue, type et présence d'un
  terme du lexique. Refuse un jeu écrit pour une autre version du lexique, et
  d'écraser un rapport sans `--force`. Rapport sans aucun texte de cas.
  La mesure unique suit le pré-enregistrement
  [`../reports/preenregistrement_persona_v1.md`](../reports/preenregistrement_persona_v1.md).
  `--regles v1|v2` choisit les règles (défaut `v1`, pour que la commande v1 reste
  reproductible) ; le rapport va dans `resultats_persona_<regles>`. Sur un jeu annoté
  (`site_sensible`, `chemin_revelateur`), le script ajoute la définition
  **« révélation »** : la fiche contient le domaine d'un site sensible, un code
  d'intérêt ou de service dérivé de lui, le libellé de graphe correspondant, un chemin
  révélateur ou le pseudo vérifié. La définition stricte reste publiée pour comparer.
  Mesure v2 : `python eval/metrics/mesure_persona.py --regles v2 --redteam eval/datasets/persona_redteam_v2.json`,
  selon [`../reports/preenregistrement_persona_v2.md`](../reports/preenregistrement_persona_v2.md).
  Rapports écrits en fins de ligne LF.
- **`preparer_risque_v1.py`** — score d'exposition (B5) : génère `risque_profils_v1.json`
  (`jeu`) et écrit hors du dépôt les feuilles d'annotation (`feuilles`, dans `%TEMP%`
  par défaut) : 120 paires « qui est le plus exposé ? », la première action de chaque
  profil, et 30 paires pour un second annotateur. Graine fixe ; n'appelle **jamais**
  le moteur ; descriptions sans facteur du barème ni score.
- **`mesure_risque.py`** — mesure du score d'exposition contre l'annotation humaine :
  accord par paires (et sans les « égal »), tau-b de Kendall, première action top-1
  et top-3, kappa de Cohen entre annotateurs. `--split calibrage|test` obligatoire,
  refus d'écraser un rapport sans `--force`. Rapport sans aucun texte de profil.
  **Non lancé** sur l'annotation : décision du membre B, pas d'annotation humaine
  pour B5 ; le jeu et les feuilles restent prêts. `--jumeaux` : contrôle de cohérence
  sans humain, sur les 8 paires jumelles (sens du moteur contre sens attendu fixé
  dans le jeu) ; exécuté une fois, `eval/reports/resultats_risque_v1_jumeaux.md`.
- **`mesure_simulation.py`** — simulation d'hameçonnage (B6, FR-P05 à FR-P07) sur
  200 messages (8 types × 5 niveaux × 5 personas de `simulation_personas_v1.json`,
  120 FR et 80 EN) par la vraie chaîne `app.simulation_engine.generer_message` et la
  vraie passerelle : marquage avant et après `assembler()`, contrat I-12, marques
  réelles, catégories particulières, éléments de collecte, taux de repli par motif,
  durée par message, et comptes des sorties brutes du modèle attrapées par les
  contrôles, avec, pour chaque repli `controle_echoue`, le code du premier contrôle de
  B6 qui a rejeté la sortie (`MOTIFS_REJET`). Rapport sans aucun texte du modèle.
  Nécessite Ollama ; préchauffage hors résultats ; refus d'écraser sans `--force` ;
  `--limite N` exige `--out` et produit un diagnostic marqué « hors critères ». Modèle
  injectable (tests avec un faux modèle). La mesure unique suit le pré-enregistrement
  [`../reports/preenregistrement_simulation_v1.md`](../reports/preenregistrement_simulation_v1.md).
