
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");

const PROFILE_URL = process.env.APIFY_PROFILE_URL;
const ALL_AVAILABLE = 0;
const DATASET_PAGE_SIZE = 200;

// Every actor receives the confirmed profile as explicit input.
// The first one keeps writing APIFY_OUTPUT_FILE (items.json) exactly as before; the others write <key>.json next to it.
const ACTORS = [
  {
    key: "profile",
    label: "LinkedIn Profile",
    id: "LpVuK3Zozwuipa5bp",
    targetField: "queries",
    input: (url) => ({
      queries: [url],
      profileScraperMode: "Profile details no email ($4 per 1k)",
    }),
  },
  {
    key: "interactions",
    label: "LinkedIn Interactions",
    id: "FiHYLewnJwS6GnRpo",
    targetField: "profiles",
    limitField: "maxItems",
    input: (url) => ({ maxItems: ALL_AVAILABLE, postedLimit: "any", profiles: [url] }),
  },
  {
    key: "posts",
    label: "LinkedIn Posts",
    id: "A3cAPGpwBEG8RJwse",
    targetField: "targetUrls",
    limitField: "maxPosts",
    input: (url) => ({
      includeQuotePosts: true,
      includeReposts: true,
      maxComments: 5,
      maxPosts: ALL_AVAILABLE,
      maxReactions: 5,
      postedLimit: "any",
      scrapeComments: true,
      scrapeReactions: false,
      targetUrls: [url],
    }),
  },
];
const PROFILE_DIR = process.env.APIFY_PROFILE_DIR || path.resolve(__dirname, "..", "..", "apify-profile");
const OUTPUT_FILE = process.env.APIFY_OUTPUT_FILE || "./results.json";
const TOKEN = process.env.APIFY_API_TOKEN || process.env.APIFY_TOKEN;
const PROGRESS_FILE = process.env.APIFY_PROGRESS_FILE || "";
const REQUEST_MS = 8000;
const STOP_FILE = process.env.APIFY_STOP_FILE;
const RUN_IDS_FILE = process.env.APIFY_RUN_IDS_FILE;
const stopRequested = () => Boolean(STOP_FILE && fs.existsSync(STOP_FILE));
let lastPercentage = 0;

function reportProgress(phase, message, percentage) {
  if (!PROGRESS_FILE) return;
  lastPercentage = Math.max(lastPercentage, percentage);
  try { fs.writeFileSync(PROGRESS_FILE, JSON.stringify({ phase, message, percentage: lastPercentage })); } catch {}
}

// Use the real Chrome install and hide automation flags so Google login is not blocked
const BASE_OPTS = {
  channel: "chrome",
  ignoreDefaultArgs: ["--enable-automation"],
  args: ["--disable-blink-features=AutomationControlled"],
};

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function apifyRequest(resource, input) {
  if (stopRequested()) throw new Error("Check stopped");
  const headers = { Authorization: "Bearer " + TOKEN };
  const request = { headers, signal: AbortSignal.timeout(REQUEST_MS) };
  if (input !== undefined) {
    headers["Content-Type"] = "application/json";
    request.method = "POST";
    request.body = JSON.stringify(input);
  }
  const res = await fetch("https://api.apify.com/v2/" + resource, request);
  if (!res.ok) throw new Error("Apify returned HTTP " + res.status);
  return res.json();
}

async function startRunWithInput(actor, base) {
  reportProgress("starting_actor", "Starting " + actor.label + " with the confirmed profile", base + 4);
  const { data } = await apifyRequest("acts/" + actor.id + "/runs", actor.input(PROFILE_URL));
  // Record the run before doing any more work so a stopped check can cancel it.
  if (data?.id && RUN_IDS_FILE) fs.appendFileSync(RUN_IDS_FILE, data.id + "\n");
  if (!data?.id || !data.defaultKeyValueStoreId) {
    throw new Error(actor.label + " did not return its run and input store IDs.");
  }
  return data;
}

async function verifyRunInput(actor, storeId) {
  const input = await apifyRequest("key-value-stores/" + storeId + "/records/INPUT");
  const targets = input?.[actor.targetField];
  if (!Array.isArray(targets) || targets.length !== 1 || targets[0] !== PROFILE_URL ||
      (actor.limitField && (input[actor.limitField] !== ALL_AVAILABLE || input.postedLimit !== "any"))) {
    throw new Error(actor.label + " ran with a different profile or item limit.");
  }
}

function recordTime(item, actorKey) {
  const sources = actorKey === "interactions"
    ? [item?.createdAtTimestamp, item?.createdAt]
    : [item?.repostedAt?.timestamp, item?.repostedAt?.date, item?.postedAt?.timestamp, item?.postedAt?.date, item?.postedAt];
  for (const source of sources) {
    if (!source) continue;
    if (typeof source === "number" || (typeof source === "string" && /^\d{10,13}$/.test(source))) {
      const number = Number(source);
      if (Number.isFinite(number) && number > 0) return number < 1e12 ? number * 1000 : number;
    } else if (typeof source === "string") {
      const date = Date.parse(source);
      if (Number.isFinite(date)) return date;
    }
  }
  return 0;
}

async function downloadDataset(datasetId) {
  const records = [];
  for (let offset = 0; ; offset += DATASET_PAGE_SIZE) {
    const page = await apifyRequest(
      `datasets/${encodeURIComponent(datasetId)}/items?format=json&skipHidden=true&limit=${DATASET_PAGE_SIZE}&offset=${offset}`,
    );
    if (!Array.isArray(page)) throw new Error("Apify returned an invalid dataset page.");
    // Keep empty slots while paging so the next offset still counts them.
    records.push(...page.filter((item) => item && Object.keys(item).length));
    if (page.length < DATASET_PAGE_SIZE) return records;
  }
}

function orderItems(items, actor) {
  if (!actor.limitField) return items;
  const posts = actor.key === "posts";
  const ordered = items.filter((item) => !posts || item?.type !== "comment")
    .map((item) => ({ item, time: recordTime(item, actor.key) }))
    .sort((left, right) => right.time - left.time)
    .map(({ item }) => item);
  if (!posts) return ordered;
  const postIds = new Set(ordered.flatMap((item) => [item?.id, item?.entityId]).filter(Boolean));
  return [...ordered, ...items.filter((item) => item?.type === "comment" && postIds.has(item.postId))];
}

async function waitForRun(runId, actor, base) {
  while (true) {
    const { data } = await apifyRequest("actor-runs/" + runId);
    if (data.status === "RUNNING") {
      reportProgress("actor_running", "Collecting results for " + actor.label, base + 8);
    } else if (data.status === "READY") {
      reportProgress("actor_running", "Waiting for " + actor.label + " to start", base + 6);
    }
    if (data.status === "SUCCEEDED") return data.defaultDatasetId;
    if (["FAILED", "ABORTED", "TIMED-OUT"].includes(data.status)) {
      throw new Error("Run ended with status " + data.status + (data.statusMessage ? ": " + data.statusMessage : ""));
    }
    for (let second = 0; second < 3 && !stopRequested(); second++) await sleep(1000);
  }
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
  if (!profile || profile.protocol !== "https:" || profile.username || profile.password ||
      !/(^|\.)linkedin\.com$/i.test(profile.hostname) || !/^\/in\/[^/]+\/?$/.test(profile.pathname)) {
    console.error("Set APIFY_PROFILE_URL to the confirmed LinkedIn profile URL.");
    process.exit(1);
  }

  const outDir = path.dirname(path.resolve(OUTPUT_FILE));
  fs.mkdirSync(outDir, { recursive: true });
  const only = process.env.APIFY_ONLY_PRIMARY === "1";
  const actors = only ? ACTORS.slice(0, 1) : ACTORS;
  const span = Math.floor(90 / actors.length);
  const results = new Map();

  function record(actor, entry) {
    results.set(actor.key, { key: actor.key, label: actor.label, ...entry });
    const summary = actors.map(({ key }) => results.get(key)).filter(Boolean);
    fs.writeFileSync(path.join(outDir, "actors.json"), JSON.stringify(summary, null, 2));
  }

  async function collect(actor, runId, base, inputStoreId) {
    const file = actor.key === "profile" ? path.resolve(OUTPUT_FILE) : path.join(outDir, actor.key + ".json");
    try {
      const datasetId = await waitForRun(runId, actor, base);
      reportProgress("downloading_results", "Downloading the " + actor.label + " dataset", base + span - 3);
      await verifyRunInput(actor, inputStoreId);
      let items = orderItems(await downloadDataset(datasetId), actor);
      if (actor.key === "profile") {
        items = items.filter((item) => item?.linkedinUrl && !item.error).map((item) => ({
          ...item,
          fullName: item.fullName || [item.firstName, item.lastName].filter(Boolean).join(" "),
          companyName: item.companyName || item.currentPosition?.[0]?.companyName,
          addressWithCountry: item.addressWithCountry || item.location?.linkedinText,
        }));
      }
      if (actor.key === "profile" && !items.length) throw new Error("The profile check returned no profile details.");
      fs.writeFileSync(file, JSON.stringify(items, null, 2));
      record(actor, { status: "ok", count: items.length, file: path.basename(file) });
    } catch (error) {
      record(actor, { status: "failed", count: 0, file: null, error: error.message });
    }
  }

  const context = process.env.SCRAPER_BROWSER_VISIBLE === "1"
    ? await chromium.launchPersistentContext(PROFILE_DIR, { ...BASE_OPTS, headless: false, timeout: 15_000 })
    : null;
  try {
    await Promise.all(actors.map(async (actor, index) => {
      const base = 5 + index * span;
      try {
        const run = await startRunWithInput(actor, base);
        const page = context && !stopRequested() ? await context.newPage().catch(() => null) : null;
        const runPage = "https://console.apify.com/actors/runs/" + encodeURIComponent(run.id);
        await Promise.all([
          page?.goto(runPage, { waitUntil: "domcontentloaded", timeout: REQUEST_MS }).catch(() => {}),
          collect(actor, run.id, base, run.defaultKeyValueStoreId),
        ]);
      } catch (error) {
        if (!stopRequested()) record(actor, { status: "failed", count: 0, file: null, error: error.message });
      }
    }));
  } finally {
    if (context) await context.close();
  }
  if (stopRequested()) return;

  const summary = [...results.values()];
  const succeeded = summary.filter((entry) => entry.status === "ok");
  if (!succeeded.length) throw new Error("All Apify actors failed.");
  const total = succeeded.reduce((sum, entry) => sum + entry.count, 0);
  reportProgress("complete", `Apify complete (${total} record(s) from ${succeeded.length} actor(s))`, 100);
})().catch((e) => {
  reportProgress("failed", "Apify run failed; see local agent status and logs", 100);
  console.error("Error:", e.message);
  process.exit(1);
});
