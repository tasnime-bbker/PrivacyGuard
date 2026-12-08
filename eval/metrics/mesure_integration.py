#!/usr/bin/env python3
"""Chaîne complète sur les vraies sorties amont (chantier intégration + B5).

Convertit les sorties du pipeline de la collègue (`results.json` +
`apify/<dossier>/posts.json`) en `RawCapture` via `app.integration`, puis fait tourner
la chaîne : **masquage (use_gliner=False), classification (Ollama local), résolution
d'entité, score de risque**. Produit un rapport SANS AUCUNE DONNÉE PERSONNELLE :
comptes, taux, noms de champs. Les données d'entrée concernent une personne réelle et
ne sont jamais recopiées ni dans le rapport ni dans le dépôt. Aucun texte n'atteint le
modèle sans être passé par le masquage.

Garde-fous : refus d'écraser un rapport `*_v1` existant sans `--force` ; échec
explicite si `posts.json` est absent ou présent en plusieurs exemplaires.

Usage (depuis la racine du dépôt) :
    python eval/metrics/mesure_integration.py --donnees <dossier-amont> --out <préfixe>
    PG_DONNEES_AMONT=<dossier-amont> python eval/metrics/mesure_integration.py \
        --max-classif 40 --out <préfixe>  # essai ; --donnees est obligatoire sans la variable

Noms de variables en anglais quand ils sortent du domaine métier ; commentaires
en français.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import subprocess
import sys
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[2]
# Variable de repli pour --donnees (aucun chemin par défaut propre à une machine).
ENV_DONNEES = "PG_DONNEES_AMONT"
sys.path.insert(0, str(ROOT / "backend"))

from app.classification import classifier_signalement  # noqa: E402
from app.contracts_models import (  # noqa: E402
    FindingCategory,
    IdentifierKind,
    MaskedDocument,
    VerifiedIdentifier,
)
from app.er import ProfilUtilisateur, resoudre_entite  # noqa: E402
from app.integration import (  # noqa: E402
    depuis_posts_apify,
    depuis_results_json,
    resoudre_entite_amont,
    statuts_profils,
)
from app.masking import mask, process  # noqa: E402
from app.risk import scorer_risque  # noqa: E402

# v2 : politique de la passerelle (ADR-0009) — diagnostics par FORME, jamais par valeur.
from pydantic import ValidationError  # noqa: E402

from app.classification.classification import (  # noqa: E402
    _MAX_TEXTE_CAR,
    _SYSTEME,
    _construire_prompt,
)
from app.contracts_models.pii import PHONE_RE, find_cleartext_email  # noqa: E402
from app.llm_gateway import (  # noqa: E402
    LIMITES_DEFAUT,
    PolitiqueRefusee,
    forme_de_controle,
    verifier_entree,
)
from app.llm_gateway.politique import _FORME_JETON, _JETON_VALIDE, _sans_dates  # noqa: E402

_SEUIL_EXPLOITABLE = 10  # < 10 caractères utiles = texte non exploitable (seuil B)
_MAINTENANT = datetime.now(UTC)
_RAISON_POLITIQUE = re.compile(r"PolitiqueRefusee \(([A-Z_]+)\)")


# --- v2 : diagnostics sans contenu --------------------------------------------
def motif_validateur(texte: str) -> str:
    """Pourquoi `MaskedDocument` refuse un texte : e-mail, date (prise pour un
    téléphone) ou téléphone. Renvoie un CODE, jamais la valeur."""
    if find_cleartext_email(texte):
        return "email"
    if PHONE_RE.search(texte):
        return "date" if PHONE_RE.search(_sans_dates(texte)) is None else "telephone"
    return "autre"


def formes_jetons_invalides(texte: str) -> list[str]:
    """Formes des « jetons » hors format : lettres → X, chiffres → 9 (ex. `<X_X>`),
    préfixe du masquage conservé s'il est présent. Aucune valeur n'est gardée."""
    formes = []
    for m in _FORME_JETON.finditer(forme_de_controle(texte)):
        if _JETON_VALIDE.fullmatch(m.group()):
            continue
        prefixe = next((p for p in ("USER_", "OTHER_") if m.group()[1:].startswith(p)), "")
        reste = m.group()[1 + len(prefixe):-1]
        formes.append("<" + prefixe + re.sub(r"[A-Z]+", "X", re.sub(r"\d+", "9", reste)) + ">")
    return formes


def mecanisme_repli(raison: str | None) -> tuple[str, str] | None:
    """(mécanisme, motif codé) d'un repli de classification."""
    if not raison:
        return None
    m = _RAISON_POLITIQUE.search(raison)
    if m:
        return "politique", m.group(1)
    if "SortieNonConforme" in raison:
        return "schema", "SortieNonConforme"
    if raison.startswith("catégorie inconnue"):
        return "schema", "categorie_inconnue"
    return "erreur", raison.removeprefix("passerelle : ").strip()


def controle_politique(texte_masque: str) -> tuple[str | None, float, list[str]]:
    """Rejoue la politique d'ENTRÉE (neutralisation + contrôles) sur le prompt que la
    classification construirait — sans appel au modèle. → (motif ou None, durée, formes)."""
    t0 = time.perf_counter()
    prompt, _ = _construire_prompt(texte_masque)
    try:
        verifier_entree(prompt, _SYSTEME)
        motif = None
    except PolitiqueRefusee as exc:
        motif = exc.motif.value
    duree = time.perf_counter() - t0
    formes = formes_jetons_invalides(texte_masque) if motif == "JETON_INVALIDE" else []
    return motif, duree, formes


def _centiles(valeurs: list[float]) -> dict:
    if not valeurs:
        return {"n": 0}
    ordre = sorted(valeurs)

    def c(p: float) -> float:
        return ordre[max(0, -(-len(ordre) * p // 100) - 1)]

    return {"n": len(ordre), "min": ordre[0], "p50": c(50), "p90": c(90), "p95": c(95),
            "p99": c(99), "max": ordre[-1]}


# --- Profil cible reconstruit depuis les sorties amont -----------------------
def _vi(kind: IdentifierKind, value: object, ids: list[VerifiedIdentifier]) -> None:
    if isinstance(value, str) and value.strip():
        ids.append(VerifiedIdentifier(
            user_id="amont", kind=kind, value=value.strip(),
            verified_at=_MAINTENANT, method="amont",
        ))


def _handle_depuis_url(url: object) -> str | None:
    if not isinstance(url, str):
        return None
    from urllib.parse import urlparse
    try:
        parts = [p for p in urlparse(url).path.split("/") if p]
    except ValueError:
        return None
    # dernier segment non générique (ex. /in/<handle>, /<username>)
    generiques = {"in", "posts", "feed", "people", "profile.php"}
    for seg in reversed(parts):
        if seg.lower() not in generiques and len(seg) > 2:
            return seg
    return None


def construire_profil(data: dict) -> tuple[list[VerifiedIdentifier], ProfilUtilisateur]:
    """Reconstruit le profil du sujet scruté à partir des fiches amont (noms, e-mails,
    pseudos, ville, employeur, établissement). Aucune valeur n'est affichée."""
    ids: list[VerifiedIdentifier] = []
    villes: set[str] = set()
    adresses: set[str] = set()

    idc = data.get("idcrawl_data") or {}
    for cle in ("requestedName", "searchedName"):
        _vi(IdentifierKind.name, idc.get(cle), ids)

    for cand in data.get("selected_candidates", []) or []:
        if isinstance(cand, dict):
            _vi(IdentifierKind.name, cand.get("display_name"), ids)
            _vi(IdentifierKind.handle, _handle_depuis_url(cand.get("profile")), ids)

    for run in data.get("agent_runs", []) or []:
        if not isinstance(run, dict):
            continue
        prof = run.get("profile_data") if isinstance(run.get("profile_data"), dict) else {}
        _vi(IdentifierKind.name, prof.get("name"), ids)
        _vi(IdentifierKind.handle, _handle_depuis_url(run.get("profile")), ids)
        for rec in run.get("records", []) or []:
            if not isinstance(rec, dict):
                continue
            _vi(IdentifierKind.name, rec.get("fullName"), ids)
            if rec.get("firstName") and rec.get("lastName"):
                _vi(IdentifierKind.name, f"{rec['firstName']} {rec['lastName']}", ids)
            _vi(IdentifierKind.handle, rec.get("publicIdentifier"), ids)
            for mail in rec.get("emails", []) or []:
                _vi(IdentifierKind.email, mail, ids)
            loc = rec.get("location")
            if isinstance(loc, dict):
                villes.update(str(v) for v in (loc.get("city"), loc.get("name")) if v)
            elif isinstance(loc, str):
                villes.add(loc)
            _vi(IdentifierKind.employer, rec.get("companyName"), ids)

    # Sections idcrawl : e-mails (dont masqués) + anciens établissements.
    sections = idc.get("sections") if isinstance(idc.get("sections"), dict) else {}
    for nom, section in sections.items():
        items = section.get("items") if isinstance(section, dict) else []
        for item in items or []:
            if not isinstance(item, dict):
                continue
            if nom == "Email Addresses" and not item.get("masked"):
                _vi(IdentifierKind.email, item.get("email"), ids)
            if nom == "Alumni":
                _vi(IdentifierKind.school, item.get("school"), ids)
                if item.get("place"):
                    villes.add(str(item["place"]))

    profil = ProfilUtilisateur.depuis_identifiants(
        ids, adresses=adresses, villes_supplementaires=villes,
    )
    return ids, profil


def rechauffer_modele(delai_s: float = 180.0) -> bool:
    """Premier appel (chargement du modèle en mémoire), avec un délai large.

    Sans réchauffement, le tout premier appel « à froid » charge qwen2.5:7b et
    dépasse le délai par défaut (25 s) → `DelaiDepasse`, puis les appels suivants
    pendant le chargement échouent en `ErreurServeur`. Une fois chaud, chaque appel
    prend ~7 s.
    """
    doc = MaskedDocument(text="bonjour", source_capture_id="rechauffe", lang="fr")
    try:
        classifier_signalement(doc, delai_s=delai_s)
        return True
    except Exception:  # noqa: BLE001 - le réchauffement ne doit jamais interrompre la mesure
        return False


# --- Chaîne complète par capture --------------------------------------------
def traiter(caps, identifiers, profil, *, max_classif=None, delai_s=60.0) -> list[dict]:
    lignes: list[dict] = []
    n_classif = 0
    for amont in caps:
        cap = amont.capture
        texte = cap.raw_text
        exploitable = len(texte.strip()) >= _SEUIL_EXPLOITABLE

        # 1. Résolution d'entité — AVANT : barème sur tout ; APRÈS : provenance pour le contenu.
        res_avant = resoudre_entite(cap, profil)
        res_apres = resoudre_entite_amont(amont, profil)

        # 2. Masquage (portillon + masquage, GLiNER désactivé).
        t0 = time.perf_counter()
        masque = process(texte, identifiers, lang=cap.lang, use_gliner=False)
        t_mask = time.perf_counter() - t0
        gate_passed = masque is not None

        # 3. Classification (uniquement si le portillon a laissé passer).
        categorie = None
        confiance = 0.0
        repli = None
        t_classif = 0.0
        # v2 : contrat MaskedDocument, politique rejouée sur TOUT document admis, longueurs.
        bloque_validateur = None
        politique_motif, t_politique, formes = None, None, []
        len_masque = len(masque[0]) if gate_passed else None
        repli_meca = None
        tronque = None
        doc = None
        if gate_passed:
            try:
                doc = MaskedDocument(text=masque[0], source_capture_id=cap.id, lang=cap.lang)
            except ValidationError:
                bloque_validateur = motif_validateur(masque[0])
            if doc is not None:
                politique_motif, t_politique, formes = controle_politique(masque[0])
        if doc is not None and (max_classif is None or n_classif < max_classif):
            t1 = time.perf_counter()
            rc = classifier_signalement(doc, delai_s=delai_s)
            t_classif = time.perf_counter() - t1
            categorie, confiance, repli = rc.categorie, rc.confiance, rc.repli
            repli_meca = mecanisme_repli(rc.raison) if rc.repli else None
            tronque = rc.tronque
            n_classif += 1

        # 4. Score de risque sous CHAQUE décision (None si rejet ER ou pas de catégorie).
        page_active = cap.http_status == 200 and cap.source.mode.value == "public_page"

        def _risque(res):
            if categorie is None:
                return None, None
            rr = scorer_risque(categorie, confiance, res, source_fuite=amont.alimente_source_fuite,
                               page_active=page_active)
            return (rr.severity.value, rr.score) if rr is not None else (None, None)

        sev_avant, risk_avant = _risque(res_avant)
        sev_apres, risk_apres = _risque(res_apres)

        lignes.append({
            "id": cap.id, "kind": amont.kind.value, "domain": cap.source.domain,
            "domain_category": amont.domain_category, "source_fuite": amont.alimente_source_fuite,
            "page_active": page_active, "provenance_statut": amont.provenance_statut,
            "had_base64": amont.had_base64, "has_published_at": amont.published_at is not None,
            "raw_len": len(texte.strip()), "exploitable": exploitable, "gate_passed": gate_passed,
            "er_avant": res_avant.decision.value, "er_apres": res_apres.decision.value,
            "categorie": categorie.value if categorie else None, "confiance": round(confiance, 3),
            "repli": repli, "severity": sev_apres, "risk": risk_apres,
            "severity_avant": sev_avant, "risk_avant": risk_avant,
            "t_mask": t_mask, "t_classif": t_classif, "t_total": t_mask + t_classif,
            "bloque_validateur": bloque_validateur, "politique_motif": politique_motif,
            "t_politique": t_politique, "formes_jetons": formes, "len_masque": len_masque,
            "repli_meca": repli_meca, "tronque": tronque,
        })
    return lignes


# --- Sous-question 2a : que fait la classification d'un texte non exploitable ?
def classifier_textes_vides(caps, identifiers, *, limite=None, delai_s=60.0) -> Counter:
    """Force la classification des captures de contenu sans texte exploitable, pour
    montrer ce que le modèle leur attribue (hors chaîne, puisque le portillon les
    écarterait).

    Correctif de vie privée : jusqu'ici, le texte BRUT était envoyé au modèle
    (`MaskedDocument(text=cap.raw_text)` contournait le masquage). Il passe désormais
    par `mask()` — le masquage SANS le portillon d'occurrence, puisque l'expérience
    consiste justement à court-circuiter ce portillon. L'expérience est conservée :
    c'est elle qui montre que le modèle invente une catégorie sur du vide, donc
    pourquoi le portillon doit rester en amont (ADR-0008, rapport v1).
    """
    compte: Counter = Counter()
    n = 0
    for amont in caps:
        cap = amont.capture
        if amont.kind.value != "content" or len(cap.raw_text.strip()) >= _SEUIL_EXPLOITABLE:
            continue
        if limite is not None and n >= limite:
            break
        texte_masque, _table = mask(cap.raw_text, identifiers, lang=cap.lang, use_gliner=False)
        try:
            doc = MaskedDocument(text=texte_masque, source_capture_id=cap.id, lang=cap.lang)
        except ValidationError:
            compte["bloque_validateur:" + motif_validateur(texte_masque)] += 1
            n += 1
            continue
        rc = classifier_signalement(doc, delai_s=delai_s)
        if rc.repli:
            meca = mecanisme_repli(rc.raison)
            compte[f"repli→{rc.categorie.value} ({meca[0]}:{meca[1]})"] += 1
        else:
            compte[rc.categorie.value] += 1
        n += 1
    return compte


def _pct(n: int, total: int) -> float:
    return round(100.0 * n / total, 1) if total else 0.0


def trouver_posts(donnees: Path) -> Path:
    """Localise l'UNIQUE `posts.json` d'Apify, ou échoue explicitement.

    Le fichier réel vit dans `apify/<dossier temporaire>/posts.json`. Auparavant, une
    absence donnait silencieusement 0 post, et plusieurs exemplaires étaient départagés
    au hasard. Le message ne donne que des comptes, aucun chemin de donnée.
    """
    apify = donnees / "apify"
    candidats = sorted(apify.glob("posts.json")) + sorted(apify.glob("*/posts.json"))
    if len(candidats) != 1:
        raise SystemExit(
            f"posts.json attendu exactement une fois sous apify/ (ou apify/<dossier>/) : "
            f"{len(candidats)} trouvé(s). Rien n'est mesuré."
        )
    return candidats[0]


def charger(donnees: Path):
    posts_path = trouver_posts(donnees)  # échoue tôt, avant toute lecture
    data = json.loads((donnees / "results.json").read_text(encoding="utf-8"))
    posts = json.loads(posts_path.read_text(encoding="utf-8"))
    caps = depuis_results_json(data, date_ingestion=_MAINTENANT)
    caps += depuis_posts_apify(
        posts, date_ingestion=_MAINTENANT,
        statut_linkedin=statuts_profils(data).get("LinkedIn"),
    )
    return data, caps


def construire_rapport(lignes, vides, test_dist, meta) -> dict:
    content = [x for x in lignes if x["kind"] == "content"]
    discovery = [x for x in lignes if x["kind"] == "discovery"]
    classifies = [x for x in lignes if x["categorie"] is not None]
    scores = [x for x in lignes if x["risk"] is not None]               # après correction
    scores_avant = [x for x in lignes if x["risk_avant"] is not None]   # barème sur tout
    non_exploitables = [x for x in content if not x["exploitable"]]

    dist_reel = Counter(x["categorie"] for x in classifies)
    t_classif = [x["t_classif"] for x in classifies if x["t_classif"] > 0]
    t_total = [x["t_total"] for x in lignes]
    t_base64 = [x["t_total"] for x in lignes if x["had_base64"]]

    top = sorted(scores, key=lambda x: x["risk"], reverse=True)[:10]
    # v2 : `domain` retiré du top 10 — un domaine peut nommer la personne (site
    # personnel) ; la catégorie de domaine suffit à l'analyse.
    top_vue = [{
        "rang": i + 1, "severity": x["severity"], "score": x["risk"], "kind": x["kind"],
        "domain_category": x["domain_category"],
        "categorie": x["categorie"], "er_decision": x["er_apres"],
        "provenance_statut": x["provenance_statut"],
        "source_fuite": x["source_fuite"], "page_active": x["page_active"],
        "has_published_at": x["has_published_at"],
    } for i, x in enumerate(top)]

    return {
        "meta": meta,
        "ingestion": {
            "total": len(lignes), "content": len(content), "discovery": len(discovery),
            "by_domain_category": dict(Counter(x["domain_category"] for x in lignes)),
            "source_fuite": sum(x["source_fuite"] for x in lignes),
            "had_base64": sum(x["had_base64"] for x in lignes),
            "published_at_present_content": sum(x["has_published_at"] for x in content),
            "published_at_present_discovery": sum(x["has_published_at"] for x in discovery),
        },
        "texte": {
            "content_total": len(content),
            "sans_texte_exploitable": len(non_exploitables),
            "pct_sans_texte": _pct(len(non_exploitables), len(content)),
            "gate_passed_total": sum(x["gate_passed"] for x in lignes),
            "non_exploitables_gated": sum(not x["gate_passed"] for x in non_exploitables),
            "classification_forcee_textes_vides": dict(vides),
        },
        "classification": {
            "captures_classifiees": len(classifies),
            "distribution_reel": dict(dist_reel),
            "repli_other": sum(1 for x in classifies if x["repli"]),
            "distribution_test_48": test_dist,
        },
        "entite": {
            "avant_distribution": dict(Counter(x["er_avant"] for x in lignes)),
            "apres_distribution": dict(Counter(x["er_apres"] for x in lignes)),
            "avant_content": dict(Counter(x["er_avant"] for x in content)),
            "apres_content": dict(Counter(x["er_apres"] for x in content)),
        },
        "risque": {
            "avant_captures_scorees": len(scores_avant),
            "avant_distribution_severity": dict(Counter(x["severity_avant"] for x in scores_avant)),
            "apres_captures_scorees": len(scores),
            "apres_distribution_severity": dict(Counter(x["severity"] for x in scores)),
            "top10": top_vue,
        },
        "temps": {
            "par_capture_moyenne_s": round(statistics.mean(t_total), 3) if t_total else 0.0,
            "par_capture_mediane_s": round(statistics.median(t_total), 3) if t_total else 0.0,
            "classification_moyenne_s": round(statistics.mean(t_classif), 3) if t_classif else 0.0,
            "classification_mediane_s": round(statistics.median(t_classif), 3) if t_classif else 0.0,
            "base64_moyenne_s": round(statistics.mean(t_base64), 3) if t_base64 else 0.0,
            "n_classifications": len(t_classif),
            "classification_p95_s": round(_centiles(t_classif)["p95"], 3) if t_classif else 0.0,
        },
        "politique_v2": rapport_politique(lignes, classifies),
    }


def rapport_politique(lignes: list[dict], classifies: list[dict]) -> dict:
    """Section v2 : contrat, politique, longueurs, surcoût — comptes et formes seulement."""
    admis = [x for x in lignes if x["gate_passed"]]
    valides = [x for x in admis if x["bloque_validateur"] is None]
    t_pol = [x["t_politique"] * 1000 for x in valides if x["t_politique"] is not None]
    longueurs = [x["len_masque"] for x in admis]
    return {
        "documents_admis_par_le_portillon": len(admis),
        "bloques_par_le_validateur_maskeddocument": dict(Counter(
            x["bloque_validateur"] for x in admis if x["bloque_validateur"])),
        "politique_entree_rejouee": {
            "documents_controles": len(valides),
            "refus_par_motif": dict(Counter(
                x["politique_motif"] for x in valides if x["politique_motif"])),
            "formes_jetons_refuses": dict(Counter(f for x in valides for f in x["formes_jetons"])),
        },
        "replis_classification": dict(Counter(
            f"{x['repli_meca'][0]}:{x['repli_meca'][1]}" for x in classifies if x["repli_meca"])),
        "longueurs_texte_masque": _centiles(longueurs),
        "budget_texte_classification_car": _MAX_TEXTE_CAR,
        "limites_passerelle": {"max_entree_car": LIMITES_DEFAUT.max_entree_car,
                               "max_sortie_car": LIMITES_DEFAUT.max_sortie_car},
        "admis_au_dela_du_budget": sum(1 for n in longueurs if n > _MAX_TEXTE_CAR),
        "classifies_tronques": sum(1 for x in classifies if x["tronque"]),
        "longueurs_brutes_content": _centiles(
            [x["raw_len"] for x in lignes if x["kind"] == "content"]),
        "surcout_politique_entree_ms": {
            "mediane": round(statistics.median(t_pol), 3) if t_pol else 0.0,
            "p95": round(_centiles(t_pol)["p95"], 3) if t_pol else 0.0,
        },
    }


def comparer_v1(rapport: dict, chemin_v1: Path) -> dict | None:
    """Écarts v2 − v1 sur les COMPTES et temps (jamais de valeur)."""
    if not chemin_v1.exists():
        return None
    v1 = json.loads(chemin_v1.read_text(encoding="utf-8"))

    def ecart(section: str, cle: str):
        a, b = v1.get(section, {}).get(cle), rapport.get(section, {}).get(cle)
        return {"v1": a, "v2": b,
                "ecart": round(b - a, 3) if isinstance(a, (int, float)) and
                isinstance(b, (int, float)) else None}

    return {
        "captures": ecart("ingestion", "total"),
        "admis_portillon": ecart("texte", "gate_passed_total"),
        "captures_classifiees": ecart("classification", "captures_classifiees"),
        "repli_other": ecart("classification", "repli_other"),
        "distribution_reel": {"v1": v1["classification"]["distribution_reel"],
                              "v2": rapport["classification"]["distribution_reel"]},
        "textes_vides_forces": {"v1": v1["texte"]["classification_forcee_textes_vides"],
                                "v2": rapport["texte"]["classification_forcee_textes_vides"]},
        "classification_mediane_s": ecart("temps", "classification_mediane_s"),
        "classification_moyenne_s": ecart("temps", "classification_moyenne_s"),
        "duree_totale_s": {"v1": v1["meta"].get("duree_totale_s"),
                           "v2": rapport["meta"].get("duree_totale_s")},
    }


def _commit() -> dict:
    def git(*args: str) -> str | None:
        try:
            r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True,
                               timeout=10, check=False)
        except (OSError, subprocess.SubprocessError):
            return None
        return r.stdout.strip() if r.returncode == 0 else None

    return {"sha": git("rev-parse", "HEAD"),
            "arbre_modifie": bool(git("status", "--porcelain", "--untracked-files=no"))}


def verifier_destination_rapport(out: str, force: bool) -> None:
    """Refuse d'écraser un rapport de référence `*_v1` existant sans `--force`."""
    prefixe = Path(out)
    existants = [p for p in (Path(f"{out}.json"), Path(f"{out}.md")) if p.exists()]
    if prefixe.name.endswith("_v1") and existants and not force:
        raise SystemExit(
            f"refus : {prefixe.name} est un rapport de référence déjà présent "
            f"({len(existants)} fichier(s)). Choisir un autre --out, ou --force."
        )


def resoudre_donnees(option: str | None) -> Path:
    """Dossier des données amont : `--donnees`, sinon la variable `PG_DONNEES_AMONT`.

    Aucun chemin par défaut propre à une machine. Le message d'erreur ne cite jamais
    le chemin fourni (il peut contenir un nom de personne).
    """
    valeur = option or os.environ.get(ENV_DONNEES)
    if not valeur:
        raise SystemExit(
            f"données amont non indiquées : passer --donnees <dossier> ou définir la "
            f"variable d'environnement {ENV_DONNEES}. Rien n'est mesuré."
        )
    chemin = Path(valeur)
    if not chemin.is_dir():
        source = "--donnees" if option else ENV_DONNEES
        raise SystemExit(f"données amont introuvables : le dossier donné par {source} "
                         "n'existe pas. Rien n'est mesuré.")
    return chemin


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--donnees", default=None,
                        help=f"dossier des sorties amont (défaut : variable {ENV_DONNEES})")
    parser.add_argument("--max-classif", type=int, default=None)
    parser.add_argument("--out", default=str(ROOT / "eval" / "reports" / "resultats_integration_v1"))
    parser.add_argument("--force", action="store_true",
                        help="autorise l'écrasement d'un rapport *_v1 existant")
    args = parser.parse_args(argv)
    donnees = resoudre_donnees(args.donnees)
    verifier_destination_rapport(args.out, args.force)  # avant tout calcul

    data, caps = charger(donnees)
    identifiers, profil = construire_profil(data)
    print(f"{len(caps)} captures ; profil : {len(identifiers)} identifiants reconstruits "
          f"({profil.user_id})", flush=True)

    chaud = rechauffer_modele()
    print(f"réchauffement du modèle : {'ok' if chaud else 'échec'}", flush=True)

    t0 = time.perf_counter()
    lignes = traiter(caps, identifiers, profil, max_classif=args.max_classif)
    vides = classifier_textes_vides(caps, identifiers)
    duree = time.perf_counter() - t0

    cases = json.loads((ROOT / "eval" / "datasets" / "cases_classification_v2.json")
                       .read_text(encoding="utf-8"))
    test_dist = dict(Counter(c["expected_category"] for c in cases if not c.get("ambigu")))

    meta = {
        "date": time.strftime("%Y-%m-%d %H:%M"), "donnees": donnees.name,
        "commit": _commit(),
        "masquage": "use_gliner=False (couche 2 neuronale désactivée)",
        "modele_classif": "qwen2.5:7b (Ollama local)", "duree_totale_s": round(duree, 1),
        "max_classif": args.max_classif,
        "categories_contrat": [c.value for c in FindingCategory],
    }
    rapport = construire_rapport(lignes, vides, test_dist, meta)
    rapport["comparaison_v1"] = comparer_v1(
        rapport, ROOT / "eval" / "reports" / "resultats_integration_v1.json")

    Path(f"{args.out}.json").write_text(
        json.dumps(rapport, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # Console : sections de COMPTES seulement (pas le top 10, pas d'identifiant).
    for section in ("texte", "classification", "temps", "politique_v2", "comparaison_v1"):
        print(f"--- {section}\n" + json.dumps(rapport[section], ensure_ascii=False, indent=1))
    print(f"\nRapport JSON : {args.out}.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
