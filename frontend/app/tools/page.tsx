"use client";

import { useState } from "react";
import { Button, Field, Input, MessageBar, Textarea } from "@fluentui/react-components";
import { AppShell } from "../../components/AppShell";

type Inspection = { status: string; sender_domain: string; reply_domain: string; sender_flags: string[];
  reported_authentication: Record<string, string>; links: { url: string; flags: string[]; reputation: string }[] };

function encodeFile(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = reject;
    reader.onload = () => resolve(String(reader.result).slice(String(reader.result).indexOf(",") + 1));
    reader.readAsDataURL(file);
  });
}

export default function ToolsPage() {
  const [password, setPassword] = useState("");
  const [passwordStatus, setPasswordStatus] = useState("");
  const [text, setText] = useState("");
  const [file, setFile] = useState<File>();
  const [result, setResult] = useState<Inspection>();
  const [error, setError] = useState("");
  const [inspecting, setInspecting] = useState(false);

  async function checkPassword() {
    setPasswordStatus("Checking…");
    try {
      const bytes = new TextEncoder().encode(password);
      setPassword("");
      const hashed = new Uint8Array(await crypto.subtle.digest("SHA-1", bytes));
      bytes.fill(0);
      const hash = Array.from(hashed, (byte) => byte.toString(16).padStart(2, "0")).join("").toUpperCase();
      const response = await fetch(`https://api.pwnedpasswords.com/range/${hash.slice(0, 5)}`, {
        headers: { "Add-Padding": "true" }, credentials: "omit", referrerPolicy: "no-referrer",
      });
      if (!response.ok) throw new Error("Could not check password.");
      const match = (await response.text()).split(/\r?\n/).map((line) => line.split(":"))
        .find(([suffix]) => suffix === hash.slice(5));
      const count = Number(match?.[1] ?? 0);
      setPasswordStatus(count > 0 ? `Found in ${count.toLocaleString()} breach entries.` : "No matches in Pwned Passwords.");
    } catch {
      setPasswordStatus("The password check is unavailable.");
    }
  }

  async function inspect() {
    setError(""); setResult(undefined); setInspecting(true);
    try {
      if (file && file.size > 5_000_000) throw new Error("Upload a file up to 5 MB.");
      const extension = file?.name.split(".").pop()?.toLowerCase();
      const kind = extension === "eml" || extension === "msg" ? extension : file ? "image" : "text";
      const content = file ? await encodeFile(file) : text;
      const response = await fetch("/api/safe-inspect", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ kind, content }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error?.message || "Could not inspect the message.");
      setResult(data);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not inspect the message."); }
    finally { setInspecting(false); }
  }

  return <AppShell><main><div className="page-grid"><section>
    <h1 className="check-title">Security tools</h1>
    <h2 className="tool-anchor" id="message-inspection">Inspect a message</h2>
    <Field label="Paste text"><Textarea value={text} onChange={(_, data) => setText(data.value)} /></Field>
    <Field label="Or upload an email or screenshot"><input type="file" accept=".eml,.msg,image/*" onChange={(event) => setFile(event.target.files?.[0])} /></Field>
    <Button appearance="primary" disabled={inspecting || (!file && !text.trim())} onClick={() => void inspect()}>Inspect message</Button>
    {error && <MessageBar intent="error">{error}</MessageBar>}
    {result?.status === "decoder_unavailable" && <MessageBar intent="warning">This file decoder is unavailable. You can paste the text instead.</MessageBar>}
    {result?.status === "complete" && <div className="ledger">
      {result.sender_domain && <p>Sender domain {result.sender_domain}</p>}
      {result.reply_domain && <p>Reply domain {result.reply_domain}</p>}
      {result.sender_flags.map((flag) => <p key={flag}>{flag.replaceAll("_", " ")}</p>)}
      {Object.entries(result.reported_authentication).map(([key, value]) => <p key={key}>{key.toUpperCase()} reported {value}</p>)}
      {result.links.map((link) => <p key={link.url}><code>{link.url}</code> · {link.reputation.replaceAll("_", " ")}{link.flags.map((flag) => ` · ${flag.replaceAll("_", " ")}`)}</p>)}
      {!result.links.length && <p>No web links found.</p>}
    </div>}
  </section><aside className="summary-panel" aria-labelledby="password-check">
    <h2 className="tool-anchor" id="password-check">Check a password</h2>
    <p>Your browser sends only the first five characters of the password hash to Pwned Passwords.</p>
    <Field label="Password"><Input type="password" autoComplete="off" value={password} onChange={(_, data) => setPassword(data.value)} /></Field>
    <Button disabled={!password || passwordStatus === "Checking…"} onClick={() => void checkPassword()}>Check password</Button>
    {passwordStatus && <p role="status">{passwordStatus}</p>}
  </aside></div></main></AppShell>;
}
