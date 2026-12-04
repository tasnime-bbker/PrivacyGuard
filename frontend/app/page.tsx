import Link from "next/link";
import { ArrowRightRegular, ShieldCheckmarkRegular } from "@fluentui/react-icons";
import { AppShell } from "../components/AppShell";

export default function LandingPage() {
  return (
    <AppShell>
      <main className="landing-main">
        <section className="landing-copy">
          <p className="landing-kicker">PRIVACYGUARD / PERSONAL REVIEW</p>
          <h1>Know what the public web says about you.</h1>
          <p className="landing-description">Run a focused search for your own name and contact details. Review exact matches from public search results, then decide what needs attention.</p>
          <Link className="landing-action" href="/check">
            Start a self-check <ArrowRightRegular aria-hidden="true" />
          </Link>
          <div className="landing-assurance">
            <ShieldCheckmarkRegular aria-hidden="true" />
            <span>One identity per check. No profile crawling or candidate lists.</span>
          </div>
        </section>
        <aside className="landing-index" aria-label="Check scope">
          <div className="landing-index-heading"><span>CHECK SCOPE</span><span>01—03</span></div>
          <div className="landing-index-row"><span>01</span><strong>Your name</strong><span>Exact phrase</span></div>
          <div className="landing-index-row"><span>02</span><strong>Email address</strong><span>Exact phrase</span></div>
          <div className="landing-index-row"><span>03</span><strong>Phone number</strong><span>Exact phrase</span></div>
          <p>Searches use the details you enter and return public web results. OAuth account verification is not configured yet.</p>
        </aside>
      </main>
    </AppShell>
  );
}
