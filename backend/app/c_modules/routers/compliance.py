"""C8: Ethics Protocol Gate, DPIA, Processing Register & Legal Compliance Hub."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.c_modules.core.audit import log_audit
from app.c_modules.core.auth import get_current_user
from app.c_modules.core.database import ComplianceGate, Profile, get_db

router = APIRouter(prefix="/api/v1/compliance", tags=["C8-compliance"])

DEFAULT_GATES = [
    ("G1", "Validation fiche équipe, encadrant et périmètre", "C", "signed", "Superviseur PFE", "docs/spec/", "Validé au lancement"),
    ("G2", "Accord écrit sur le périmètre de collecte", "C", "signed", "Superviseur PFE", "docs/ethics/collection-perimeter.md", "Sources publiques et API officielles uniquement"),
    ("G3", "Politique de données de test (données synthétiques d'abord)", "C+B", "signed", "Équipe B & C", "docs/ethics/test-data-policy.md", "Aucune PII réelle dans Git"),
    ("G4", "Formulaire de consentement volontaire approuvé", "C", "signed", "Superviseur PFE", "docs/ethics/volunteer-consent.md", "Template prêt pour évaluation utilisateurs"),
    ("G5", "DPIA simplifiée & Registre de traitements (Spec 2.2)", "Équipe Conformité", "verified", "Équipe PrivacyGuard", "docs/dpia/dpia.md", "Aligné sur les flux réels de la plateforme"),
    ("G9", "Protocole éthique de simulation phishing signé (FR-P15)", "C", "pending", "", "docs/ethics/simulation-protocol.md", "Bloque tout lancement de simulation tant que non signé"),
    ("G10", "Annuaire de contacts institutionnels vérifiés et datés", "C", "verified", "Member C", "docs/legal/contacts.md", "INPDP, CNIL, TunCERT, Meta, Google vérifiés le 29/11/2026"),
]

PROCESSING_REGISTER = [
    {
        "id": "PROC-01",
        "module": "Lettres RGPD / Loi 2004-63",
        "purpose": "Génération locale et suivi d'exercice des droits (Art. 15-21, Loi 2004-63)",
        "legal_basis": "Consentement explicite & obligation légale",
        "data_categories": "Nom d'usage, email destinataire DPO, empreinte SHA-256 de preuve",
        "retention": "Jusqu'à clôture + purge manuelle à la demande",
    },
    {
        "id": "PROC-02",
        "module": "Signalements & Preuves",
        "purpose": "Constitution de dossiers d'escalade (usurpation, fraude, harcèlement)",
        "legal_basis": "Intérêt légitime de protection de la personne / Consentement",
        "data_categories": "Métadonnées de preuve, URL, hash SHA-256, texte validé par l'utilisateur",
        "retention": "30 jours par défaut ou suppression immédiate",
    },
    {
        "id": "PROC-03",
        "module": "Analyseur de Formulaires & Extension",
        "purpose": "Audit structurel de minimisation et détection de dark patterns",
        "legal_basis": "Consentement / Minimisation stricte (0 valeur saisie collectée)",
        "data_categories": "Uniquement noms/labels de champs HTML (FR-F10 : aucune valeur saisie)",
        "retention": "Historique anonymisable / effaçable",
    },
    {
        "id": "PROC-04",
        "module": "Tuteur Vie Privée",
        "purpose": "Évaluation des compétences et apprentissage adaptatif",
        "legal_basis": "Exécution du service éducatif",
        "data_categories": "Scores par thème, badges, charte personnelle",
        "retention": "Durée du compte",
    },
    {
        "id": "PROC-05",
        "module": "Simulation Phishing",
        "purpose": "Entraînement consenti à la détection du phishing",
        "legal_basis": "Consentement dédié révocable + majorité >= 18 + protocole signé (FR-P15)",
        "data_categories": "Statut événementiel (ouvert/cliqué/signalé) — zéro collecte sur la landing page",
        "retention": "Suppression instantanée via bouton Stop & Purge (FR-P14)",
    },
    {
        "id": "PROC-06",
        "module": "Inspecteur de Fraude",
        "purpose": "Évaluation du risque d'un message suspect",
        "legal_basis": "Consentement (mode Ne pas conserver activé par défaut)",
        "data_categories": "Verdict sans texte brut si do_not_keep=true",
        "retention": "0 jour en mode do_not_keep",
    },
]

LEGAL_MAPPING = [
    {"framework": "RGPD (UE 2016/679)", "articles": "Art. 5 (Minimisation), Art. 15-21 (Droits), Art. 35 (DPIA)", "status": "Conforme"},
    {"framework": "Loi organique tunisienne 2004-63", "articles": "Protection des données personnelles & saisine INPDP", "status": "Conforme"},
    {"framework": "Décret-loi 2022-54 (Tunisie)", "articles": "Lutte contre les infractions liées aux systèmes d'information", "status": "Référencé (Signalements & Fraude)"},
    {"framework": "Copyright & Ressources Tuteur (FR-T13)", "articles": "Liens et intégrations officielles avec sources et dates", "status": "Conforme"},
]


class SignGateRequest(BaseModel):
    signer_name: str
    status: str = "signed"
    notes: str = ""


async def _ensure_gates_seeded(db: AsyncSession) -> list[ComplianceGate]:
    res = await db.execute(select(ComplianceGate).order_by(ComplianceGate.id))
    rows = res.scalars().all()
    if not rows:
        now = datetime.now(timezone.utc)
        for gid, title, owner, status, signer, path, notes in DEFAULT_GATES:
            db.add(
                ComplianceGate(
                    id=gid,
                    title=title,
                    owner=owner,
                    status=status,
                    signed_by=signer,
                    signed_at=now if status in ("signed", "verified") else None,
                    artifact_path=path,
                    notes=notes,
                )
            )
        await db.commit()
        res = await db.execute(select(ComplianceGate).order_by(ComplianceGate.id))
        rows = res.scalars().all()
    return rows


@router.get("/overview")
async def compliance_overview(db: AsyncSession = Depends(get_db)):
    gates = await _ensure_gates_seeded(db)
    return {
        "no_real_data_before_gate_ok": all(g.status in ("signed", "verified") for g in gates if g.id in ("G1", "G2", "G3", "G4")),
        "simulation_ethics_signed": any(g.id == "G9" and g.status == "signed" for g in gates),
        "gates": [
            {
                "id": g.id,
                "title": g.title,
                "owner": g.owner,
                "status": g.status,
                "signed_by": g.signed_by,
                "signed_at": g.signed_at.isoformat() if g.signed_at else None,
                "artifact_path": g.artifact_path,
                "notes": g.notes,
            }
            for g in gates
        ],
        "processing_register": PROCESSING_REGISTER,
        "legal_mapping": LEGAL_MAPPING,
    }


@router.post("/gates/{gate_id}/sign")
async def sign_compliance_gate(
    gate_id: str,
    body: SignGateRequest,
    user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_gates_seeded(db)
    res = await db.execute(select(ComplianceGate).where(ComplianceGate.id == gate_id))
    gate = res.scalar_one_or_none()
    if not gate:
        raise HTTPException(status_code=404, detail="Gate not found")
    gate.status = body.status
    gate.signed_by = body.signer_name
    gate.signed_at = datetime.now(timezone.utc)
    if body.notes:
        gate.notes = body.notes
    await log_audit(db, actor_id=user.id, action="c8.gate_signed", resource_type="compliance_gate", resource_id=gate_id, metadata={"status": body.status})
    await db.commit()
    return {"id": gate.id, "status": gate.status, "signed_by": gate.signed_by}
