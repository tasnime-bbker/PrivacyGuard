import Link from "next/link";
import { ArrowDownRegular } from "@fluentui/react-icons/svg/arrow-down";
import { ArrowRightRegular } from "@fluentui/react-icons/svg/arrow-right";
import { BookOpenLightbulbRegular } from "@fluentui/react-icons/svg/book-open-lightbulb";
import { GlobeSearchRegular } from "@fluentui/react-icons/svg/globe-search";
import { LockClosedRegular } from "@fluentui/react-icons/svg/lock-closed";
import { MailRegular } from "@fluentui/react-icons/svg/mail";
import { PuzzlePieceRegular } from "@fluentui/react-icons/svg/puzzle-piece";
import { ShieldCheckmarkRegular } from "@fluentui/react-icons/svg/shield-checkmark";
import { AppShell, SelfCheckOnly } from "../components/AppShell";

const tools = [
  { title: "Exposure self-check", description: "Review your public search results and social profiles.", href: "/check", icon: GlobeSearchRegular },
  { title: "Message inspector", description: "Review sender details and links in suspicious messages.", href: "/tools#message-inspection", icon: MailRegular },
  { title: "Password breach check", description: "See whether a password appears in known breaches.", href: "/tools#password-check", icon: LockClosedRegular },
];

const inDevelopment = [
  { title: "Security tutor", description: "Build practical security habits with guided lessons.", icon: BookOpenLightbulbRegular },
  { title: "Phishing simulations", description: "Practice spotting and responding to phishing in simulated scenarios.", icon: ShieldCheckmarkRegular },
  { title: "Browser extension", description: "Access privacy and safety tools from your browser.", icon: PuzzlePieceRegular },
];

export default function LandingPage() {
  return (
    <AppShell>
      <main className="landing-main">
        <section className="toolkit-hero" aria-labelledby="toolkit-title">
          <div className="landing-copy">
            <h1 id="toolkit-title">Your personal security toolkit.</h1>
            <p className="landing-description">Find out what’s public about you, investigate suspicious messages, and check whether a password has been exposed.</p>
            <a className="landing-action" href="#toolkit">
              Explore the toolkit <ArrowDownRegular aria-hidden="true" />
            </a>
          </div>

          <nav className="toolkit-panel" id="toolkit" aria-labelledby="tools-heading" tabIndex={-1}>
            <h2 id="tools-heading">Available tools</h2>
            <ul>
              {tools.map(({ title, description, href, icon: Icon }) => {
                const item = <li key={href}>
                  <Link className="toolkit-tool" href={href}>
                    <span className="toolkit-tool-icon"><Icon aria-hidden="true" /></span>
                    <span className="toolkit-tool-copy"><strong>{title}</strong><span>{description}</span></span>
                    <ArrowRightRegular className="toolkit-tool-arrow" aria-hidden="true" />
                  </Link>
                </li>;
                return href === "/check" ? <SelfCheckOnly key={href}>{item}</SelfCheckOnly> : item;
              })}
            </ul>
          </nav>
        </section>

        <section className="toolkit-roadmap" aria-labelledby="development-heading">
          <h2 id="development-heading">In development</h2>
          <ul className="toolkit-roadmap-grid">
            {inDevelopment.map(({ title, description, icon: Icon }) => (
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
