"use client";

import { useEffect, useState } from "react";
import { Button, Field, Input, MessageBar } from "@fluentui/react-components";
import { AppShell } from "../../components/AppShell";

type AccountStatus = { enabled: boolean; signed_in?: boolean; verified?: boolean; email?: string; requires_totp?: boolean; age_verified?: boolean; role?: string };
type Scan = { id: string; created_at: string; expires_at: string; archive_state: string };
type ScanJobs = { jobs: { id: string; state: string; interval_seconds: number }[]; history: { scan_id: string; finished: number; changed: number }[] };
type Mode = "login" | "signup" | "verify-email" | "recover" | "reset-password";

async function auth<T>(route: string, body?: Record<string, string>): Promise<T> {
  const response = await fetch(`/api/auth/${route}`, body ? {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  } : undefined);
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(data.error?.message || "Authentication could not be completed.");
  }
  return response.json();
}

export default function AccountPage() {
  const [account, setAccount] = useState<AccountStatus>();
  const [mode, setMode] = useState<Mode>("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [factor, setFactor] = useState<{ id: string; uri?: string }>();
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [scans, setScans] = useState<Scan[]>([]);
  const [jobs, setJobs] = useState<ScanJobs>();
  const [admin, setAdmin] = useState<{ active_scans: number; archive_failures: number }>();

  async function loadAccount() {
    const status = await auth<AccountStatus>("status");
    setAccount(status);
    if (status.requires_totp) {
      const { factors } = await auth<{ factors: { id: string; status: string }[] }>("totp");
      setFactor(factors.find((item) => item.status === "verified"));
    }
  }

  useEffect(() => { void loadAccount().catch((reason: Error) => setError(reason.message)); }, []);
  useEffect(() => {
    if (!account?.verified || account.requires_totp) return;
    fetch("/api/me/scans").then((response) => response.ok && response.json()).then((data) => { if (data) setScans(data.scans); }).catch(() => {});
    fetch("/api/jobs").then((response) => response.ok && response.json()).then((data) => { if (data) setJobs(data); }).catch(() => {});
    if (account.role === "admin") fetch("/api/admin/summary").then((response) => response.ok && response.json()).then((data) => { if (data) setAdmin(data); }).catch(() => {});
  }, [account]);

  async function perform(operation: () => Promise<void>) {
    setError("");
    setMessage("");
    setBusy(true);
    try { await operation(); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Authentication could not be completed."); }
    finally { setBusy(false); }
  }

  const hasPassword = mode === "login" || mode === "signup" || mode === "reset-password";
  const hasCode = mode === "verify-email" || mode === "reset-password";
  const labels: Record<Mode, string> = { login: "Sign in", signup: "Create account", "verify-email": "Verify email", recover: "Send recovery code", "reset-password": "Set new password" };

  return <AppShell><main><div className="page-grid"><section>
    <h1 className="check-title">Your account</h1>
    {error && <MessageBar intent="error">{error}</MessageBar>}
    {message && <MessageBar intent="success">{message}</MessageBar>}
    {account && !account.enabled && <p>Account sign-in is disabled in local development.</p>}
    {account?.enabled && !account.signed_in && <form onSubmit={(event) => {
      event.preventDefault();
      void perform(async () => {
        await auth(mode, { email, ...(hasPassword && { password }), ...(hasCode && { code }) });
        setPassword("");
        setCode("");
        if (mode === "signup") { setMode("verify-email"); setMessage("Check your email for the verification code."); }
        else if (mode === "recover") { setMode("reset-password"); setMessage("Check your email for the recovery code."); }
        else if (mode === "reset-password") { setMode("login"); setMessage("Your password was updated."); }
        else await loadAccount();
      });
    }}>
      <div className="ledger">
        <Field label="Email"><Input type="email" autoComplete="email" required value={email} onChange={(_, data) => setEmail(data.value)} /></Field>
        {hasPassword && <Field label="Password"><Input type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} required value={password} onChange={(_, data) => setPassword(data.value)} /></Field>}
        {hasCode && <Field label="Email code"><Input inputMode="numeric" autoComplete="one-time-code" required value={code} onChange={(_, data) => setCode(data.value)} /></Field>}
      </div>
      <Button appearance="primary" type="submit" disabled={busy}>{labels[mode]}</Button>{" "}
      {mode !== "login" && <Button onClick={() => setMode("login")}>Sign in</Button>}{" "}
      {mode === "login" && <><Button onClick={() => setMode("signup")}>Create account</Button>{" "}<Button onClick={() => setMode("verify-email")}>Enter verification code</Button>{" "}<Button onClick={() => setMode("recover")}>Forgot password</Button></>}
    </form>}
    {account?.signed_in && <>
      <p>{account.email}</p>
      <p>Age verification {account.age_verified ? "verified" : "pending"}</p>
      {account.verified && !account.requires_totp && !factor && <Button disabled={busy} onClick={() => void perform(async () => setFactor(await auth("totp", {})))}>Set up two-factor authentication</Button>}
      {factor && <form onSubmit={(event) => {
        event.preventDefault();
        void perform(async () => {
          await auth("totp/verify", { factor_id: factor.id, code });
          setFactor(undefined);
          setCode("");
          await loadAccount();
        });
      }}>
        {factor.uri && <p><a href={factor.uri}>Open in your authenticator app</a></p>}
        <Field label="Authenticator code"><Input inputMode="numeric" autoComplete="one-time-code" required value={code} onChange={(_, data) => setCode(data.value)} /></Field>
        <Button appearance="primary" type="submit" disabled={busy}>Verify code</Button>
      </form>}
      {account.verified && !account.requires_totp && <p><a href="/check">Start a self-check</a></p>}
      {account.verified && !account.requires_totp && <p><a href="/api/me/export">Export my account data</a></p>}
      {scans.length > 0 && <div className="ledger"><h2>Archived scans</h2>{scans.map((scan) => <p key={scan.id}>
        {new Date(scan.created_at).toLocaleDateString()} · {scan.archive_state} · expires {new Date(scan.expires_at).toLocaleDateString()}{" "}
        {scan.archive_state === "complete" && <a href={`/api/results/${scan.id}/json`}>Export JSON</a>}
      </p>)}</div>}
      {jobs && <section><h2>Scheduled scans</h2>
        <Button disabled={busy} onClick={() => void perform(async () => {
          const sessionId = window.sessionStorage.getItem("privacyGuardSession");
          if (!sessionId) throw new Error("Complete a self-check and confirm profiles first.");
          const response = await fetch("/api/jobs", { method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ session_id: sessionId, interval_days: 30 }) });
          if (!response.ok) throw new Error("The scan could not be scheduled.");
          await loadAccount();
        })}>Repeat this scan every 30 days</Button>
        {jobs.jobs.map((job) => <p key={job.id}>{job.state}{" "}<Button disabled={busy || job.state === "canceled"} onClick={() => void perform(async () => {
          const response = await fetch(`/api/jobs/${job.id}`, { method: "DELETE" });
          if (!response.ok) throw new Error("The job could not be canceled.");
          await loadAccount();
        })}>Cancel schedule</Button></p>)}
        {jobs.history.map((run) => <p key={run.scan_id}>{new Date(run.finished * 1000).toLocaleDateString()} · {run.changed ? "Changes detected" : "Scan completed"}</p>)}
      </section>}
      {admin && <section><h2>Administration</h2><p>Active scans {admin.active_scans}</p><p>Archive failures {admin.archive_failures}</p></section>}
      <Button disabled={busy} onClick={() => void perform(async () => {
        await auth("logout", {});
        window.location.assign("/account");
      })}>Sign out</Button>
      {account.verified && !account.requires_totp && <Button disabled={busy} onClick={() => void perform(async () => {
        if (!window.confirm("Permanently delete your account and cloud scan data? Local files on this device will remain.")) return;
        const response = await fetch("/api/me/data", { method: "DELETE" });
        if (!response.ok) throw new Error("Account data could not be deleted.");
        window.location.assign("/account");
      })}>Delete my account data</Button>}
    </>}
  </section></div></main></AppShell>;
}
