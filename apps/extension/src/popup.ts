interface AnalyzePayload {
  url: string;
  fields: Array<{
    name: string;
    label: string;
    type: string;
    required: boolean;
    autocomplete: string;
    prechecked_consent: boolean;
  }>;
}

document.getElementById("scan-btn")?.addEventListener("click", async () => {
  const out = document.getElementById("output");
  if (!out) return;
  out.textContent = "Extraction structurelle (sans valeurs saisies)...";

  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab?.id) {
    out.textContent = "Aucun onglet actif.";
    return;
  }

  chrome.tabs.sendMessage(tab.id, { type: "PG_EXTRACT_FORM_STRUCTURE" }, async (resp: AnalyzePayload | undefined) => {
    if (!resp) {
      out.textContent = "Rechargez la page pour activer l'inspecteur.";
      return;
    }

    try {
      const apiResp = await fetch("http://localhost:8000/api/v1/forms/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          url: resp.url,
          purpose: "account_signup",
          fields_from_extension: resp.fields,
        }),
      });
      if (apiResp.ok) {
        const data = await apiResp.json();
        out.textContent = `Score risque : ${data.risk_score}/100\nChamps : ${data.field_count} (excessifs: ${data.unnecessary_count})\nDark patterns : ${data.dark_patterns.length}\nValeurs saisies lues : false`;
        return;
      }
    } catch {
      // Fallback local summary when API requires token or is offline
    }

    const prechecked = resp.fields.filter((f) => f.prechecked_consent).length;
    out.textContent = `Audit local (hors-ligne / non authentifié API)\nURL : ${resp.url}\nChamps détectés : ${resp.fields.length}\nCases pré-cochées : ${prechecked}\nValeurs saisies lues : 0`;
  });
});
