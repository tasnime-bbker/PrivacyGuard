
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");

const PROFILE_URL = process.env.APIFY_PROFILE_URL;

// Every actor is started through the Apify console UI with its own JSON input.
// The first one keeps writing APIFY_OUTPUT_FILE (items.json) exactly as before; the others write <key>.json next to it.
const ACTORS = [
  {
    key: "profile",
    label: "LinkedIn Profile",
    url: "https://console.apify.com/actors/2SyF0bVxmgGr8IVCZ/input",
    input: (url) => ({ profileUrls: [url] }),
  },
  {
    key: "interactions",
    label: "LinkedIn Interactions",
    url: "https://console.apify.com/actors/FiHYLewnJwS6GnRpo/input",
    input: (url) => ({ maxItems: 100, profiles: [url] }),
  },
  {
    key: "posts",
    label: "LinkedIn Posts",
    url: "https://console.apify.com/actors/A3cAPGpwBEG8RJwse/input",
    input: (url) => ({
      includeQuotePosts: true,
      includeReposts: true,
      maxComments: 5,
      maxPosts: 100,
      maxReactions: 5,
      scrapeComments: false,
      scrapeReactions: false,
      targetUrls: [url],
    }),
  },
];
const PROFILE_DIR = process.env.APIFY_PROFILE_DIR || path.resolve(__dirname, "..", "..", "apify-profile");
const OUTPUT_FILE = process.env.APIFY_OUTPUT_FILE || "./results.json";
const TOKEN = process.env.APIFY_API_TOKEN || process.env.APIFY_TOKEN;
const PROGRESS_FILE = process.env.APIFY_PROGRESS_FILE || "";

function reportProgress(phase, message, percentage) {
  if (!PROGRESS_FILE) return;
  try { fs.writeFileSync(PROGRESS_FILE, JSON.stringify({ phase, message, percentage })); } catch {}
}

// Use the real Chrome install and hide automation flags so Google login is not blocked
const BASE_OPTS = {
  channel: "chrome",
  ignoreDefaultArgs: ["--enable-automation"],
  args: ["--disable-blink-features=AutomationControlled"],
};

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function startRunViaUI(actor, base) {
  reportProgress("launching_browser", `Launching the Apify Console browser (${actor.label})`, base);
  const context = await chromium.launchPersistentContext(PROFILE_DIR, {
    ...BASE_OPTS,
    headless: false,
    viewport: { width: 1400, height: 900 },
  });
  try {
    const page = context.pages()[0] || (await context.newPage());
    reportProgress("opening_actor", `Opening the Apify actor: ${actor.label}`, base + 2);
    await page.goto(actor.url, { waitUntil: "domcontentloaded" });

    const jsonTab = page
      .getByRole("tab", { name: /^JSON$/i })
      .or(page.getByText(/^JSON$/).first());
    await jsonTab.first().click();

    const editor = page.locator(".monaco-editor").first();
    await editor.waitFor();
    await editor.click();

    const text = JSON.stringify(actor.input(PROFILE_URL), null, 2);
    const setViaMonaco = await page.evaluate((value) => {
      if (window.monaco && window.monaco.editor.getModels().length) {
        window.monaco.editor.getModels()[0].setValue(value);
        return true;
      }
      return false;
    }, text);

    if (!setViaMonaco) {
      await context.grantPermissions(["clipboard-read", "clipboard-write"], {
        origin: "https://console.apify.com",
      });
      await page.evaluate((v) => navigator.clipboard.writeText(v), text);
      await page.keyboard.press("Control+A");
      await page.keyboard.press("Control+V");
    }

    const editorValue = await page.evaluate(() => {
      const models = window.monaco?.editor.getModels() || [];
      return models.length ? models[0].getValue() : null;
    });
    if (editorValue !== text) {
      throw new Error(`Could not verify that the ${actor.label} actor input matches the selected profile.`);
    }

    console.log(`Starting ${actor.label} for selected profile:`, PROFILE_URL);
    await page.getByRole("button", { name: /^Start/ }).first().click();
    reportProgress("starting_actor", `Starting ${actor.label} with the confirmed profile`, base + 4);
    await page.waitForURL(/\/runs\/[A-Za-z0-9]+/, { timeout: 60_000 });

    const runId = page.url().match(/\/runs\/([A-Za-z0-9]+)/)[1];
    reportProgress("actor_running", `${actor.label} is running`, base + 6);
    console.log("Run started:", runId);
    return runId;
  } catch (err) {
    // Screenshot to help debug selectors in headless mode
    try {
      const p = context.pages()[0];
      if (p) await p.screenshot({ path: `debug-${actor.key}.png`, fullPage: true });
      console.error(`Saved debug-${actor.key}.png`);
    } catch {}
    throw err;
  } finally {
    await context.close();
  }
}

async function waitForRun(runId, actor, base, span) {
  const url = `https://api.apify.com/v2/actor-runs/${runId}?token=${TOKEN}`;
  for (let i = 0; i < 400; i++) {
    const res = await fetch(url);
    if (!res.ok) throw new Error(`Run status request failed: ${res.status}`);
    const { data } = await res.json();
    console.log("Status:", data.status);
    reportProgress("actor_running", `${actor.label}: ${data.status}`, base + 8 + Math.min(span - 12, Math.floor(i / 200 * (span - 12))));
    if (["SUCCEEDED", "FAILED", "ABORTED", "TIMED-OUT"].includes(data.status)) {
      if (data.status !== "SUCCEEDED") {
        throw new Error(`Run ended with status ${data.status}${data.statusMessage ? ": " + data.statusMessage : ""}`);
      }
      return data.defaultDatasetId;
    }
    await sleep(3000);
  }
  throw new Error("Timed out waiting for run");
}

async function downloadResults(datasetId) {
  const url = `https://api.apify.com/v2/datasets/${datasetId}/items?format=json&clean=true&token=${TOKEN}`;
  const res = await fetch(url);
  if (!res.ok) throw new Error(`Dataset request failed: ${res.status}`);
  return res.json();
}

(async () => {
  if (process.argv.includes("--login")) {
    const context = await chromium.launchPersistentContext(PROFILE_DIR, { ...BASE_OPTS, headless: false });
    const page = context.pages()[0] || (await context.newPage());
    await page.goto("https://console.apify.com/sign-in");
    console.log("Log in manually, then close the browser window. Session is saved.");
    await page.waitForEvent("close", { timeout: 0 }).catch(() => {});
    await context.close();
    return;
  }

  if (!TOKEN) {
    console.error("Set APIFY_API_TOKEN in the local environment first.");
    process.exit(1);
  }
  let profile;
  try { profile = new URL(PROFILE_URL); } catch {}
  if (!profile || !/(^|\.)linkedin\.com$/i.test(profile.hostname)) {
    console.error("Set APIFY_PROFILE_URL to the confirmed LinkedIn profile URL.");
    process.exit(1);
  }

  const outDir = path.dirname(path.resolve(OUTPUT_FILE));
  fs.mkdirSync(outDir, { recursive: true });
  const only = process.env.APIFY_ONLY_PRIMARY === "1";
  const actors = only ? ACTORS.slice(0, 1) : ACTORS;
  const span = Math.floor(90 / actors.length);
  const summary = [];

  for (let index = 0; index < actors.length; index++) {
    const actor = actors[index];
    const base = 5 + index * span;
    const file = index === 0 ? path.resolve(OUTPUT_FILE) : path.join(outDir, `${actor.key}.json`);
    try {
      const runId = await startRunViaUI(actor, base);
      const datasetId = await waitForRun(runId, actor, base, span);
      reportProgress("downloading_results", `Downloading the ${actor.label} dataset`, base + span - 3);
      const items = await downloadResults(datasetId);
      fs.writeFileSync(file, JSON.stringify(items, null, 2));
      console.log(`${actor.label}: ${items.length} item(s) saved to ${file}`);
      summary.push({ key: actor.key, label: actor.label, status: "ok", count: items.length, file: path.basename(file) });
    } catch (e) {
      // one actor failing must not throw away the others
      console.error(`${actor.label} failed:`, e.message);
      summary.push({ key: actor.key, label: actor.label, status: "failed", count: 0, file: null, error: String(e.message).slice(0, 300) });
    }
    fs.writeFileSync(path.join(outDir, "actors.json"), JSON.stringify(summary, null, 2));
  }

  const succeeded = summary.filter((entry) => entry.status === "ok");
  if (!succeeded.length) throw new Error("All Apify actors failed.");
  const total = succeeded.reduce((sum, entry) => sum + entry.count, 0);
  reportProgress("complete", `Apify complete (${total} record(s) from ${succeeded.length} actor(s))`, 100);
})().catch((e) => {
  reportProgress("failed", "Apify run failed; see local agent status and logs", 100);
  console.error("Error:", e.message);
  process.exit(1);
});
