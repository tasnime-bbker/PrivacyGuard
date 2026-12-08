"use client";

import { useState, type FormEvent } from "react";
import { Button, Field, Input, MessageBar, MessageBarBody, Textarea } from "@fluentui/react-components";
import { ArrowDownRegular } from "@fluentui/react-icons/svg/arrow-down";
import { LockClosedRegular } from "@fluentui/react-icons/svg/lock-closed";
import { MailRegular } from "@fluentui/react-icons/svg/mail";
import { SearchRegular } from "@fluentui/react-icons/svg/search";
import { ShieldCheckmarkRegular } from "@fluentui/react-icons/svg/shield-checkmark";
import Link from "next/link";
import { AppShell, useAccountStatus } from "../../components/AppShell";
import styles from "./tools.module.css";

type Notice = { intent: "success" | "warning" | "error"; message: string };
type Inspection = {
  links: { host: string; url: string; flags: string[]; reputation: "known_domain" | "unknown" }[];
};

const signalLabels: Record<string, string> = {
  credentials_in_url: "Credentials in URL",
  unencrypted_url: "Unencrypted HTTP",
  invalid_host: "Invalid host",
  internationalized_or_mixed_script_host: "Internationalized or mixed-script domain",
  resembles_known_brand: "Resembles a known brand",
};

function signalLabel(flag: string) {
  return signalLabels[flag] ?? flag.replaceAll("_", " ");
}

function InspectionResults({ result }: { result: Inspection }) {
  return (
    <section className={styles.report} aria-labelledby="inspection-results-title">
      <div className={styles.reportHeading}>
        <h3 id="inspection-results-title">Inspection results</h3>
        <span>{result.links.length} {result.links.length === 1 ? "link" : "links"}</span>
      </div>
      {result.links.length === 0 ? (
        <p className={styles.emptyResults}>No HTTP or HTTPS links found.</p>
      ) : (
        <ul className={styles.links} aria-label="Extracted links">
          {result.links.map((link) => (
            <li key={link.url}>
              <div className={styles.linkHeading}>
                <strong>{link.host || "Unrecognized host"}</strong>
                <span>{link.reputation === "known_domain" ? "Known domain" : "Unknown domain"}</span>
              </div>
              <code>{link.url}</code>
              {link.flags.length > 0 && (
                <ul className={styles.signals} aria-label="Link signals">
                  {link.flags.map((flag) => <li key={flag}>{signalLabel(flag)}</li>)}
                </ul>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function MessageInspector() {
  const account = useAccountStatus();
  const needsAccount = account?.enabled && (!account.signed_in || !account.verified);
  const [text, setText] = useState("");
  const [result, setResult] = useState<Inspection>();
  const [error, setError] = useState("");
  const [inspecting, setInspecting] = useState(false);
  const canInspect = Boolean(text.trim());

  async function inspect(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (needsAccount || inspecting || !canInspect) return;
    setError("");
    setResult(undefined);
    setInspecting(true);
    try {
      const response = await fetch("/api/safe-inspect", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ kind: "text", content: text }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error?.message || "Could not inspect the message.");
      setResult(data);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not inspect the message.");
    } finally {
      setInspecting(false);
    }
  }

  return (
    <section className={`${styles.card} tool-anchor`} id="message-inspection" aria-labelledby="message-inspection-title" tabIndex={-1}>
      <header className={styles.cardHeading}>
        <span className={styles.toolIcon}><MailRegular aria-hidden="true" /></span>
        <div>
          <h2 id="message-inspection-title">Message inspector</h2>
          <p>Check links for warning signs like lookalike domains and unencrypted HTTP.</p>
        </div>
      </header>
      <div className={styles.cardBody}>
        <form className={styles.form} onSubmit={inspect} aria-busy={inspecting}>
          <Field label="Message text">
            <Textarea
              className={styles.messageInput}
              value={text}
              onChange={(_, data) => setText(data.value)}
              placeholder="Paste a message or a link"
              resize="vertical"
              disabled={inspecting}
            />
          </Field>

          <div className={styles.actions}>
            {needsAccount ? (
              <Link className={styles.accountAction} href="/account">
                {account.signed_in ? "Verify email to inspect" : "Sign in to inspect"}
              </Link>
            ) : (
              <Button className={styles.primaryAction} icon={<SearchRegular />} appearance="primary"
                type="submit" disabled={inspecting || !canInspect}>
                {inspecting ? "Inspecting…" : "Inspect message"}
              </Button>
            )}
            <span className={styles.inlineNote}><ShieldCheckmarkRegular aria-hidden="true" /> Links are inspected as text.</span>
          </div>
        </form>
        {error && <MessageBar intent="error"><MessageBarBody>{error}</MessageBarBody></MessageBar>}
        <div aria-live="polite">{result && <InspectionResults result={result} />}</div>
      </div>
    </section>
  );
}

function PasswordBreachCheck() {
  const [password, setPassword] = useState("");
  const [checking, setChecking] = useState(false);
  const [notice, setNotice] = useState<Notice>();

  async function checkPassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!password || checking) return;
    if (!window.isSecureContext || !window.crypto?.subtle) {
      setNotice({ intent: "error", message: "Open PrivacyGuard over HTTPS or on localhost to check a password." });
      return;
    }
    setChecking(true);
    setNotice(undefined);
    const bytes = new TextEncoder().encode(password);
    setPassword("");
    try {
      const digest = await crypto.subtle.digest("SHA-1", bytes).finally(() => { bytes.fill(0); });
      const hash = Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("").toUpperCase();
      const response = await fetch(`https://api.pwnedpasswords.com/range/${hash.slice(0, 5)}`, {
        headers: { "Add-Padding": "true" }, credentials: "omit", referrerPolicy: "no-referrer",
      });
      if (!response.ok) throw new Error("Could not check password.");
      const match = (await response.text()).split(/\r?\n/).map((line) => line.split(":"))
        .find(([suffix]) => suffix === hash.slice(5));
      const count = Number(match?.[1] ?? 0);
      setNotice(count > 0
        ? { intent: "warning", message: `Found in ${count.toLocaleString()} breach entries.` }
        : { intent: "success", message: "No matches in Pwned Passwords." });
    } catch {
      setNotice({ intent: "error", message: "The password check is unavailable." });
    } finally {
      setChecking(false);
    }
  }

  return (
    <section className={`${styles.card} tool-anchor`} id="password-check" aria-labelledby="password-check-title" tabIndex={-1}>
      <header className={styles.cardHeading}>
        <span className={`${styles.toolIcon} ${styles.passwordIcon}`}><LockClosedRegular aria-hidden="true" /></span>
        <div>
          <h2 id="password-check-title">Password breach check</h2>
          <p>See whether a password appears in known breaches.</p>
        </div>
      </header>
      <div className={styles.cardBody}>
        <form className={styles.form} onSubmit={checkPassword} aria-busy={checking}>
          <Field label="Password">
            <Input size="large" type="password" autoComplete="off" value={password}
              onChange={(_, data) => setPassword(data.value)} disabled={checking} />
          </Field>
          <Button className={styles.passwordAction} icon={<LockClosedRegular />} appearance="outline"
            type="submit" disabled={!password || checking}>
            {checking ? "Checking…" : "Check password"}
          </Button>
        </form>
        {notice && <MessageBar intent={notice.intent}><MessageBarBody>{notice.message}</MessageBarBody></MessageBar>}
        <div className={styles.privacyNote}>
          <ShieldCheckmarkRegular aria-hidden="true" />
          <p>Your browser shares only a five-character prefix of the password hash with Pwned Passwords.</p>
        </div>
      </div>
    </section>
  );
}

export default function ToolsPage() {
  return (
    <AppShell>
      <main className={styles.main}>
        <header className={styles.hero}>
          <div>
            <h1>Security tools</h1>
            <p>Inspect a suspicious message or check if a password has been exposed.</p>
          </div>
          <nav className={styles.toolNav} aria-label="Security tools on this page">
            <a href="#message-inspection"><MailRegular aria-hidden="true" /> Message inspector <ArrowDownRegular aria-hidden="true" /></a>
            <a href="#password-check"><LockClosedRegular aria-hidden="true" /> Password breach check <ArrowDownRegular aria-hidden="true" /></a>
          </nav>
        </header>
        <div className={styles.toolGrid}>
          <MessageInspector />
          <PasswordBreachCheck />
        </div>
      </main>
    </AppShell>
  );
}
