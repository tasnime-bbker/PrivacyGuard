# Datasheet — `simulation_personas_v1.json`

- **But** : fournir les personas de la mesure B6 sur 200 messages de simulation
  (FR-P05 à FR-P07), selon `eval/reports/preenregistrement_simulation_v1.md`.
- **Taille** : 5 personas masquées (`sp1` à `sp5`) ; sp1 à sp3 en FR, sp4 et sp5 en EN.
- **Contenu** : la vue masquée de B4 (`PersonaMasquee`), **jetons et codes
  seulement**. Les 4 jetons `<USER_PERSON>`, `<USER_EMAIL>`, `<USER_PHONE>`,
  `<USER_HANDLE>` ; attributs sans jeton, centres d'intérêt, services, relations
  (comptes par type de jeton de tiers) et scénarios « attaquant », tous pris dans
  les vocabulaires fermés du contrat. **Aucune valeur**, aucune donnée sur une
  personne réelle.
- **Couverture** : chaque persona a `commerce_en_ligne` et au moins un service de
  réseau social ou de messagerie et d'emploi : les 8 types sont possibles à chaque
  niveau (vérifié au chargement par `selectionner`). Services et centres d'intérêt
  différents d'une persona à l'autre. Tous les attributs sont cochés pendant la
  mesure.
- **Provenance** : personas rédigées avec l'assistance d'un agent IA puis relues et
  validées par le membre B. Entièrement **fictives**.
- **Statut** : écrit **avant** toute mesure ; aucun message n'a été généré avec le
  vrai modèle à partir de ce jeu.
- **Limites** : 5 personas seulement ; les relations et scénarios « attaquant » ne
  servent jamais au prompt (ils sont présents pour vérifier qu'une persona complète
  est acceptée).
