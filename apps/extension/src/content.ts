/**
 * PrivacyGuard AI MV3 Content Script (FR-F09, FR-F10).
 * HARD PRIVACY GUARANTEE: NEVER read input.value, textarea.value, or select.value.
 * Extracts ONLY structural metadata and shows a local pre-submit warning when risky fields appear.
 */

export interface StructuralField {
  name: string;
  label: string;
  type: string;
  required: boolean;
  autocomplete: string;
  prechecked_consent: boolean;
}

export function extractFormStructureOnly(doc: Document = document): StructuralField[] {
  const fields: StructuralField[] = [];
  const elements = doc.querySelectorAll("form input, form select, form textarea");

  elements.forEach((el) => {
    const type = (el.getAttribute("type") || el.tagName.toLowerCase()).toLowerCase();
    if (["hidden", "submit", "button", "reset"].includes(type)) return;

    const id = el.getAttribute("id") || "";
    const name = el.getAttribute("name") || id;
    const labelEl = id ? doc.querySelector(`label[for="${CSS.escape(id)}"]`) : null;
    const label =
      labelEl?.textContent?.trim() ||
      el.getAttribute("aria-label") ||
      el.getAttribute("placeholder") ||
      name;

    const prechecked = type === "checkbox" && el.hasAttribute("checked");

    fields.push({
      name,
      label,
      type,
      required: el.hasAttribute("required"),
      autocomplete: el.getAttribute("autocomplete") || "",
      prechecked_consent: prechecked,
    });
  });

  return fields;
}

function attachPreSubmitWarning() {
  document.querySelectorAll("form").forEach((form) => {
    form.addEventListener("submit", () => {
      const fields = extractFormStructureOnly(document);
      const hasPrechecked = fields.some((f) => f.prechecked_consent);
      const hasCritical = fields.some((f) =>
        /cin|passport|iban|rib|cvv|birth|naissance/i.test(`${f.name} ${f.label}`)
      );
      if ((hasPrechecked || hasCritical) && !document.getElementById("pg-presubmit-banner")) {
        const banner = document.createElement("div");
        banner.id = "pg-presubmit-banner";
        banner.style.cssText =
          "position:fixed;bottom:16px;right:16px;z-index:999999;background:#0f172a;color:#fff;padding:12px 16px;border-radius:12px;font:12px system-ui;box-shadow:0 8px 24px rgba(0,0,0,.25);max-width:320px;";
        banner.textContent =
          "PrivacyGuard AI (FR-F09) : ce formulaire contient des champs sensibles ou une case pré-cochée. Vérifiez la minimisation avant d'envoyer.";
        document.body.appendChild(banner);
        setTimeout(() => banner.remove(), 5000);
      }
    });
  });
}

attachPreSubmitWarning();

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg?.type === "PG_EXTRACT_FORM_STRUCTURE") {
    sendResponse({
      url: window.location.origin + window.location.pathname,
      fields: extractFormStructureOnly(document),
    });
  }
});
