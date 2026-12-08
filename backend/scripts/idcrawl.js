const fs = require("fs");
const path = require("path");
const { pathToFileURL } = require("url");
const { chromium, errors } = require("playwright");

const OUTPUT_DIR = path.resolve(process.env.IDCRAWL_OUTPUT_DIR || ".");
fs.mkdirSync(OUTPUT_DIR, { recursive: true });
const PROGRESS_FILE = process.env.IDCRAWL_PROGRESS_FILE || path.join(OUTPUT_DIR, "progress.json");

function reportProgress(phase, message, percentage) {
  try {
    fs.writeFileSync(PROGRESS_FILE, JSON.stringify({ phase, message, percentage }));
  } catch {}
}


const SECTIONS = [
  "Images", "Instagram", "Twitter", "X", "YouTube", "ResearchGate", "Background Check", "Public Records",
  "Email Addresses", "Relatives", "Facebook", "TikTok", "Usernames", "LinkedIn",
  "Alumni", "City & State History", "Pinterest", "Poshmark", "Web results",
];
const AD_SECTIONS = new Set(["Background Check", "Public Records", "Relatives", "City & State History"]);
const SOCIAL = ["Instagram", "Twitter", "X", "Facebook", "TikTok", "LinkedIn", "YouTube", "Pinterest", "Poshmark", "ResearchGate"];
const PLATFORM_RE = /^(.*?)(?: - @(\S+))? - (Instagram|Twitter|Facebook|TikTok|LinkedIn|Pinterest|Poshmark|YouTube|ResearchGate|X)$/;
const FOUND_RE = /^(\d+)\+? (?:images?|profiles?|usernames?|results?) found$/i;
const MORE_RE = /^Show more .*?\((\d+) more\)/i;
const NOISE_RE = /^(Sponsored by .*|Paid Service|Unlock Results|Search.*→|View full report →)$/i;
const URL_BUILDERS = {
  Facebook: (h) => "https://www.facebook.com/" + h,
  LinkedIn: (h) => "https://www.linkedin.com/in/" + h,
  YouTube: (h) => "https://www.youtube.com/@" + h,
  ResearchGate: (h) => "https://www.researchgate.net/profile/" + h,
  Instagram: (h) => `https://www.instagram.com/${h}/`,
  Twitter: (h) => `https://twitter.com/${h}`,
  TikTok: (h) => `https://www.tiktok.com/@${h}`,
  Pinterest: (h) => `https://www.pinterest.com/${h}/`,
  Poshmark: (h) => `https://poshmark.com/closet/${h}`,
};

const clean = (s) => s.replace(/[\u200e\u200f\u202a-\u202e]/g, "").trim();

const AD_HOSTS = /peoplelooker|truthfinder|spokeo|tracking\.|htrk\d*\./i;
const PLATFORM_HOSTS = [
  ["LinkedIn", /(?:^|\.)linkedin\.com$/], ["Facebook", /(?:^|\.)facebook\.com$/],
  ["Instagram", /(?:^|\.)instagram\.com$/], ["Twitter", /(?:^|\.)(twitter|x)\.com$/],
  ["TikTok", /(?:^|\.)tiktok\.com$/], ["YouTube", /(?:^|\.)youtube\.com$/],
  ["Pinterest", /(?:^|\.)pinterest\.(?:com|[a-z]{2}|(?:co|com)\.[a-z]{2})$/],
  ["Poshmark", /(?:^|\.)poshmark\.(?:com|ca)$/], ["ResearchGate", /(?:^|\.)researchgate\.net$/],
];

function siteFor(host) {
  return PLATFORM_HOSTS.find(([, pattern]) => pattern.test(host))?.[0];
}

function decoded(value) {
  try { return decodeURIComponent(value); } catch { return value; }
}

function groupLinks(links, fullName) {
  const words = fullName.toLowerCase().split(/\s+/).filter(Boolean);
  const last = words[words.length - 1];
  const groups = {};
  for (const l of links) {
    let host;
    try { host = new URL(l.url).hostname; } catch { continue; }
    if (AD_HOSTS.test(host) || AD_HOSTS.test(l.url)) continue;
    const plat = siteFor(host) || "Other";
    const hay = (decoded(l.url) + " " + l.text).toLowerCase();
    // "strongMatch": URL or text contains every word of the name; "looseMatch": contains the last name
    const strong = words.every((w) => hay.includes(w));
    const loose = hay.includes(last);
    (groups[plat] = groups[plat] || []).push({ text: l.text, url: l.url, strongMatch: strong, looseMatch: loose });
  }
  return groups;
}


function profileFromUrl(value) {
  let url;
  try { url = new URL(value); } catch { return null; }
  if (!["https:", "http:"].includes(url.protocol) || url.username) return null;
  const platform = siteFor(url.hostname);
  const parts = url.pathname.split("/").filter(Boolean).map(decoded);
  const [first, second, third] = parts;
  let handle;
  switch (platform) {
    case "Facebook":
      if (first === "profile.php" && /^\d+$/.test(url.searchParams.get("id") || "")) handle = url.searchParams.get("id");
      else if (first === "people" && parts.length >= 2) handle = /^\d+$/.test(parts[parts.length - 1]) ? parts[parts.length - 1] : second;
      else if ((first === "p" || first === "public") && parts.length === 2) handle = second; // /p/Name-1000123 and /public/Name
      else if (parts.length === 1 && !["groups", "pages", "watch", "photo", "photos", "posts", "videos", "share", "events", "reels", "people", "public", "login", "search"].includes(first) && !first.endsWith(".php")) handle = first;
      break;
    case "LinkedIn":
      if (first === "in" && parts.length === 2) handle = second;
      break;
    case "Instagram":
      if (parts.length === 1 && !["p", "reel", "reels", "explore", "stories", "accounts"].includes(first)) handle = first;
      break;
    case "Twitter":
      if (parts.length === 1 && !["home", "i", "search", "explore", "intent", "share"].includes(first)) handle = first;
      break;
    case "TikTok":
      if (parts.length === 1 && first.startsWith("@")) handle = first.slice(1);
      break;
    case "Pinterest":
      if (parts.length === 1 && !["pin", "search", "ideas", "today", "settings"].includes(first)) handle = first;
      break;
    case "YouTube":
      if (first?.startsWith("@")) handle = first.slice(1);
      else if (["channel", "user", "c"].includes(first) && parts.length === 2) handle = second;
      break;
    case "Poshmark":
      if (first === "closet" && parts.length === 2) handle = second;
      break;
    case "ResearchGate":
      if (first === "profile" && parts.length === 2) handle = second;
      break;
  }
  return handle ? { platform, handle } : null;
}

// Last resort for links that IDCrawl lists under its Facebook heading but whose URL shape profileFromUrl() does not know:
// keep them (as a Facebook profile) instead of silently dropping them.
function looseFacebookProfile(value) {
  let url;
  try { url = new URL(value); } catch { return null; }
  if (!["https:", "http:"].includes(url.protocol) || url.username) return null;
  if (siteFor(url.hostname) !== "Facebook") return null;
  const id = url.searchParams.get("id");
  const parts = url.pathname.split("/").filter(Boolean).map(decoded);
  const handle = id || parts[parts.length - 1];
  return handle ? { platform: "Facebook", handle } : null;
}

function buildProfiles(links, socialItems, linkedinLines, fullName) {
  const words = fullName.toLowerCase().split(/\s+/).filter(Boolean);
  const last = words[words.length - 1] || "";
  const byHandle = new Map(socialItems.map((i) => [i.platform + ":" + i.handle.toLowerCase(), i]));
  const profiles = new Map();

  const names = new Set(links.map((l) => clean(l.text || "")));
  const headlineFor = (name) => {
    const i = linkedinLines.findIndex((l) => clean(l) === name);
    if (i < 0) return null;
    for (let k = i + 1; k < linkedinLines.length; k++) {
      const l = clean(linkedinLines[k]);
      if (!l || NOISE_RE.test(l) || MORE_RE.test(l) || FOUND_RE.test(l)) continue;
      return names.has(l) ? null : l;
    }
    return null;
  };

  for (const l of links) {
    const pf = profileFromUrl(l.url) || (l.section === "Facebook" ? looseFacebookProfile(l.url) : null);
    if (!pf) continue;
    const key = pf.platform + ":" + pf.handle.toLowerCase();
    const imageUrl = /^https:\/\//i.test(l.imageUrl || "") ? l.imageUrl : null;
    const avatarDataUrl = inlineAvatar(l.avatarDataUrl || l.imageUrl);
    const previous = profiles.get(key);
    if (previous) {
      previous.imageUrl ||= imageUrl;
      previous.avatarDataUrl ||= avatarDataUrl;
      continue;
    }

    const rawName = clean(l.text || "") || pf.handle;
    let name = /^\S+\.\S+$/.test(rawName) ? pf.handle.replace(/[-_.]+/g, " ") : rawName; // text like "tn.linkedin.com" is not a name
    name = name.replace(/ - @\S+$/, "").replace(/ [a-z0-9]*\d[a-z0-9]{4,}$/i, "").trim(); // drop " - @handle" and LinkedIn id suffix
    const hay = (decoded(l.url) + " " + rawName).toLowerCase();
    const match = words.length && words.every((w) => hay.includes(w)) ? "strong" : last && hay.includes(last) ? "loose" : "other";

    const extra = byHandle.get(key);
    profiles.set(key, {
      match,
      platform: pf.platform,
      name,
      url: l.url,
      imageUrl,
      avatarDataUrl,
      headline: pf.platform === "LinkedIn" ? headlineFor(rawName) : null,
      followers: extra ? extra.followers : null,
      bio: extra && extra.details.length ? extra.details.join(" | ") : null,
    });
  }
  const order = { strong: 0, loose: 1, other: 2 };
  return [...profiles.values()].sort((a, b) => order[a.match] - order[b.match]);
}

// Only the cards under these headings are kept (platform profiles + Web results).
// The "Images" block (and web results etc.) is mostly profiles the person INTERACTED with (comments, likes...), so it is dropped.
const PLATFORM_SECTIONS = [...SOCIAL, "Web results"];

// Runs INSIDE the browser page. Walks the page in document order, remembers the last section heading seen,
// and tags every external link with the section it sits under (works whatever the HTML nesting is).
function collectSectionLinks({ sectionNames, platformSections, hosts }) {
  const RESET = ["Latest Searches", "Popular Searches", "Follow us", "Related Searches"];
  const norm = (t) => t.replace(/[\u200e\u200f\u202a-\u202e]/g, "").replace(/\s+/g, " ").trim();
  let current = null;
  const out = [];
  const socialHosts = hosts.map(([name, pattern]) => [name, new RegExp(pattern)]);
  const profileKey = (value) => {
    try {
      const url = new URL(value);
      const platform = socialHosts.find(([, pattern]) => pattern.test(url.hostname))?.[0];
      const pathname = url.pathname.replace(/\/+$/, "").toLowerCase();
      const id = pathname === "/profile.php" ? url.searchParams.get("id") : null;
      return platform && pathname ? platform + ":" + (id || pathname) : null;
    } catch { return null; }
  };
  const imageSelector = [
    "img", "picture source", "[data-avatar]", "[data-image]", "[style*='background']",
    "[class*='avatar' i]", "[class*='profile-image' i]", "[class*='profile-pic' i]", "[class*='profile-photo' i]",
  ].join(", ");
  const avatarClass = /(?:avatar|profile[-_ ]?(?:img|image|photo|pic))/i;
  const iconSource = /(?:\/(?:favicon|favicons|icons?)\/|\/(?:favicon[^/]*|(?:default|placeholder|no)[-_]?(?:avatar|photo|image|pic)|(?:avatar|photo|image|pic)[-_]?(?:default|placeholder))\.[^/]+$)/i;

  const imageSource = (element) => {
    const placeholder = element instanceof HTMLImageElement && element.naturalWidth > 0 && element.naturalWidth < 8;
    const attrs = ["data-src", "data-lazy-src", "data-original", "data-original-src", "data-avatar", "data-image", "data-url"];
    const sources = placeholder ? [] : [element.currentSrc];
    sources.push(...attrs.map((name) => element.getAttribute(name)));
    if (!placeholder) sources.push(element.getAttribute("src"));
    for (const attr of ["data-srcset", "srcset"]) {
      const set = element.getAttribute(attr);
      if (set) sources.push(...set.split(/,\s+(?=\S)/).map((entry) => entry.trim().split(/\s+/)[0]));
    }
    const background = getComputedStyle(element).backgroundImage.match(/url\(["']?(.*?)["']?\)/)?.[1];
    sources.push(background);
    for (const source of sources) {
      if (!source) continue;
      if (!placeholder || !source.startsWith("data:")) {
        if (/^data:image\/(?:png|jpeg|gif|webp|avif);base64,[A-Za-z0-9+/]+=*$/i.test(source) && source.length <= 250000) return source;
      }
      try {
        const url = new URL(source, document.baseURI);
        if (url.protocol === "https:" && !iconSource.test(url.pathname) && !url.pathname.includes("/s2/favicons")) return url.href;
      } catch {}
    }
    return null;
  };

  const profileImage = (anchor, href) => {
    const key = profileKey(href);
    if (!key) return null;
    for (let card = anchor, depth = 0; card && card !== document.body && depth < 7; card = card.parentElement, depth++) {
      if (card !== anchor && [...card.querySelectorAll("a[href]")].some((link) => {
        const other = profileKey(link.href);
        return other && other !== key;
      })) break;

      const images = new Map();
      const elements = [...card.querySelectorAll(imageSelector)];
      if (card.matches(imageSelector)) elements.unshift(card);
      for (const element of elements) {
        const source = imageSource(element);
        if (source) {
          const avatar = element.hasAttribute("data-avatar") || avatarClass.test(element.className);
          images.set(source, avatar || images.get(source));
        }
      }
      if (images.size === 1) return images.keys().next().value;
      const avatars = [...images].filter(([, avatar]) => avatar);
      if (avatars.length === 1) return avatars[0][0];
      if (images.size > 1) break;
    }
    return null;
  };
  for (const el of document.body.querySelectorAll("*")) {
    if (el.tagName === "A") {
      const href = el.href;
      if (!href || !href.startsWith("http") || href.includes("idcrawl.com")) continue;
      const text = norm(el.innerText || el.textContent || "");
      const imageUrl = platformSections.includes(current) ? profileImage(el, href) : null;
      if (text || imageUrl) out.push({ section: current, text, url: href, imageUrl });
      continue;
    }
    if (el.closest("a")) continue;
    // heading text = the element's own text nodes (so "<h2><svg/>Images</h2>" still matches)
    const own = norm(Array.from(el.childNodes).filter((n) => n.nodeType === 3).map((n) => n.textContent).join(""));
    if (sectionNames.includes(own)) current = own;
    else if (RESET.includes(own)) current = null;
  }
  return out;
}

// Runs INSIDE the browser page. Clicks every "Show more ... (N more)" control that sits under a platform heading
// (Facebook, Instagram, ...), so the cards hidden behind it are in the page before the links are collected.
function clickShowMore({ sectionNames, platformSections }) {
  const RESET = ["Latest Searches", "Popular Searches", "Follow us", "Related Searches"];
  const MORE = /^Show more\b/i;
  const norm = (t) => (t || "").replace(/[\u200e\u200f\u202a-\u202e]/g, "").replace(/\s+/g, " ").trim();
  let current = null;
  let clicked = 0;
  for (const el of document.body.querySelectorAll("*")) {
    if (!el.closest("a")) {
      const own = norm(Array.from(el.childNodes).filter((n) => n.nodeType === 3).map((n) => n.textContent).join(""));
      if (sectionNames.includes(own)) { current = own; continue; }
      if (RESET.includes(own)) { current = null; continue; }
    }
    if (!platformSections.includes(current)) continue;
    if (!MORE.test(norm(el.innerText))) continue;
    if ([...el.children].some((child) => MORE.test(norm(child.innerText)))) continue; // act on the innermost element only
    const target = el.closest("button, a, [role='button']") || el;
    if (target.dataset.pgExpanded || target.disabled || target.offsetParent === null) continue;
    if (target.tagName === "A" && /^https?:/i.test(target.href || "") && !target.href.includes("idcrawl.com")) continue; // never leave the page
    target.dataset.pgExpanded = "1";
    target.click();
    clicked++;
  }
  return clicked;
}

async function expandShowMore(page) {
  let total = 0;
  for (let round = 0; round < 12; round++) {
    const clicked = await page.evaluate(clickShowMore, { sectionNames: SECTIONS, platformSections: PLATFORM_SECTIONS }).catch(() => 0);
    if (!clicked) break;
    total += clicked;
    await page.waitForLoadState("networkidle", { timeout: 4000 }).catch(() => {});
    await page.waitForTimeout(900);
  }
  console.log(`Expanded ${total} "Show more" control(s) under the platform sections`);
}

function keepPlatformLinks(all) {
  const kept = all.filter((l) => PLATFORM_SECTIONS.includes(l.section));
  const dropped = {};
  for (const l of all) {
    if (PLATFORM_SECTIONS.includes(l.section)) continue;
    const k = l.section || "outside any section";
    dropped[k] = (dropped[k] || 0) + 1;
  }
  console.log(`Links: kept ${kept.length} from the platform sections, dropped ${all.length - kept.length}`, JSON.stringify(dropped));
  const unique = new Map();
  for (const link of kept) {
    const previous = unique.get(link.url);
    if (!previous) unique.set(link.url, link);
    else {
      previous.text ||= link.text;
      previous.imageUrl ||= link.imageUrl;
      previous.avatarDataUrl ||= link.avatarDataUrl;
    }
  }
  return [...unique.values()];
}

const AVATAR_TYPES = /^(?:image\/(?:jpeg|png|gif|webp|avif))$/i;
const MAX_AVATAR_BYTES = 180 * 1024;

function inlineAvatar(value) {
  if (typeof value !== "string" || value.length > 250000) return null;
  const header = value.match(/^data:([^;]+);base64,[a-z0-9+/]+={0,2}$/i);
  return header && AVATAR_TYPES.test(header[1]) ? value : null;
}

function trackImageRequests(page) {
  const loaded = new Map();
  page.on("requestfinished", (request) => {
    if (request.resourceType() !== "image") return;
    for (let redirect = request; redirect; redirect = redirect.redirectedFrom()) loaded.set(redirect.url(), request);
  });
  return loaded;
}

function pendingSocialSections({ sectionNames, platforms }) {
  const results = document.querySelector("main") || document.body;
  const pending = new Set();
  let section = null;
  for (const line of results.innerText.split(/\r?\n/)) {
    const text = line.replace(/[\u200e\u200f\u202a-\u202e]/g, "").trim();
    if (sectionNames.includes(text)) section = text;
    else if (platforms.includes(section) && /^loading(?:\s+profiles)?[.\s\u2026]*$/i.test(text)) pending.add(section);
  }
  return [...pending];
}

async function waitForSocialSections(page, deadline) {
  const options = { sectionNames: SECTIONS, platforms: SOCIAL };
  let pending = await page.evaluate(pendingSocialSections, options);
  if (pending.length) reportProgress("waiting_for_profiles", "Waiting for more profile matches", 70);
  while (pending.length && Date.now() < deadline) {
    await page.waitForTimeout(400);
    pending = await page.evaluate(pendingSocialSections, options);
  }
  return pending;
}

async function scrollForProfiles(page) {
  // Let ordinary lazy-loading observers see each visible part of the result page.
  await page.evaluate(async () => {
    const start = window.scrollY;
    const step = Math.max(1, Math.floor(window.innerHeight * 0.85));
    for (let top = 0, i = 0; i < 150 && top < document.body.scrollHeight; top += step, i++) {
      window.scrollTo({ top, behavior: "instant" });
      await new Promise((resolve) => setTimeout(resolve, 85));
    }
    window.scrollTo({ top: start, behavior: "instant" });
  });
}

async function collectProfilesFromPage(page, loaded) {
  const deadline = Date.now() + 60_000;
  await scrollForProfiles(page);
  await waitForSocialSections(page, deadline);
  await expandShowMore(page);
  await scrollForProfiles(page);
  const pendingPlatforms = await waitForSocialSections(page, deadline);

  const links = keepPlatformLinks(await page.evaluate(collectSectionLinks, {
    sectionNames: SECTIONS, platformSections: PLATFORM_SECTIONS,
    hosts: PLATFORM_HOSTS.map(([platform, pattern]) => [platform, pattern.source]),
  }));
  const cache = new Map();
  let remaining = 3 * 1024 * 1024;
  for (const link of links) {
    const source = link.imageUrl;
    if (!source || !profileFromUrl(link.url)) continue;
    const inline = inlineAvatar(source);
    if (inline) {
      link.imageUrl = null;
      if (inline.length <= remaining) {
        link.avatarDataUrl = inline;
        remaining -= inline.length;
      }
      continue;
    }
    if (!cache.has(source)) {
      cache.set(source, null);
      const request = loaded.get(source);
      if (request && remaining > 0) {
        try {
          const response = await request.response();
          const headers = response?.headers() ?? {};
          const type = headers["content-type"]?.split(";")[0];
          if (response?.ok() && AVATAR_TYPES.test(type || "") && Number(headers["content-length"] || 0) <= MAX_AVATAR_BYTES) {
            const body = await response.body();
            if (body.length && body.length <= MAX_AVATAR_BYTES) {
              const image = "data:" + type + ";base64," + body.toString("base64");
              if (image.length <= remaining) {
                cache.set(source, image);
                remaining -= image.length;
              }
            }
          }
        } catch {}
      }
    }
    link.avatarDataUrl = cache.get(source);
  }
  return { links, pendingPlatforms };
}

async function loadResults(file) {
  if (/\.html?$/i.test(file)) {
    const browser = await chromium.launch({ channel: "chrome", headless: true });
    try {
      const page = await browser.newPage();
      const loaded = trackImageRequests(page);
      await page.goto(pathToFileURL(path.resolve(file)).href);
      const results = await collectProfilesFromPage(page, loaded);
      return { ...results, text: await page.locator("body").innerText(), requestedName: null };
    } finally {
      await browser.close();
    }
  }
  const raw = fs.readFileSync(file, "utf8");
  try {
    const j = JSON.parse(raw);
    if (j && typeof j.pageText === "string") {
      const links = j.links || [];
      return {
        links: links.some((link) => !("section" in link)) ? links : keepPlatformLinks(links),
        pendingPlatforms: Array.isArray(j.pendingPlatforms) ? j.pendingPlatforms : [],
        requestedName: j.query || null,
        text: j.pageText,
      };
    }
  } catch {}
  return { links: [], pendingPlatforms: [], requestedName: null, text: raw };
}

function splitSections(lines) {
  const map = {};
  let cur = null;
  for (const line of lines) {
    if (SECTIONS.includes(line)) { cur = line; (map[cur] = map[cur] || []); continue; }
    if (cur) map[cur].push(line);
  }
  return map;
}

function parseSocial(platformSection, lines) {
  const HANDLE_RE = /^(.*?) - @(\S+)$/; // "Name - @handle" (live-page format, no platform suffix)
  const entries = [];
  let cur = null;
  for (const l of lines) {
    if (!l || NOISE_RE.test(l) || FOUND_RE.test(l) || MORE_RE.test(l)) continue;
    let m = l.match(PLATFORM_RE); // "Name - @handle - Instagram" or "Name - Instagram"
    let start = null;
    if (m) start = { platform: m[3], title: m[1], handle: m[2] || null };
    else if ((m = l.match(HANDLE_RE)) && platformSection !== "LinkedIn") {
      if (cur && cur.handle === m[2]) continue; // repeated display line of the same profile
      start = { platform: platformSection, title: m[1], handle: m[2] };
    }
    if (start) { cur = { ...start, platform: start.platform === "X" ? "Twitter" : start.platform, details: [] }; entries.push(cur); }
    else if (cur) cur.details.push(l);
  }
  for (const e of entries) {
    // First extra line often repeats the display name (+ handle): drop it
    if (e.details.length && e.details[0].startsWith(e.title)) e.details.shift();
    const f = e.details.find((d) => /^[\d.,]+\s?[kKmM]? followers$/.test(d));
    e.followers = f ? f.replace(" followers", "") : null;
    e.details = e.details.filter((d) => d !== f);
    e.url = e.handle && /^[\w.-]+$/.test(e.handle) && URL_BUILDERS[e.platform] ? URL_BUILDERS[e.platform](e.handle) : null;
  }
  return entries;
}

function chunk(arr, n) {
  const out = [];
  for (let i = 0; i < arr.length; i += n) out.push(arr.slice(i, i + n));
  return out;
}

function parseWeb(lines) {
  const items = [];
  let cur = null;
  for (const l of lines) {
    if (!l || FOUND_RE.test(l) || MORE_RE.test(l)) continue;
    const looksLikeTitle = l.length <= 100 && l.includes(" - ");
    if (looksLikeTitle || !cur) { cur = { title: l, snippet: "" }; items.push(cur); }
    else cur.snippet += (cur.snippet ? " " : "") + l;
  }
  return items;
}

async function parseFile(file) {
  reportProgress("parsing", "Parsing search results and candidate profile links", 86);
  const { links, pendingPlatforms, requestedName, text } = await loadResults(file);
  const lines = text.split(/\r?\n/).map(clean);
  const nonEmpty = lines.filter(Boolean);
  const sections = splitSections(lines);

  const m0 = text.match(/public records for (.+?)\.\s*$/m);
  const searchedName = m0 ? m0[1] : nonEmpty[0] || null; // name the page really shows results for
  const out = { requestedName, searchedName, pendingPlatforms, sections: {} };
  if (requestedName && searchedName && requestedName.toLowerCase() !== searchedName.toLowerCase()) {
    console.warn(`WARNING: you searched "${requestedName}" but the page shows results for "${searchedName}".`);
  }
  const summary = [];

  for (const name of SECTIONS) {
    const raw = sections[name];
    if (!raw || AD_SECTIONS.has(name) || name === "Images") continue;
    const body = raw.filter((l) => l && !NOISE_RE.test(l));
    const foundLine = body.map((l) => l.match(FOUND_RE)).find(Boolean);
    const moreLine = body.map((l) => l.match(MORE_RE)).find(Boolean);
    let items = [];

    if (SOCIAL.includes(name)) items = parseSocial(name, raw);
    else if (name === "Usernames") items = body.filter((l) => !FOUND_RE.test(l) && !MORE_RE.test(l));
    else if (name === "Email Addresses") {
      items = body.map((l) => l.match(/^[\w.*+-]+@[\w.-]+\.[a-z]+$/i)).filter(Boolean).map((m) => ({ email: m[0], masked: m[0].includes("*") }));
    } else if (name === "Alumni") {
      items = chunk(body.filter((l) => !FOUND_RE.test(l)), 3).map(([n, school, place]) => ({ name: n, school, place }));
    } else if (name === "Images") {
      items = chunk(body.filter((l) => !FOUND_RE.test(l) && !MORE_RE.test(l)), 2).map(([caption, source]) => ({ caption, source }));
    } else if (name === "Web results") {
      const cut = body.indexOf("Related Searches");
      items = parseWeb((cut >= 0 ? body.slice(0, cut) : body).filter((l) => l !== "No Results"));
    }

    out.sections[name] = {
      foundOnSite: foundLine ? Number(foundLine[1]) : null,
      captured: items.length,
      hiddenBehindShowMore: moreLine ? Number(moreLine[1]) : 0,
      items,
    };
    summary.push({ section: name, foundOnSite: foundLine ? Number(foundLine[1]) : "?", captured: items.length, hiddenBehindShowMore: moreLine ? Number(moreLine[1]) : 0 });
  }

  const socialItems = SOCIAL.flatMap((platform) => out.sections[platform]?.items || []).filter((item) => item.handle);
  const handleLinks = socialItems.filter((item) => item.url).map((item) => ({ url: item.url, text: item.title, section: item.platform }));
  out.profiles = buildProfiles([...links, ...handleLinks], socialItems, sections["LinkedIn"] || [], requestedName || searchedName || "");

  // Facebook completeness check: what IDCrawl says it has vs. what we kept.
  const fb = out.sections.Facebook;
  const fbKept = out.profiles.filter((p) => p.platform === "Facebook").length;
  if (fb) {
    out.facebookCheck = { foundOnSite: fb.foundOnSite, textCards: fb.captured, stillHiddenBehindShowMore: fb.hiddenBehindShowMore, profilesKept: fbKept };
    console.log("Facebook check:", JSON.stringify(out.facebookCheck));
    if (fb.hiddenBehindShowMore > 0) console.warn(`WARNING: ${fb.hiddenBehindShowMore} Facebook result(s) are still behind "Show more".`);
    if (fb.foundOnSite != null && fbKept < fb.foundOnSite) console.warn(`WARNING: IDCrawl lists ${fb.foundOnSite} Facebook profile(s) but only ${fbKept} were kept.`);
  }
  if (links.length) {
    const strongP = out.profiles.filter((x) => x.match === "strong");
    console.log(`\nProfiles: ${out.profiles.length} found, ${strongP.length} match the full name "${requestedName || searchedName}":`);
    for (const x of strongP) console.log(`  [${x.platform}] ${x.name}${x.headline ? " - " + x.headline : ""}\n      ${x.url}`);
    out.profileLinks = groupLinks(links, requestedName || searchedName || "");
    const strong = Object.values(out.profileLinks).flat().filter((l) => l.strongMatch);
    out.strongMatches = strong;
    console.log(`Links: ${links.length} total, ${Object.values(out.profileLinks).flat().length} after removing ads, ${strong.length} contain the full name.`);
  }

  fs.writeFileSync(path.join(OUTPUT_DIR, "parse-idcrawl-results.json"), JSON.stringify(out, null, 2));
  reportProgress(pendingPlatforms.length ? "partial" : "complete", `Found ${out.profiles.length} social profiles`, 100);
  console.table(summary);
  console.log("Saved parse-idcrawl-results.json");
}

// ---------------- search ----------------
const RAW_FILE = path.join(OUTPUT_DIR, "idcrawl-raw.json");
// "--headless" = background mode. It does NOT use Playwright's true headless (the site blocks that);
// it launches the normal Chrome (headless: false) with the window parked off-screen, so nothing shows on your screen.
const HEADLESS = process.argv.includes("--headless");
const VISIBLE = !HEADLESS && process.argv.includes("--visible"); // show the Chrome window (default: window is parked off-screen)
const slugify = (s) =>
  s.trim().toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

class DiscoveryError extends Error {}

async function searchIdcrawl(query) {
  reportProgress("launching_browser", "Launching Chrome for IDCrawl", 5);
  const browser = await chromium.launch({
    channel: "chrome",
    headless: false, // always a real Chrome window; background mode just hides it off-screen
    ignoreDefaultArgs: ["--enable-automation"],
    args: [
      "--disable-blink-features=AutomationControlled",
      ...(VISIBLE
        ? []
        : [
            "--window-position=-32000,-32000",
            "--window-size=1400,900",
            // keep the page rendering even though its window is off-screen
            "--disable-backgrounding-occluded-windows",
            "--disable-renderer-backgrounding",
            "--disable-background-timer-throttling",
          ]),
    ],
  });
  const context = await browser.newContext({
    viewport: { width: 1400, height: 900 },
    locale: "en-US",
  });
  const page = await context.newPage();
  const loaded = trackImageRequests(page);
  let loading = "the search page";
  try {
    reportProgress("opening_search", "Opening IDCrawl search page", 15);
    const resp = await page.goto("https://www.idcrawl.com/", { waitUntil: "domcontentloaded" });
    const wafAction = resp?.headers()["x-amzn-waf-action"];
    const browserVerification = wafAction === "challenge" || wafAction === "captcha";
    if (resp && !resp.ok()) {
      throw new DiscoveryError(browserVerification
        ? "IDCrawl requires browser verification."
        : `IDCrawl returned HTTP ${resp.status()} while opening the search page.`);
    }

    loading = "the search form";
    const inputs = page.locator('input[type="text"]:visible, input[type="search"]:visible, input:not([type]):visible');
    try {
      await inputs.first().waitFor({ timeout: 30000 });
    } catch (error) {
      if (browserVerification && error instanceof errors.TimeoutError) {
        throw new DiscoveryError("IDCrawl's search form did not load after a browser verification challenge.");
      }
      throw error;
    }
    const info = await inputs.evaluateAll((els) => els.map((e) => ({
      name: e.name,
      id: e.id,
      placeholder: e.placeholder,
      ariaLabel: e.getAttribute("aria-label") || "",
      labels: Array.from(e.labels || []).map((label) => label.innerText).join(" "),
    })));
    console.log("Input fields found:", JSON.stringify(info));

    reportProgress("submitting_query", "Submitting the exact name search", 30);
    const fieldText = (index) => `${info[index].name} ${info[index].id} ${info[index].placeholder} ${info[index].ariaLabel} ${info[index].labels}`.toLowerCase();
    const firstIndex = info.findIndex((_, index) => /first.?name|given.?name|forename|fname/.test(fieldText(index)));
    const lastIndex = info.findIndex((_, index) => /last.?name|family.?name|surname|lname/.test(fieldText(index)));
    const fullNameIndex = info.findIndex((_, index) => /full.?name|search.?name|name.?search/.test(fieldText(index)));
    const dedicatedNameField = page.locator('input[placeholder="First and last name"]:visible').first();
    const hasDedicatedNameField = await page.locator('input[placeholder="First and last name"]:visible').count() > 0;

    if (hasDedicatedNameField) {
      await dedicatedNameField.fill(query);
    } else if (fullNameIndex >= 0) {
      await inputs.nth(fullNameIndex).fill(query);
    } else if (firstIndex >= 0 && lastIndex >= 0 && firstIndex !== lastIndex) {
      const splitIndex = query.search(/\s/);
      const firstName = splitIndex < 0 ? query : query.slice(0, splitIndex);
      const lastName = splitIndex < 0 ? "" : query.slice(splitIndex + 1);
      await inputs.nth(firstIndex).fill(firstName);
      await inputs.nth(lastIndex).fill(lastName);
    } else if (info.length === 1) {
      await inputs.first().fill(query);
    } else {
      throw new DiscoveryError("IDCrawl's name fields could not be identified. The search was not submitted.");
    }

    const enteredValues = await inputs.evaluateAll((els) => els.map((e) => e.value));
    const enteredName = hasDedicatedNameField
      ? await dedicatedNameField.inputValue()
      : fullNameIndex >= 0 || info.length === 1
        ? enteredValues[Math.max(0, fullNameIndex)]
        : `${enteredValues[firstIndex]}${enteredValues[lastIndex] ? ` ${enteredValues[lastIndex]}` : ""}`;
    if (enteredName !== query) {
      throw new DiscoveryError("IDCrawl's name fields did not preserve the full name. The search was not submitted.");
    }
    const searchInput = hasDedicatedNameField
      ? dedicatedNameField
      : inputs.nth(fullNameIndex >= 0 ? fullNameIndex : lastIndex >= 0 ? lastIndex : firstIndex >= 0 ? firstIndex : 0);

    // Submit like the original working version: press Enter in the field.
    // If the page does not move on, fall back to the submit button of the same form (short timeout, never hangs).
    await page.screenshot({ path: path.join(OUTPUT_DIR, "before-submit.png") });
    loading = "the search results";
    const urlBefore = page.url();
    await searchInput.press("Enter");
    await page.waitForURL((u) => u.toString() !== urlBefore, { timeout: 8000 }).catch(async () => {
      console.warn("Enter did not navigate; trying the form's submit button.");
      const form = searchInput.locator("xpath=ancestor::form").first();
      const scope = (await form.count()) ? form : page;
      const submit = scope
        .locator('button:visible, input[type="submit"]:visible')
        .filter({ hasText: /search/i })
        .first();
      try {
        if (await submit.count()) await submit.click({ timeout: 5000 });
      } catch (e) {
        console.warn("Submit button click failed:", e.message);
      }
    });

    await page.waitForLoadState("networkidle", { timeout: 30000 }).catch(() => {});
    await page.waitForTimeout(3000);
    reportProgress("collecting_candidates", "Collecting visible profile matches", 65);

    const body = (await page.locator("body").innerText()).slice(0, 3000);
    if (/403 forbidden|captcha|verify you are human|checking your browser|access denied/i.test(body)) {
      throw new DiscoveryError("IDCrawl restricted access to the results. Continue with public search or try profile discovery later.");
    }

    // keep only the links under Instagram / Twitter / Facebook / TikTok / LinkedIn / Pinterest / Poshmark / Web results; drop the Images block
    const { links, pendingPlatforms } = await collectProfilesFromPage(page, loaded);

    const queryMatchesPage = page.url().toLowerCase().includes(slugify(query));
    if (!queryMatchesPage) console.warn(`WARNING: the site searched ${page.url()} instead of /${slugify(query)} (a shorter name).`);

    const raw = {
      query, queryMatchesPage, pageUrl: page.url(), title: await page.title(), links, pendingPlatforms,
      pageText: (await page.locator("main, body").first().innerText()).slice(0, 250000),
    };
    fs.writeFileSync(RAW_FILE, JSON.stringify(raw, null, 2));
    reportProgress("parsing", "Search finished; parsing profile candidates", 82);
    return RAW_FILE;
  } catch (e) {
    const failureMessage = e instanceof DiscoveryError ? e.message
      : e instanceof errors.TimeoutError ? `IDCrawl timed out while loading ${loading}.`
      : "IDCrawl could not finish profile discovery. See the local discovery log.";
    reportProgress("failed", failureMessage.slice(0, 240), 100);
    try { await page.screenshot({ path: path.join(OUTPUT_DIR, "debug.png"), fullPage: true, timeout: 5000 }); console.error("Saved debug.png"); } catch {}
    const holdSeconds = Math.min(Number(process.env.IDCRAWL_DEBUG_HOLD_SECONDS || 0), 60);
    if (VISIBLE && holdSeconds > 0) {
      reportProgress("paused_for_review", `${failureMessage} Browser stays visible for ${holdSeconds} seconds.`, 100);
      await page.waitForTimeout(holdSeconds * 1000).catch(() => {});
      reportProgress("failed", failureMessage, 100);
    }
    try {
      console.error("Page was:", page.url(), "|", await page.title());
      console.error("Page text starts with:", (await page.locator("body").innerText()).slice(0, 300).replace(/\s+/g, " "));
    } catch {}
    throw e;
  } finally {
    await browser.close();
  }
}

// ---------------- main ----------------
(async () => {
  const args = process.argv.slice(2).filter((a) => a !== "--visible" && a !== "--headless");
  if (!args.length) { console.error('Usage: node idcrawl.js "First Last"   or   node idcrawl.js --parse file'); process.exit(1); }
  try {
    const file = args[0] === "--parse" ? args[1] : await searchIdcrawl(args.join(" "));
    if (!file) throw new Error("--parse needs a file path");
    await parseFile(file);
  } catch (e) {
    console.error("Error:", e.message);
    process.exitCode = 1;
  }
})();
