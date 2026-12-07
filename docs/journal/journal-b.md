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
