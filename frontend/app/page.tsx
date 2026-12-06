"use client";

import Link from "next/link";
import { ArrowRightRegular } from "@fluentui/react-icons/svg/arrow-right";
import { ShieldCheckmarkRegular } from "@fluentui/react-icons/svg/shield-checkmark";
import { AppShell } from "../components/AppShell";
import { useI18n } from "@/lib/i18n";

export default function LandingPage() {
  const { tr } = useI18n();

  return (
    <AppShell>
      <main className="landing-main">
        <section className="landing-copy">
          <p className="landing-kicker">{tr("PRIVACYGUARD / REVUE PERSONNELLE", "PRIVACYGUARD / PERSONAL REVIEW")}</p>
          <h1>{tr("Découvrez ce que le web public dit de vous.", "Know what the public web says about you.")}</h1>
          <p className="landing-description">
            {tr(
              "Lancez une recherche ciblée sur votre nom et vos coordonnées. Examinez les correspondances exactes et décidez quoi protéger.",
              "Run a focused search for your own name and contact details. Review exact matches from public search results, then decide what needs attention."
            )}
          </p>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 12 }}>
            <Link className="landing-action" href="/check">
              {tr("Démarrer une auto-vérification", "Start a self-check")} <ArrowRightRegular aria-hidden="true" />
            </Link>
            <Link className="landing-action" href="/hub" style={{ background: "var(--ink)" }}>
              {tr("Ouvrir l'Espace Vie Privée", "Open Privacy Hub")} <ArrowRightRegular aria-hidden="true" />
            </Link>
          </div>
          <div className="landing-assurance">
            <ShieldCheckmarkRegular aria-hidden="true" />
            <span>
              {tr(
                "Vérifiez uniquement vos propres informations et choisissez les comptes à examiner.",
                "Check your own details and choose which accounts to review."
              )}
            </span>
          </div>
        </section>
        <aside className="landing-index" aria-label={tr("Périmètre", "Check scope")}>
          <div className="landing-index-heading">
            <span>{tr("PÉRIMÈTRE", "CHECK SCOPE")}</span>
            <span>01—03</span>
          </div>
          <div className="landing-index-row">
            <span>01</span>
            <strong>{tr("Votre nom", "Your name")}</strong>
            <span>{tr("Phrase exacte", "Exact phrase")}</span>
          </div>
          <div className="landing-index-row">
            <span>02</span>
            <strong>{tr("Adresse email", "Email address")}</strong>
            <span>{tr("Phrase exacte", "Exact phrase")}</span>
          </div>
          <div className="landing-index-row">
            <span>03</span>
            <strong>{tr("Profils sociaux", "Social profiles")}</strong>
            <span>{tr("Votre sélection", "Your selection")}</span>
          </div>
        </aside>
      </main>
    </AppShell>
  );
}
