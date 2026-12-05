# ADR-0008 — Résolution d'entité par provenance pour les captures de contenu

- **Statut :** Proposé (à valider par l'équipe)
- **Date :** 2026-12-05
- **Décideurs :** B (porteur), A / C informés
- **Membre porteur :** B
- **Exigence liée :** FR-xxx (résolution d'entité / périmètre contenu vs découverte)
- **Lié à :** [ADR-0007](0007-resolution-d-entite-par-bareme-pondere.md) (le barème d'ER, inchangé)

## Contexte et problème

Le barème d'ER (ADR-0007) exige un **identifiant fort dans le texte** et donne au
**nom un poids de 0,00** — c'est ce qui lui permet de rejeter 104 homonymes sur 104
sans aucune fausse confirmation. Or un **post écrit par la personne sur son propre
mur** ne contient ni son e-mail, ni son téléphone, ni son pseudo. Le barème le
**rejette** donc, à tort.

La mesure sur les vraies sorties amont le montre : sur **491 captures, 489 rejets**
et **2 signalements** en sortie de chaîne (voir
[`eval/reports/resultats_integration_v1.md`](../../eval/reports/resultats_integration_v1.md)).

Ce n'est pas un bug. L'ER répond à : **« est-ce bien cette personne, ou un
homonyme ? »**. Cette question ne se pose que pour les captures de **découverte**,
trouvées en **cherchant** la personne ailleurs. Pour une capture de **contenu**,
scrapée du **profil même du sujet**, l'identité vient de la **provenance** — le
statut du profil d'origine — **pas du texte**.

## Options envisagées

1. **Baisser le poids du nom, ou injecter un signal de provenance dans le barème.**
   Rejeté : le barème est **mesuré** (0 fausse confirmation, 104/104 homonymes
   rejetés). Le modifier invalide ce résultat et **mélange deux questions**
   distinctes (homonymie vs provenance).
2. **Considérer tout le contenu comme confirmé.** Rejeté : un profil que
   l'utilisateur n'a **pas encore confirmé** confirmerait à tort ses captures. On ne
   confirme **jamais par défaut**.
3. **Une couche de provenance à la frontière d'intégration.** Le contenu **hérite**
   de la décision du **statut de son profil d'origine** ; la découverte garde le
   barème, inchangé. Explicable, réutilisable, sans toucher au barème.

## Décision

Option retenue : **la couche de provenance (option 3).**

- **`kind == discovery`** → barème d'ER tel quel (`app.er.resoudre_entite`), **rien
  ne change**.
- **`kind == content`** → décision héritée du statut du profil d'origine :
  `confirmed` → `confirme` ; `needs_confirmation` **ou inconnu** → `a_revoir`.
  **Jamais `confirme` par défaut.**
- **Placement :** [`backend/app/integration/provenance.py`](../../backend/app/integration/provenance.py)
  (`resoudre_entite_amont`), appelé par l'orchestration. `CaptureAmont` porte le
  champ `provenance_statut` (renseigné à la conversion depuis `selected_candidates`).
  **`backend/app/er/resolver.py` et `backend/app/er/bareme.py` ne changent pas.**
- **Périmètre (décidé avec B) :** la provenance ne change **que la décision d'ER**.
  Le **portillon d'occurrence du masquage reste inchangé** : il continue de filtrer
  ce qui part au modèle. (L'alternative — dispenser le contenu du portillon — est un
  changement séparé, voir Suivi.)

## Conséquences

- **Positives :**
  - Le barème d'ER reste **intact** ; son résultat mesuré (ADR-0007) **demeure
    valable tel quel**.
  - Le contenu du profil du sujet n'est plus **rejeté à tort** ; sa décision est
    **explicable par la provenance**.
  - La règle vit dans un **module réutilisable** par le vrai pipeline, pas seulement
    dans le script de mesure.
- **Négatives / coûts :**
  - Pour le contenu, l'`ErScore` rendu est **synthétique** (marqué
    `signals={"provenance": 1.0}`), **pas** un score du barème ; seul `.decision` est
    consommé en aval (risque). À ne pas confondre avec un score calibré.
  - La **confiance de provenance** vaut ce que vaut l'étape de confirmation : si
    l'utilisateur confirme un profil à tort, tout son contenu hérite `confirme`. Le
    « jamais `confirme` par défaut » limite le risque.
  - Le **portillon de masquage** continue de filtrer le contenu : dans la mesure, les
    signalements de contenu restent limités aux captures qui franchissent le
    portillon. Si le contenu est sous-remonté, c'est le point à rouvrir (Suivi).
- **Effet mesuré** (voir le rapport) : ER **avant** 489 `rejete` / 2 `a_revoir` →
  **après** 77 `rejete` / 414 `a_revoir` (les 412 contenus passent de `rejete` à
  `a_revoir` ; les trois profils de ce jeu sont `needs_confirmation`, donc **aucun
  `confirme`**). Signalements scorés : **2 → 20**.
- **Suivi :**
  - Dispenser le contenu du **portillon d'occurrence** (l'identité venant de la
    provenance, le contenu est « de l'utilisateur » même sans identifiant dans le
    texte) : changement séparé, à chiffrer (coût : ~352 classifications au lieu de
    ~47).
  - Les statuts de profil (`confirmed` / `needs_confirmation`) viennent de l'amont ;
    leur fiabilité est hors du périmètre de ce module.

## Statuts possibles

`Proposé` → `Accepté` → `Déprécié` / `Remplacé par ADR-00XX`.

---
> Décision propre au lot B (couche `backend/app/integration/`). Ne touche ni
> `contracts/`, ni le barème d'ER (`backend/app/er/`).
