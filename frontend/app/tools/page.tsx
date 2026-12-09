"use client";

import { useState } from "react";
import { Button, Field, Input, MessageBar, Textarea } from "@fluentui/react-components";
import { AppShell } from "../../components/AppShell";
import { useI18n } from "@/lib/i18n";

type Inspection = {
  status: string;
  sender_domain: string;
  reply_domain: string;
  sender_flags: string[];
  reported_authentication: Record<string, string>;
  links: { url: string; flags: string[]; reputation: string }[];
};

function encodeFile(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = reject;
    reader.onload = () => resolve(String(reader.result).slice(String(reader.result).indexOf(",") + 1));
    reader.readAsDataURL(file);
  });
}

export default function ToolsPage() {
  const { tr } = useI18n();
  const [password, setPassword] = useState("");
  const [passwordStatus, setPasswordStatus] = useState("");
  const [text, setText] = useState("");
  const [file, setFile] = useState<File>();
  const [result, setResult] = useState<Inspection>();
  const [error, setError] = useState("");
  const [inspecting, setInspecting] = useState(false);

  async function checkPassword() {
    setPasswordStatus(tr("Vérification…", "Checking…"));
    try {
      const bytes = new TextEncoder().encode(password);
      setPassword("");
      const hashed = new Uint8Array(await crypto.subtle.digest("SHA-1", bytes));
      bytes.fill(0);
      const hash = Array.from(hashed, (byte) => byte.toString(16).padStart(2, "0")).join("").toUpperCase();
      const response = await fetch(`https://api.pwnedpasswords.com/range/${hash.slice(0, 5)}`, {
        headers: { "Add-Padding": "true" },
        credentials: "omit",
        referrerPolicy: "no-referrer",
      });
      if (!response.ok) throw new Error(tr("Impossible de vérifier le mot de passe.", "Could not check password."));
      const match = (await response.text())
        .split(/\r?\n/)
        .map((line) => line.split(":"))
        .find(([suffix]) => suffix === hash.slice(5));
      const count = Number(match?.[1] ?? 0);
      setPasswordStatus(
        count > 0
          ? tr(`Trouvé dans ${count.toLocaleString()} fuites connues.`, `Found in ${count.toLocaleString()} breach entries.`)
          : tr("Aucune correspondance dans Pwned Passwords.", "No matches in Pwned Passwords.")
      );
    } catch {
      setPasswordStatus(tr("La vérification du mot de passe est indisponible.", "The password check is unavailable."));
    }
  }

  async function inspect() {
    setError("");
    setResult(undefined);
    setInspecting(true);
    try {
      if (file && file.size > 5_000_000) throw new Error(tr("Importez un fichier jusqu'à 5 Mo.", "Upload a file up to 5 MB."));
      const extension = file?.name.split(".").pop()?.toLowerCase();
      const kind = extension === "eml" || extension === "msg" ? extension : file ? "image" : "text";
      const content = file ? await encodeFile(file) : text;
      const response = await fetch("/api/safe-inspect", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ kind, content }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error?.message || tr("Impossible d'inspecter le message.", "Could not inspect the message."));
      setResult(data);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : tr("Impossible d'inspecter le message.", "Could not inspect the message."));
    } finally {
      setInspecting(false);
    }
  }

  return (
    <AppShell>
      <main>
        <div className="page-grid">
          <section className="space-y-4">
            <p className="landing-kicker">{tr("OUTILS DE SÉCURITÉ / INSPECTION RAPIDE", "SECURITY TOOLS / QUICK INSPECTION")}</p>
            <h1 className="check-title">{tr("Outils de sécurité", "Security tools")}</h1>
            <h2 className="tool-anchor text-lg font-bold" id="message-inspection">
              {tr("Inspecter un message", "Inspect a message")}
            </h2>
            <Field label={tr("Coller le texte", "Paste text")}>
              <Textarea value={text} onChange={(_, data) => setText(data.value)} />
            </Field>
            <Field label={tr("Ou importer un email ou une capture", "Or upload an email or screenshot")}>
              <input type="file" accept=".eml,.msg,image/*" onChange={(event) => setFile(event.target.files?.[0])} />
            </Field>
            <Button appearance="primary" disabled={inspecting || (!file && !text.trim())} onClick={() => void inspect()}>
              {tr("Inspecter le message", "Inspect message")}
            </Button>
            {error && <MessageBar intent="error">{error}</MessageBar>}
            {result?.status === "decoder_unavailable" && (
              <MessageBar intent="warning">
                {tr("Ce décodeur de fichier est indisponible. Vous pouvez coller le texte à la place.", "This file decoder is unavailable. You can paste the text instead.")}
              </MessageBar>
            )}
            {result?.status === "complete" && (
              <div className="ledger pt-3 space-y-1.5 text-sm">
                {result.sender_domain && <p>{tr("Domaine émetteur :", "Sender domain:")} <strong>{result.sender_domain}</strong></p>}
                {result.reply_domain && <p>{tr("Domaine de réponse :", "Reply domain:")} <strong>{result.reply_domain}</strong></p>}
                {result.sender_flags.map((flag) => <p key={flag}>{flag.replaceAll("_", " ")}</p>)}
                {Object.entries(result.reported_authentication).map(([key, value]) => (
                  <p key={key}>{key.toUpperCase()} : {value}</p>
                ))}
                {result.links.map((link) => (
                  <p key={link.url}>
                    <code>{link.url}</code> · {link.reputation.replaceAll("_", " ")}
                    {link.flags.map((flag) => ` · ${flag.replaceAll("_", " ")}`)}
                  </p>
                ))}
                {!result.links.length && <p>{tr("Aucun lien web détecté.", "No web links found.")}</p>}
              </div>
            )}
          </section>

          <aside className="summary-panel space-y-3" aria-labelledby="password-check">
            <h2 className="tool-anchor text-lg font-extrabold m-0" id="password-check">
              {tr("Vérifier un mot de passe", "Check a password")}
            </h2>
            <p className="text-sm text-slate-600 m-0">
              {tr(
                "Votre navigateur n'envoie que les 5 premiers caractères du hachage SHA-1 (k-anonymat) à Pwned Passwords.",
                "Your browser sends only the first five characters of the password hash to Pwned Passwords."
              )}
            </p>
            <Field label={tr("Mot de passe", "Password")}>
              <Input type="password" autoComplete="off" value={password} onChange={(_, data) => setPassword(data.value)} />
            </Field>
            <Button disabled={!password || passwordStatus.includes("…")} onClick={() => void checkPassword()}>
              {tr("Vérifier le mot de passe", "Check password")}
            </Button>
            {passwordStatus && <p className="text-sm font-semibold m-0" role="status">{passwordStatus}</p>}
          </aside>
        </div>
      </main>
    </AppShell>
  );
}
