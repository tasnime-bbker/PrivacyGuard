# ADR-0014 — API externe compatible OpenAI pour la démo ; le LLM local reste la cible

- **Statut :** Proposé
- **Date :** 2026-12-09
- **Décideurs :** membre B. Pour information : A et C (la passerelle est un chemin
  partagé ; leurs appels n'en sont pas modifiés).
- **Membre porteur :** B
- **S'appuie sur / déroge à :**
  - ADR-0002 : modèle local par défaut (Ollama, qwen2.5:7b) — **inchangé** ;
  - ADR-0009 : destination cloud fermée sans consentement de l'utilisateur — ce
    document en est une **exception bornée** (démo, partie B, texte masqué).

## Contexte

La machine de démonstration n'a qu'un GPU MX550 de 2 Go : qwen2.5:7b y tourne sur CPU
et une classification, une analyse de fraude ou une génération de simulation peut
approcher le délai de 30 s par message. Pour une démonstration fluide, on veut pouvoir
appeler un modèle hébergé via une API compatible OpenAI (par exemple un intermédiaire
comme agentrouter.org), sans changer le comportement par défaut.

## Décision

1. **Option, désactivée par défaut.** `LLM_PROVIDER` vaut `ollama` (défaut, ou vide)
   ou `openai_compatible`. Avec `openai_compatible`, `LLM_API_BASE_URL`, `LLM_API_KEY`
   et `LLM_API_MODEL` sont obligatoires ; s'il en manque une, la passerelle lève
   `FournisseurMalConfigure` qui nomme la variable (jamais sa valeur) et journalise
   une erreur ; l'appelant applique son repli déterministe habituel.
2. **Activation par l'opérateur = opt-in de démo.** Mettre `LLM_PROVIDER` à
   `openai_compatible` est un choix explicite de l'opérateur ; il tient lieu du
   consentement `cloud_llm` de l'ADR-0009, **pour la démo seulement**. Chaque appel
   externe est journalisé avec `destination cloud`, le modèle, la durée et les tokens,
   jamais le contenu ni la clé.
3. **Partie B seulement.** Un appel ne sort que s'il passe
   `fournisseur_externe_autorise=True`. Seuls les appelants de B le font, par la valeur
   par défaut de leur paramètre `interroger` (`avec_fournisseur_externe`) :
   classification, `fraud/linguistique.py`, `fraud/moteur.py`, moteur de simulation et
   `api_analyse/simulation.py`. Les modules de C, qui utilisent aussi la passerelle sans
   ce paramètre, **restent sur Ollama** même avec l'option active (test dédié).
4. **Texte masqué exigé.** En mode externe, le prompt et la consigne doivent passer le
   même contrôle que `MaskedDocument` (`contains_cleartext_pii`, sur la forme de
   contrôle) avant tout envoi ; sinon `PolitiqueRefusee(TEXTE_NON_MASQUE)` et rien ne
   part. La politique ADR-0009 (jetons, délimiteurs, longueurs, sortie) s'applique aussi.
5. **Mêmes garanties d'exécution.** Même délai, même reprise unique sur erreur
   passagère, mêmes erreurs typées : les replis déterministes des appelants sont
   inchangés. 401/403 → `ModeleIndisponible` sans reprise, sans le corps de la réponse.
   La clé est retirée de tout message d'erreur et absente de la représentation de la
   configuration.
6. **Image : prévue, non utilisée.** `interroger_modele_image` (format OpenAI,
   `image_url` en base64) existe et est testée, mais aucun code ne l'appelle. Elle
   n'accepte que le fournisseur externe autorisé, JPEG/PNG/WebP, 4 Mo au plus.
7. **Transparence.** `/api/analyse/{session}/etat` expose seulement le booléen
   `fournisseur_externe` ; l'espace affiche alors un bandeau « Mode démo ». Ni l'URL,
   ni le modèle, ni la clé ne sont exposés.
8. **Débit du fournisseur.** Les offres gratuites limitent le nombre de requêtes
   (HTTP 429). Sur le chemin externe seulement, un 429 est attendu puis réessayé au plus
   3 fois (`Retry-After` en secondes, sinon 2 s, 4 s, 8 s ; chaque attente plafonnée à
   30 s), puis `LimiteDebitAtteinte` : l'appelant applique son repli habituel, avec un
   motif lisible. `LLM_API_MAX_RPM` (facultatif, vide = pas de limite) impose un
   intervalle minimal entre deux appels externes, partagé dans le processus ; pour
   l'offre gratuite de Groq, **25** est recommandé. Ni le corps de la réponse ni la clé
   ne sont journalisés. Ollama garde son comportement (429 = 4xx, sans reprise).
9. **Fournisseurs testés et champ `seed`.** Deux API compatibles OpenAI ont été
   utilisées : Groq (`LLM_API_BASE_URL=https://api.groq.com/openai/v1`) et Gemini, par
   sa couche compatible OpenAI
   (`LLM_API_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai`). Groq
   accepte `seed` ; Gemini le refuse (HTTP 400 `INVALID_ARGUMENT`, champ inconnu).
   `LLM_API_SANS_SEED` (facultatif) : `1` retire `seed` de la requête ; vide ou `0`,
   il est envoyé comme avant (défaut, Groq inchangé). Toute autre valeur lève
   `FournisseurMalConfigure` qui nomme la variable. **Conséquence** : sans `seed`, le
   fournisseur ne garantit plus la reproductibilité d'un appel à l'autre, même à
   température 0 ; deux analyses identiques peuvent classer différemment.

## Risques assumés

- **Des données sortent de la machine**, même masquées : jetons, structure des textes,
  catégories, contexte des messages. Le masquage ne retrouve pas tout (un nom resté en
  clair n'est pas détectable par expression régulière ; même limite que `MaskedDocument`).
- **Dépendance à un intermédiaire** : disponibilité, conservation des requêtes,
  réutilisation éventuelle des données, changement de modèle sans préavis, coût ; la
  réponse peut varier malgré température 0 et graine fixe (graine non garantie), et
  davantage encore sans graine (`LLM_API_SANS_SEED=1`, point 9).
- **Clé d'API** à protéger sur la machine de démo (`.env` hors dépôt, jamais journalisée).
- **Image** : le jour où elle sera utilisée, son contenu (visages, texte incrusté) devra
  être traité avant l'envoi ; ce n'est pas contrôlé par la passerelle.

## Pourquoi le LLM local reste la cible

Le projet promet que l'analyse se fait **sur la machine de l'utilisateur** : c'est ce
qui justifie de traiter ses données exposées sans les confier à un tiers (ADR-0002,
ADR-0009). L'API externe ne sert qu'à montrer le parcours dans des conditions
matérielles limitées ; les mesures de référence (justesse, latence) restent celles du
modèle local. Le script `eval/comparer_fournisseurs.py` compare les deux sur le jeu
fictif de classification, sans jamais écrire la clé dans son rapport.

## Conséquences

- Aucune différence de comportement tant que `LLM_PROVIDER` n'est pas positionné.
- Retirer l'option = supprimer `fournisseur.py`, le chemin externe de la passerelle et
  le paramètre ; les appelants retrouvent Ollama sans autre changement.
