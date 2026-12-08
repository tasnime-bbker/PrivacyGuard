"use client";

import { useEffect, useState, type FormEvent } from "react";
import { Button, MessageBar } from "@fluentui/react-components";
import { ArrowRightRegular } from "@fluentui/react-icons/svg/arrow-right";
import { GlobeSearchRegular } from "@fluentui/react-icons/svg/globe-search";
import { LockClosedRegular } from "@fluentui/react-icons/svg/lock-closed";
import { MailRegular } from "@fluentui/react-icons/svg/mail";
import { ShieldCheckmarkRegular } from "@fluentui/react-icons/svg/shield-checkmark";
import Link from "next/link";
import { AppShell, SelfCheckOnly, type AccountStatus } from "../../components/AppShell";
import styles from "./account.module.css";

type Scan = { id: string; created_at: string; expires_at: string; archive_state: string };
type ScanJobs = { jobs: { id: string; state: string; interval_seconds: number }[]; history: { scan_id: string; finished: number; changed: number }[] };
type Mode = "login" | "signup" | "recover" | "reset-password";
type PendingAction = "form" | "google" | "account";

const accessModes: Record<Mode, { title: string; description?: string; submit: string; pending: string }> = {
  login: { title: "Sign in to PrivacyGuard", submit: "Sign in", pending: "Signing in…" },
  signup: {
    title: "Create your account",
    description: "We’ll send a confirmation link to your email.",
    submit: "Create account",
    pending: "Creating account…",
  },
  recover: {
    title: "Recover your account",
    description: "We’ll send a recovery code to the email on your account.",
    submit: "Send recovery code",
    pending: "Sending code…",
  },
  "reset-password": {
    title: "Set a new password",
    description: "Enter your recovery code and choose a new password.",
    submit: "Set new password",
    pending: "Updating password…",
  },
};

async function auth<T>(route: string, body?: Record<string, string>): Promise<T> {
  const response = await fetch(`/api/auth/${route}`, body ? {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  } : { cache: "no-store" });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(data.error?.message || "Authentication could not be completed.");
  }
  return response.json();
}

export default function AccountPage() {
  const [account, setAccount] = useState<AccountStatus>();
  const [googleEnabled, setGoogleEnabled] = useState(false);
  const [mode, setMode] = useState<Mode>("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState<PendingAction | null>(null);
  const busy = pending !== null;
  const [scans, setScans] = useState<Scan[] | "unavailable" | null>(null);
  const [jobs, setJobs] = useState<ScanJobs>();
  const [admin, setAdmin] = useState<{ active_scans: number; archive_failures: number }>();

  async function loadAccount() {
    setAccount(await auth<AccountStatus>("status"));
  }

  useEffect(() => {
    const url = new URL(window.location.href);
    const confirmation = url.searchParams.get("confirmation");
    if (confirmation === "signin") {
      setMessage("Sign in with your email and password to continue.");
    } else if (confirmation === "failed") {
      setError("This confirmation link could not be completed. If your email is already confirmed, sign in.");
    }
    if (url.searchParams.get("google") === "failed") {
      setError("Google sign-in could not finish. Try again.");
      url.searchParams.delete("google");
    }
    if (url.searchParams.has("confirmation")) url.searchParams.delete("confirmation");
    if (url.href !== window.location.href) {
      window.history.replaceState(window.history.state, "", url);
    }
    void loadAccount().catch((reason: Error) => setError(reason.message));
  }, []);
  useEffect(() => {
    if (!account?.enabled || account.signed_in) return;
    void auth<{ google: boolean }>("providers").then(({ google }) => setGoogleEnabled(google)).catch(() => {});
  }, [account?.enabled, account?.signed_in]);
  useEffect(() => {
    if (!account?.verified) return;
    const controller = new AbortController();
    fetch("/api/me/scans", { signal: controller.signal }).then(async (response) => {
      if (!response.ok) throw new Error("Archived scans could not be loaded.");
      const data: { scans: Scan[] } = await response.json();
      if (!controller.signal.aborted) setScans(data.scans);
    }).catch(() => { if (!controller.signal.aborted) setScans("unavailable"); });
    fetch("/api/jobs", { signal: controller.signal })
      .then((response) => response.ok && response.json())
      .then((data) => { if (data && !controller.signal.aborted) setJobs(data); }).catch(() => {});
    if (account.role === "admin") fetch("/api/admin/summary", { signal: controller.signal })
      .then((response) => response.ok && response.json())
      .then((data) => { if (data && !controller.signal.aborted) setAdmin(data); }).catch(() => {});
    return () => controller.abort();
  }, [account]);

  async function perform(operation: () => Promise<void>, action: PendingAction = "account") {
    if (busy) return;
    setError("");
    setMessage("");
    setPending(action);
    try { await operation(); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Authentication could not be completed."); }
    finally { setPending(null); }
  }

  const hasPassword = mode === "login" || mode === "signup" || mode === "reset-password";
  const hasCode = mode === "reset-password";
  const isEntryMode = mode === "login" || mode === "signup";
  const view = accessModes[mode];

  function changeMode(nextMode: Mode) {
    if (nextMode === mode) return;
    setMode(nextMode);
    setPassword("");
    setShowPassword(false);
    setCode("");
    setError("");
    setMessage("");
  }

  function submitCredentials(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void perform(async () => {
      const result = await auth<{ verification_required?: boolean }>(mode, {
        email: email.trim(),
        ...(hasPassword && { password }),
        ...(hasCode && { code }),
      });
      switch (mode) {
        case "signup":
          changeMode("login");
          if (result.verification_required === false) await loadAccount();
          else setMessage("Check your email and open the confirmation link to finish signing up.");
          break;
        case "recover":
          changeMode("reset-password");
          break;
        case "reset-password":
          changeMode("login");
          setMessage("Your password was updated. Sign in with your new password.");
          break;
        default:
          setPassword("");
          setShowPassword(false);
          setCode("");
          await loadAccount();
      }
    }, "form");
  }

  if (!account?.signed_in) {
    return <AppShell accountStatus={account ?? null}><main className={styles.main}>
      <div className={styles.accessLayout}>
        <section className={styles.formPanel} aria-labelledby="account-access-title">
          <div className={styles.formContent}>
            {account?.enabled && isEntryMode && <div className={styles.modeSelector} role="group" aria-label="Account access">
              <button type="button" aria-pressed={mode === "login"} disabled={busy} onClick={() => changeMode("login")}>Sign in</button>
              <button type="button" aria-pressed={mode === "signup"} disabled={busy} onClick={() => changeMode("signup")}>Create account</button>
            </div>}
            {account?.enabled && !isEntryMode && <button type="button" className={styles.textButton} disabled={busy} onClick={() => changeMode("login")}>Back to sign in</button>}
            <header className={styles.formHeading}>
              <h1 id="account-access-title">{account?.enabled ? view.title : "Your account"}</h1>
              {account?.enabled && view.description && <p>{view.description}</p>}
            </header>
            {error && <MessageBar intent="error">{error}</MessageBar>}
            {message && <MessageBar intent="success">{message}</MessageBar>}
            {!account && (error
              ? <Button disabled={busy} onClick={() => void perform(loadAccount)}>Try again</Button>
              : <p role="status">Loading account…</p>)}
            {account && !account.enabled && <p>Account sign-in is disabled in local development.</p>}
            {account?.enabled && <>
              {isEntryMode && googleEnabled && <>
                <Button className={styles.googleButton} appearance="outline" size="large" disabled={busy} onClick={() => void perform(async () => {
                  const { url } = await auth<{ url: string }>("google/start", {});
                  window.location.assign(url);
                }, "google")}>{pending === "google" ? "Opening Google…" : "Sign in with Google"}</Button>
                <div className={styles.divider}>or use email</div>
              </>}
              <form className={styles.form} aria-label={view.title} aria-busy={busy} onSubmit={submitCredentials}>
                <div className={styles.field}>
                  <label htmlFor="account-email">Email address</label>
                  <input id="account-email" name="email" type="email" autoComplete={mode === "login" ? "username" : "email"} required disabled={busy} value={email} onChange={(event) => setEmail(event.target.value)} />
                </div>
                {hasCode && <div className={styles.field}>
                  <label htmlFor="account-code">Recovery code</label>
                  <input id="account-code" name="code" autoComplete="one-time-code" inputMode="numeric" pattern="[0-9]{6,10}" maxLength={10} required disabled={busy} value={code} onChange={(event) => setCode(event.target.value)} />
                </div>}
                {hasPassword && <div className={styles.field}>
                  <label htmlFor="account-password">{mode === "reset-password" ? "New password" : "Password"}</label>
                  <div className={styles.passwordInput}>
                    <input id="account-password" name="password" type={showPassword ? "text" : "password"} autoComplete={mode === "login" ? "current-password" : "new-password"} aria-describedby={mode === "login" ? undefined : "account-password-hint"} minLength={8} maxLength={128} required disabled={busy} value={password} onChange={(event) => setPassword(event.target.value)} />
                    <button type="button" className={styles.passwordToggle} aria-label={showPassword ? "Hide password" : "Show password"} disabled={busy} onClick={() => setShowPassword(!showPassword)}>
                      {showPassword ? "Hide" : "Show"}
                    </button>
                  </div>
                  {mode !== "login" && <span id="account-password-hint" className={styles.fieldHint}>Use at least 8 characters.</span>}
                </div>}
                <Button className={styles.submit} appearance="primary" size="large" type="submit" disabled={busy}>
                  {pending === "form" ? view.pending : view.submit}
                </Button>
              </form>
              {mode === "login" && <div className={styles.accountLinks}>
                <button type="button" className={styles.textButton} disabled={busy} onClick={() => changeMode("recover")}>Forgot password?</button>
              </div>}
            </>}
          </div>
        </section>
        <aside className={styles.toolkit} aria-labelledby="account-toolkit-title">
          <div>
            <div className={styles.toolkitMark}><ShieldCheckmarkRegular aria-hidden="true" /></div>
            <h2 id="account-toolkit-title">Your personal security toolkit.</h2>
            <ul className={styles.toolkitList}>
              <SelfCheckOnly><li><GlobeSearchRegular aria-hidden="true" /> Exposure self-check</li></SelfCheckOnly>
              <li><MailRegular aria-hidden="true" /> Message inspector</li>
              <li><LockClosedRegular aria-hidden="true" /> Password breach check</li>
            </ul>
          </div>
          <Link className={styles.toolkitLink} href="/#toolkit">Explore the toolkit <ArrowRightRegular aria-hidden="true" /></Link>
        </aside>
      </div>
    </main></AppShell>;
  }

  return (
    <AppShell accountStatus={account}>
      <main className={styles.dashboard}>
        <section className={styles.dashboardHero} aria-labelledby="account-title">
          <div className={styles.dashboardIntro}>
            <div className={styles.toolkitMark}><ShieldCheckmarkRegular aria-hidden="true" /></div>
            <h1 id="account-title">Your account</h1>
            {account.verified ? <>
              <p>Review your public exposure and confirm the profiles you control.</p>
              <Link className={styles.dashboardAction} href="/check">
                Start a self-check <ArrowRightRegular aria-hidden="true" />
              </Link>
            </> : <p>Open the confirmation link in your email to use Self-check and Results.</p>}
          </div>

          <div className={styles.accountDetails}>
            <div className={styles.panelHeading}>
              <h2>Account details</h2>
              <Button appearance="outline" disabled={busy} onClick={() => void perform(async () => {
                await auth("logout", {});
                window.location.assign("/account");
              })}>Sign out</Button>
            </div>
            <dl className={styles.accountFacts}>
              <div className={styles.accountEmail}>
                <dt>Email address</dt>
                <dd>{account.email}</dd>
              </div>
              <div>
                <dt>Email confirmation</dt>
                <dd className={styles.accountState} data-verified={account.verified === true}>
                  {account.verified ? "Verified" : "Pending"}
                </dd>
              </div>
              <div>
                <dt>Age verification</dt>
                <dd className={styles.accountState} data-verified={account.age_verified === true}>
                  {account.age_verified ? "Verified" : "Pending"}
                </dd>
              </div>
            </dl>
          </div>
        </section>

        {error && <MessageBar intent="error">{error}</MessageBar>}
        {message && <MessageBar intent="success">{message}</MessageBar>}

        {account.verified && <div className={styles.dashboardPanels}>
          <section className={styles.dashboardPanel} aria-labelledby="archived-scans-title">
            <div className={styles.panelHeading}><h2 id="archived-scans-title">Archived scans</h2></div>
            {scans === null && <p className={styles.archiveNotice} role="status">Loading archived scans…</p>}
            {scans === "unavailable" && <p className={styles.archiveNotice}>Archived scans could not be loaded.</p>}
            {Array.isArray(scans) && (scans.length ? <ul className={styles.accountRows}>
              {scans.map((scan) => <li key={scan.id}>
                <div className={styles.rowDetails}>
                  <time dateTime={scan.created_at}>
                    {new Date(scan.created_at).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })}
                  </time>
                  <span className={styles.rowMeta}>
                    <span className={styles.archiveState}>{scan.archive_state === "complete" ? "Ready" : scan.archive_state.replace(/_/g, " ")}</span>
                    {" · Expires "}
                    <time dateTime={scan.expires_at}>{new Date(scan.expires_at).toLocaleDateString()}</time>
                  </span>
                </div>
                {scan.archive_state === "complete" && <a className={styles.accountLink} href={`/api/results/${encodeURIComponent(scan.id)}/json`}>
                  Export JSON <ArrowRightRegular aria-hidden="true" />
                </a>}
              </li>)}
            </ul> : <div className={styles.archiveNotice}>
              <strong>No archived scans yet.</strong>
              <p>Scans you save to your account will appear here.</p>
            </div>)}
          </section>

          <section className={styles.dashboardPanel} aria-labelledby="account-data-title">
            <div className={styles.panelHeading}><h2 id="account-data-title">Account data</h2></div>
            <div className={styles.accountData}>
              <div>
                <a className={styles.accountLink} href="/api/me/export">
                  Export my account data <ArrowRightRegular aria-hidden="true" />
                </a>
                <p>Download your account details and archived scans.</p>
              </div>
              <div className={styles.deleteData}>
                <Button appearance="subtle" className={styles.deleteButton} disabled={busy} onClick={() => void perform(async () => {
                  if (!window.confirm("Permanently delete your account and cloud scan data? Local files on this device will remain.")) return;
                  const response = await fetch("/api/me/data", { method: "DELETE" });
                  if (!response.ok) throw new Error("Account data could not be deleted.");
                  window.location.assign("/account");
                })}>Delete my account data</Button>
              </div>
            </div>
          </section>

          {jobs && <section className={styles.dashboardPanel} aria-labelledby="scheduled-scans-title">
            <div className={styles.panelHeading}><h2 id="scheduled-scans-title">Scheduled scans</h2></div>
            <div className={styles.scheduleActions}>
              <Button appearance="outline" disabled={busy} onClick={() => void perform(async () => {
                const sessionId = window.sessionStorage.getItem("privacyGuardSession");
                if (!sessionId) throw new Error("Complete a self-check and confirm profiles first.");
                const response = await fetch("/api/jobs", {
                  method: "POST", headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({ session_id: sessionId, interval_days: 30 }),
                });
                if (!response.ok) throw new Error("The scan could not be scheduled.");
                await loadAccount();
              })}>Repeat this scan every 30 days</Button>
            </div>
            {jobs.jobs.length > 0 && <ul className={styles.accountRows}>
              {jobs.jobs.map((job) => <li key={job.id}>
                <strong className={styles.archiveState}>{job.state}</strong>
                <Button appearance="outline" disabled={busy || job.state === "canceled"} onClick={() => void perform(async () => {
                  const response = await fetch(`/api/jobs/${encodeURIComponent(job.id)}`, { method: "DELETE" });
                  if (!response.ok) throw new Error("The job could not be canceled.");
                  await loadAccount();
                })}>Cancel schedule</Button>
              </li>)}
            </ul>}
            {jobs.history.length > 0 && <ul aria-label="Scan history" className={styles.accountRows}>
              {jobs.history.map((run) => <li key={run.scan_id}>
                <strong>{run.changed ? "Changes detected" : "Scan completed"}</strong>
                <span className={styles.rowMeta}>{new Date(run.finished * 1000).toLocaleDateString()}</span>
              </li>)}
            </ul>}
          </section>}

          {admin && <section className={styles.dashboardPanel} aria-labelledby="admin-title">
            <div className={styles.panelHeading}><h2 id="admin-title">Administration</h2></div>
            <dl className={styles.adminCounts}>
              <div><dt>Active scans</dt><dd>{admin.active_scans}</dd></div>
              <div><dt>Archive failures</dt><dd>{admin.archive_failures}</dd></div>
            </dl>
          </section>}
        </div>}
      </main>
    </AppShell>
  );
}
