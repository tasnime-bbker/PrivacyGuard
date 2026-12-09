import { randomBytes } from "node:crypto";

export function GET() {
  const nonce = randomBytes(16).toString("base64");
  const html = `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Facebook verification · PrivacyGuard</title>
  <style nonce="${nonce}">
    body { margin: 0; background: #f0fdfa; color: #0f172a; font: 1rem system-ui, sans-serif; }
    main { margin: 3rem auto; padding: 1.5rem; max-width: 26rem; }
    h1 { font-size: 1.5rem; }
    button { font: inherit; padding: .5rem .75rem; }
  </style>
</head>
<body>
  <main>
    <h1>Facebook verification</h1>
    <p id="status" role="status">Checking your Facebook account…</p>
    <button id="close" type="button" hidden>Close window</button>
  </main>
  <script nonce="${nonce}">
    const params = new URLSearchParams(location.search);
    history.replaceState(null, "", location.pathname);

    async function verify() {
      let verified = false;
      let message;
      try {
        const state = params.get("state");
        if (!state) throw new Error("The verification is missing its state. Start again from PrivacyGuard.");
        const response = await fetch("/api/candidates/facebook/complete", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ state, code: params.get("code") }),
        });
        const result = await response.json().catch(() => null);
        verified = response.ok && result?.verified === true;
        message = verified ? "Facebook profile verified." : result?.error?.message || "Facebook verification failed.";
      } catch (error) {
        message = error.message || "Facebook verification failed.";
      }

      document.getElementById("status").textContent = message;
      const close = document.getElementById("close");
      close.hidden = false;
      close.addEventListener("click", () => window.close());
      window.opener?.postMessage({ type: "privacyguard:facebook-verification", verified, message }, location.origin);
      setTimeout(() => window.close(), verified ? 700 : 2500);
    }

    void verify();
  </script>
</body>
</html>`;
  return new Response(html, {
    headers: {
      "Content-Type": "text/html; charset=utf-8",
      "Cache-Control": "no-store",
      "Referrer-Policy": "no-referrer",
      "X-Content-Type-Options": "nosniff",
      "Content-Security-Policy": `default-src 'none'; script-src 'nonce-${nonce}'; style-src 'nonce-${nonce}'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'`,
    },
  });
}
