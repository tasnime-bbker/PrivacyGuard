"use client";

import Link from "next/link";
import { ArrowDownRegular } from "@fluentui/react-icons/svg/arrow-down";
import { ArrowRightRegular } from "@fluentui/react-icons/svg/arrow-right";
import { BookOpenLightbulbRegular } from "@fluentui/react-icons/svg/book-open-lightbulb";
import { GlobeSearchRegular } from "@fluentui/react-icons/svg/globe-search";
import { LockClosedRegular } from "@fluentui/react-icons/svg/lock-closed";
import { MailRegular } from "@fluentui/react-icons/svg/mail";
import { PuzzlePieceRegular } from "@fluentui/react-icons/svg/puzzle-piece";
import { ShieldCheckmarkRegular } from "@fluentui/react-icons/svg/shield-checkmark";
import { AppShell } from "../components/AppShell";
import { useI18n } from "@/lib/i18n";

export default function LandingPage() {
  const { tr } = useI18n();

  const tools = [
    {
      title: tr("Auto-vérification d'exposition", "Exposure self-check"),
      description: tr("Analysez vos résultats publics et profils sociaux.", "Review your public search results and social profiles."),
      href: "/check",
      icon: GlobeSearchRegular,
    },
    {
      title: tr("Espace Vie Privée (RGPD, Tuteur & Fraude)", "Privacy Hub (Rights, Forms, Tutor & Fraud)"),
      description: tr("Lettres RGPD, signalements, analyse de formulaires IA, Tuteur + Lab Phishing et Inspecteur de fraude.", "GDPR letters, reports, AI form analyzer, Tutor + Phishing Lab, and Fraud Inspector."),
      href: "/hub",
      icon: ShieldCheckmarkRegular,
    },
    {
      title: tr("Inspecteur de messages", "Message inspector"),
      description: tr("Vérifiez l'expéditeur et les liens d'un SMS ou email suspect.", "Review sender details and links in suspicious messages."),
      href: "/fraud",
      icon: MailRegular,
    },
    {
      title: tr("Vérification de mots de passe", "Password breach check"),
      description: tr("Vérifiez si un mot de passe apparaît dans des fuites connues.", "See whether a password appears in known breaches."),
      href: "/tools#password-check",
      icon: LockClosedRegular,
    },
  ];

  const modulesHighlights = [
    {
      title: tr("Tuteur & Entraînement Phishing", "Security tutor & Phishing lab"),
      description: tr("24 leçons, quiz diversifiés et 8 scénarios pratiques de phishing dans Tuteur.", "24 lessons, multi-question quizzes, and 8 interactive phishing scenarios inside Tutor."),
      icon: BookOpenLightbulbRegular,
    },
    {
      title: tr("Inspecteur de fraude multi-canaux", "Multi-channel fraud inspector"),
      description: tr("Analyse .eml/.msg, SMS, WhatsApp, D17/Flouci, BEC et plans d'urgence en mode sans rétention.", "Inspect .eml/.msg, SMS, WhatsApp, BEC and emergency playbooks with no-retention mode."),
      icon: ShieldCheckmarkRegular,
    },
    {
      title: tr("Extension navigateur", "Browser extension"),
      description: tr("Auditez les formulaires et outils de confidentialité directement depuis votre navigateur.", "Access form auditing and privacy tools from your browser."),
      icon: PuzzlePieceRegular,
    },
  ];

  return (
    <AppShell>
      <main className="landing-main">
        <section className="toolkit-hero" aria-labelledby="toolkit-title">
          <div className="landing-copy">
            <h1 id="toolkit-title">{tr("Votre boîte à outils sécurité & vie privée.", "Your personal security toolkit.")}</h1>
            <p className="landing-description">
              {tr(
                "Découvrez ce qui est public sur vous, inspectez les messages suspects, protégez vos formulaires et exercez vos droits.",
                "Find out what’s public about you, investigate suspicious messages, audit forms, and check whether a password has been exposed."
              )}
            </p>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 12 }}>
              <a className="landing-action" href="#toolkit">
                {tr("Explorer les outils", "Explore the toolkit")} <ArrowDownRegular aria-hidden="true" />
              </a>
              <Link className="landing-action" href="/hub" style={{ background: "var(--ink)" }}>
                {tr("Ouvrir l'Espace Vie Privée", "Open Privacy Hub")} <ArrowRightRegular aria-hidden="true" />
              </Link>
            </div>
          </div>

          <nav className="toolkit-panel" id="toolkit" aria-labelledby="tools-heading" tabIndex={-1}>
            <h2 id="tools-heading">{tr("Outils disponibles", "Available tools")}</h2>
            <ul>
              {tools.map(({ title, description, href, icon: Icon }) => (
                <li key={href}>
                  <Link className="toolkit-tool" href={href}>
                    <span className="toolkit-tool-icon"><Icon aria-hidden="true" /></span>
                    <span className="toolkit-tool-copy"><strong>{title}</strong><span>{description}</span></span>
                    <ArrowRightRegular className="toolkit-tool-arrow" aria-hidden="true" />
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
        </section>

        <section className="toolkit-roadmap" aria-labelledby="development-heading">
          <h2 id="development-heading">{tr("Écosystème PrivacyGuard", "PrivacyGuard Modules")}</h2>
          <ul className="toolkit-roadmap-grid">
            {modulesHighlights.map(({ title, description, icon: Icon }) => (
              <li key={title}>
                <Icon aria-hidden="true" />
                <h3>{title}</h3>
                <p>{description}</p>
              </li>
            ))}
          </ul>
        </section>
      </main>
    </AppShell>
  );
}
