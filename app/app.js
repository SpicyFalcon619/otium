"use strict";
/* Otium. Plain JavaScript, no build step. Talks to tracker.py on 127.0.0.1. */

const KINDS = {
  movie:    { label: "Movies",   one: "Film",      doing: "Watching",  plan: "Plan to watch", done: "Watched" },
  tv:       { label: "TV",       one: "Series",    doing: "Watching",  plan: "Plan to watch", done: "Watched" },
  anime:    { label: "Anime",    one: "Anime",     doing: "Watching",  plan: "Plan to watch", done: "Watched" },
  manga:    { label: "Manga",    one: "Manga",     doing: "Reading",   plan: "Plan to read",  done: "Read" },
  game:     { label: "Games",    one: "Game",      doing: "Playing",   plan: "Want to play",  done: "Finished" },
  book:     { label: "Books",    one: "Book",      doing: "Reading",   plan: "Plan to read",  done: "Read" },
  music:    { label: "Music",    one: "Track",     doing: "On repeat", plan: "To listen",     done: "Heard" },
  learning: { label: "Learning", one: "Course",    doing: "Learning",  plan: "To start",      done: "Finished" },
};
// The nine places a title can live. `srcs` are the connector names behind each site.
// `peer`: sites that each keep a copy of the same history, so a title missing on one of them is a real gap.
// Stores (Steam, Epic) and Spotify are not peers: a game on Steam is not "missing" on Epic.
const SITES = [
  { key: "simkl",      name: "Simkl",       short: "Simkl",   kinds: ["movie", "tv", "anime"], srcs: ["simkl"], peer: true },
  { key: "imdb",       name: "IMDb",        short: "IMDb",    kinds: ["movie", "tv"],          srcs: ["imdb"], peer: true },
  { key: "letterboxd", name: "Letterboxd",  short: "Lbxd",    kinds: ["movie"],                srcs: ["letterboxd"], peer: true },
  { key: "mal",        name: "MyAnimeList", short: "MAL",     kinds: ["anime", "manga"],       srcs: ["mal"], peer: true },
  { key: "anilist",    name: "AniList",     short: "AniList", kinds: ["anime", "manga"],       srcs: ["anilist"], peer: true },
  { key: "steam",      name: "Steam",       short: "Steam",   kinds: ["game"],                 srcs: ["steam", "steam_local"] },
  { key: "epic",       name: "Epic Games",  short: "Epic",    kinds: ["game"],                 srcs: ["epic"] },
  { key: "spotify",    name: "Spotify",     short: "Spotify", kinds: ["music"],                srcs: ["spotify"] },
  { key: "duolingo",   name: "Duolingo",    short: "Duo",     kinds: ["learning"],             srcs: ["duolingo"] },
];
const SRC_NAME = { simkl: "Simkl", imdb: "IMDb", letterboxd: "Letterboxd", mal: "MyAnimeList", anilist: "AniList", steam: "Steam",
  steam_local: "Steam", epic: "Epic Games", riot: "Riot Games", spotify: "Spotify", duolingo: "Duolingo", manual: "Added by you", history: "Your notes" };
const STATUS_ORDER = ["in_progress", "planned", "completed", "paused", "dropped", "saved", "unknown"];
const statusLabel = (s, m) => {
  const k = KINDS[m] || KINDS.movie;
  return { in_progress: k.doing, planned: k.plan, completed: k.done, paused: "Paused", dropped: "Dropped", saved: "Saved", unknown: "No status" }[s] || s;
};

const profileName = () => S.status?.services?.profile?.name || "there";
const S = { lib: null, status: null, gaps: null, route: "overview", arg: "", kind: "all", fStatus: "all", sort: "smart",
  view: store("view", "grid"), q: "", limit: 140, scroll: {}, job: false };

/* ---------------------------------------------------------------- helpers */
function store(k, d, v) { try { if (v === undefined) return localStorage.getItem("eh-" + k) || d; localStorage.setItem("eh-" + k, v); } catch { return d; } }
const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const icon = (n) => `<svg aria-hidden="true"><use href="#i-${n}"/></svg>`;
const fmt = (n, d = 0) => (n == null || Number.isNaN(n) ? "–" : Number(n).toLocaleString("en-GB", { minimumFractionDigits: d, maximumFractionDigits: d }));
const plural = (n, one, many = one + "s") => `${fmt(n)} ${n === 1 ? one : many}`;
function toast(msg, undo) {
  const t = $("#toast"); t.textContent = msg; clearTimeout(toast.t);
  if (undo) { const b = document.createElement("button"); b.textContent = "Undo"; b.onclick = async () => { t.classList.remove("show"); try { await undo(); } catch (e) { toast("Could not undo it: " + e.message); } }; t.append(b); }
  t.classList.add("show"); toast.t = setTimeout(() => t.classList.remove("show"), undo ? 6500 : 3200);
}
function when(iso) {
  if (!iso) return "–";
  const d = new Date(iso.length === 10 ? iso + "T12:00:00" : iso), now = new Date();
  const days = Math.round((now - d) / 864e5);
  if (days < 1 && iso.length > 10) return d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" }) + " today";
  if (days <= 0) return "Today";
  if (days === 1) return "Yesterday";
  if (days < 7) return `${days} days ago`;
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: d.getFullYear() === now.getFullYear() ? undefined : "numeric" });
}

async function api(path, body) {
  const res = await fetch("/api/" + path, body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || res.statusText);
  return data;
}
async function load() {
  const [lib, status, gaps] = await Promise.all([api("library"), api("status"), api("gaps")]);
  Object.assign(S, { lib, status, gaps });
  loadWorld(); loadRadar();                                         // these arrive on their own time and fill in
  chrome(); render(!S.loadedOnce); S.loadedOnce = true;
}

/* ---------------------------------------------------------------- derived data */
const all = () => (S.lib?.items || []).filter((i) => !i.hidden);
const srcCount = (name) => (S.lib?.sources || []).find((s) => s.name === name)?.count || 0;
const siteOn = (site) => site.srcs.some((s) => srcCount(s) > 0);
const onSite = (it, site) => it.sources.some((s) => site.srcs.includes(s.name));
function sitesFor(it) { return SITES.filter((s) => s.peer && s.kinds.includes(it.medium) && siteOn(s)); }
function marks(it) {
  const list = sitesFor(it);
  if (list.length < 2) return "";
  return `<span class="marks" aria-label="${esc(list.map((s) => `${s.name}: ${onSite(it, s) ? "has it" : "missing"}`).join(", "))}">${
    list.map((s) => `<i class="mk${onSite(it, s) ? "" : " miss"}" title="${esc(s.name)}${onSite(it, s) ? "" : ": missing"}"></i>`).join("")}</span>`;
}
const hours = (it) => (it.progress?.unit === "minutes" ? it.progress.done / 60 : null);
function progText(it) {
  const p = it.progress; if (!p) return "";
  if (p.unit === "minutes") return `${fmt(p.done / 60, p.done < 600 ? 1 : 0)} h played`;
  if (p.unit === "XP") return `${fmt(p.done)} XP`;
  return p.total ? `${fmt(p.done)} of ${fmt(p.total)} ${p.unit}` : `${fmt(p.done)} ${p.unit}`;
}
const lastActive = (it) => { const d = it.dates || {}; return d.last || d.finished || d.rated || d.added || ""; };
function hit(it, q) {
  if (!q) return true;
  const hay = [it.title, it.creator, it.year, (it.genres || []).join(" "), it.extra?.alt_title, it.notes, (it.tags || []).join(" ")].join(" ").toLowerCase();
  return q.toLowerCase().split(/\s+/).every((w) => hay.includes(w));
}
function sorted(list) {
  const f = {
    smart: (a, b) => STATUS_ORDER.indexOf(a.status) - STATUS_ORDER.indexOf(b.status) || lastActive(b).localeCompare(lastActive(a)) || a.title.localeCompare(b.title),
    recent: (a, b) => lastActive(b).localeCompare(lastActive(a)) || a.title.localeCompare(b.title),
    rating: (a, b) => (b.rating ?? -1) - (a.rating ?? -1) || a.title.localeCompare(b.title),
    title: (a, b) => a.title.localeCompare(b.title),
    year: (a, b) => (b.year || 0) - (a.year || 0) || a.title.localeCompare(b.title),
    played: (a, b) => (hours(b) ?? -1) - (hours(a) ?? -1) || a.title.localeCompare(b.title),
    listens: (a, b) => (b.extra?.listens ?? -1) - (a.extra?.listens ?? -1) || (a.extra?.position ?? 999) - (b.extra?.position ?? 999) || a.title.localeCompare(b.title),
    xp: (a, b) => (b.progress?.done ?? -1) - (a.progress?.done ?? -1) || a.title.localeCompare(b.title),
  }[S.sort] || (() => 0);
  return [...list].sort(f);
}
const gapTotal = () => Object.values(S.gaps?.gaps || {}).reduce((a, v) => a + v.length, 0);

/* ---------------------------------------------------------------- art */
// A cover that fails to load falls back to the store header once, then to the typeset label.
const IMG_FALLBACK = `onerror="if(this.dataset.f){this.src=this.dataset.f;this.dataset.f=''}else this.remove()"`;
// Every image comes through the tracker's disk cache: instant after the first time, and same-origin so its colour can be read.
const src = (u) => (u && /^https:\/\//.test(u) ? `/img?u=${encodeURIComponent(u)}` : u || "");
function img(it) { return it.poster ? `<img loading="lazy" decoding="async" alt="" src="${esc(src(it.poster))}" data-f="${esc(src(it.extra?.header || ""))}" ${IMG_FALLBACK}>` : ""; }
// Each language course gets a cover set in its own name and script, on a flat field of its own colour.
const LANGS = {
  es: ["Español", "#b5482a"], de: ["Deutsch", "#3d3a36"], en: ["English", "#2f5d8a"], ja: ["日本語", "#a32630"],
  ca: ["Català", "#b08a1e"], hv: ["Valyrio", "#5c1f1f"], yi: ["ייִדיש", "#2d6a6a"], it: ["Italiano", "#2f6b3f"],
  ko: ["한국어", "#33507a"], ga: ["Gaeilge", "#3f6b2e"], fr: ["Français", "#2c4f7c"], pt: ["Português", "#2e6b4f"],
  hi: ["हिन्दी", "#b5652a"], bn: ["বাংলা", "#2e6b4f"], zh: ["中文", "#a32630"], ru: ["Русский", "#4a4f57"],
};
function cover(it) {
  if (it.medium === "learning") {
    const code = it.extra?.learning;
    const [word, col] = LANGS[code] || [it.title, "#333"];
    const n = [...word].length * (/[぀-鿿가-힯]/.test(word) ? 1.7 : 1);
    return `<span class="lang" style="background:${col}"><b lang="${esc(code || "")}" style="--n:${n.toFixed(1)}">${esc(word)}</b><small>${esc(it.title)}</small></span>`;
  }
  return `<span class="lbl"><em>${esc(KINDS[it.medium]?.one || "")}</em>${esc(it.title)}</span>${img(it)}`;
}
function art(it, cls = "") {
  const sq = ["music", "learning"].includes(it.medium);
  return `<span class="art${sq ? " sq" : ""}${cls ? " " + cls : ""}">${cover(it)}</span>`;
}

/* ---------------------------------------------------------------- shell */
function chrome() {
  document.querySelectorAll("[data-nav]").forEach((a) => a.setAttribute("aria-current", a.dataset.nav === navKey() ? "page" : "false"));
  $("#scope").textContent = profileName() === "there" ? "" : profileName();
  paintChip();
}
const navKey = () => ({ item: "library", title: "discover", deck: "discover" }[S.route] || S.route);
function parseHash() {
  const h = decodeURIComponent(location.hash.slice(1)) || "overview";
  let [route, ...rest] = h.split("/");
  if (route === "sources") route = "connections";                 // the old addresses still work
  if (route === "cross-sync") { route = "connections"; rest = ["sync"]; }
  S.route = ["overview", "discover", "deck", "title", "calendar", "library", "item", "you", "connections"].includes(route) ? route : "overview";
  S.arg = rest.join("/");
  if (S.route === "library") {
    const k = S.arg && KINDS[S.arg] ? S.arg : "all";
    if (k !== S.kind) { S.kind = k; S.fStatus = "all"; S.limit = 140; S.list = null; S.asc = false; S.sort = { game: "played", music: "listens", learning: "xp" }[k] || "smart"; }
  }
}
function setTitle(t) { document.title = `${t} · Otium`; }

function render(animate = false) {
  const v = $("#view");
  const draw = () => {
    ({ overview: renderOverview, library: renderLibrary, item: renderItem, discover: renderDiscover, deck: renderDeck, title: renderTitle, calendar: renderCalendar, you: renderYou, connections: renderConnections }[S.route] || renderOverview)(v);
    chrome(); stagger(v);
    const h = v.querySelector(".hero, .deck"); if (h) applyTint(h, h.querySelector(".hero-cover img, .deck-cover img"));
    const o = v.querySelector(".obj"), lang = o?.querySelector(".lang");
    document.body.classList.remove("tinted"); document.body.style.removeProperty("--amb");
    if (lang) { document.body.style.setProperty("--amb", lang.style.background); document.body.classList.add("tinted"); }
    else if (o) applyTint(document.body, o.querySelector("img"));
    if (animate) { v.classList.remove("arrive"); void v.offsetWidth; v.classList.add("arrive"); countUp(v); }
  };
  if (animate && document.startViewTransition && !reduce.matches) { const t = document.startViewTransition(draw); t.ready.catch(() => {}); t.finished.catch(() => {}); }   // a quick second click skips the first fade
  else draw();
}

function ledger(items) {
  const kinds = Object.keys(KINDS).filter((k) => items.some((i) => i.medium === k) || SITES.some((s) => s.kinds.includes(k) && siteOn(s)));
  if (!kinds.length) return `<div class="empty-box">Nothing synced yet. Press Sync, or connect a site under Sources.</div>`;
  const head = SITES.map((s) => `<th class="${siteOn(s) ? "on" : ""}" title="${esc(s.name)}${siteOn(s) ? "" : " (not connected)"}">${esc(s.short)}</th>`).join("");
  const rows = kinds.map((k) => {
    const of = items.filter((i) => i.medium === k);
    const cells = SITES.map((s) => {
      if (!s.kinds.includes(k)) return `<td class="cell na">·</td>`;
      if (!siteOn(s)) return `<td class="cell off">–</td>`;
      const n = of.filter((i) => onSite(i, s)).length;
      const share = of.length ? n / of.length : 0;
      return `<td class="cell"><b>${fmt(n)}</b>${of.length ? `<i class="track"></i><i style="width:${Math.max(n ? 3 : 0, share * 34)}px"></i>` : ""}</td>`;
    }).join("");
    return `<tr class="row" data-go="library/${k}" tabindex="0"><td class="kind">${esc(KINDS[k].label)}</td>${cells}<td class="tot num">${fmt(of.length)}</td></tr>`;
  }).join("");
  return `<div class="ledger-wrap"><table class="ledger"><thead><tr><th>Kind</th>${head}<th class="total">In library</th></tr></thead><tbody>${rows}</tbody></table></div>
    <div class="ledger-key"><span><i class="sw-bar"></i>share of that kind on the site</span><span>– site not connected</span><span><b class="sw-na">·</b> site does not track it</span></div>`;
}

/* ---------------------------------------------------------------- delight: on this day, player, motion */
function greeting() {
  const h = new Date().getHours();
  return h < 5 ? "Up late" : h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : h < 22 ? "Good evening" : "Late night";
}
function onThisDay(items) {
  const now = new Date(), y = now.getFullYear();
  const key = (d) => d.slice(5, 10);
  const today = now.toISOString().slice(5, 10);
  const near = new Set([-3, -2, -1, 0, 1, 2, 3].map((o) => { const d = new Date(now); d.setDate(d.getDate() + o); return d.toISOString().slice(5, 10); }));
  const hits = [];
  for (const it of items) {
    if (it.medium === "music" || it.medium === "learning") continue;
    for (const [what, d] of [["finished", it.dates?.finished], ["rated", it.dates?.rated], [it.medium === "game" ? "played" : ["manga", "book"].includes(it.medium) ? "read" : "watched", it.dates?.last]]) {
      if (!d || d.length < 10 || Number(d.slice(0, 4)) >= y || !near.has(key(d))) continue;
      hits.push({ it, what, d, exact: key(d) === today });
      break;
    }
  }
  if (!hits.length) return "";
  hits.sort((a, b) => b.exact - a.exact || b.d.localeCompare(a.d));
  const exact = hits.some((h) => h.exact);
  return `<section class="otd" aria-labelledby="h-otd">
    <h2 class="sec-head" id="h-otd">${exact ? "On this day" : "This week, in years past"} <span class="meta">${plural(hits.length, "title")}</span></h2>
    <div class="otd-row">${hits.slice(0, 8).map((h, n) => `<a class="otd-item" href="#item/${encodeURIComponent(h.it.id)}" style="--i:${n}">
      ${art(h.it)}<span class="otd-when">${y - Number(h.d.slice(0, 4))} ${y - Number(h.d.slice(0, 4)) === 1 ? "year" : "years"} ago</span>
      <span class="otd-t">${esc(h.it.title)}</span><span class="otd-w">${esc(h.what)} ${esc(new Date(h.d + "T12:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }))}</span></a>`).join("")}</div>
  </section>`;
}
/* The player: Spotify's own embed, docked at the bottom. Full songs when you are logged in to Spotify in this browser. */
function play(id, title) {
  let dock = document.getElementById("dock");
  if (!dock) { dock = document.createElement("div"); dock.id = "dock"; document.body.appendChild(dock); }
  dock.innerHTML = `<iframe title="Spotify player: ${esc(title || "track")}" src="https://open.spotify.com/embed/track/${encodeURIComponent(id)}?utm_source=generator&theme=0&autoplay=1" allow="autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture" loading="eager"></iframe>
    <button class="icon-btn" data-act="closeplayer" aria-label="Close the player">${icon("close")}</button>`;
  dock.classList.add("on"); document.body.classList.add("has-dock");
}
/* Colour from the artwork: the hero, a title's page and a hovered cover take the colour of their own image */
const TINTS = new Map();
function tintOf(imgEl) {
  if (!imgEl || !imgEl.complete || !imgEl.naturalWidth) return null;
  if (TINTS.has(imgEl.src)) return TINTS.get(imgEl.src);
  try {
    const c = document.createElement("canvas"); c.width = c.height = 12;
    const x = c.getContext("2d", { willReadFrequently: true }); x.drawImage(imgEl, 0, 0, 12, 12);
    const d = x.getImageData(0, 0, 12, 12).data; let r = 0, g = 0, b = 0, w = 0;
    for (let i = 0; i < d.length; i += 4) {           // weight saturated, mid-bright pixels: the colour you notice
      const R = d[i], G = d[i + 1], B = d[i + 2], mx = Math.max(R, G, B), mn = Math.min(R, G, B);
      const k = ((mx - mn) / 255 + 0.08) * (mx > 30 && mx < 245 ? 1 : 0.2);
      r += R * k; g += G * k; b += B * k; w += k;
    }
    if (!w) return null;
    let col = [r / w, g / w, b / w];
    const m = Math.max(...col); if (m < 150) col = col.map((v) => v * (150 / Math.max(m, 1)));  // lift dark covers
    const out = `rgb(${col.map((v) => Math.round(Math.min(255, v))).join(",")})`;
    TINTS.set(imgEl.src, out); return out;
  } catch { return null; }
}
function applyTint(host, imgEl) {
  const run = () => { const t = tintOf(imgEl); if (t) { host.style.setProperty("--amb", t); host.classList.add("tinted"); } };
  if (!imgEl) return; if (imgEl.complete) run(); else imgEl.addEventListener("load", run, { once: true });
}
document.addEventListener("pointerover", (e) => {
  const tile = e.target.closest(".tile, .pl, .otd-item"); if (!tile || tile.classList.contains("tinted")) return;
  applyTint(tile, tile.querySelector("img"));
}, { passive: true });

setInterval(() => {
  const el = document.querySelector(".hello[data-hellos]"); if (!el || document.hidden) return;
  const list = JSON.parse(el.dataset.hellos); const n = ((Number(el.dataset.n) || 0) + 1) % list.length; el.dataset.n = n;
  const [w, r, code] = list[n]; const sub = el.nextElementSibling;
  el.classList.add("out");
  setTimeout(() => { el.textContent = w; el.lang = code; if (sub) sub.textContent = `${r ? r + " · " : ""}hello in ${list.length} of your languages`; el.classList.remove("out"); }, reduce.matches ? 0 : 260);
}, 2600);

/* Motion: tilt covers toward the pointer, count numbers up, stagger what arrives */
const reduce = matchMedia("(prefers-reduced-motion: reduce)");
document.addEventListener("pointermove", (e) => {
  if (reduce.matches || e.pointerType !== "mouse") return;
  const el = e.target.closest(".tilt, .tile .art, .pl .art, .otd-item .art");
  document.querySelectorAll(".tilting").forEach((x) => { if (x !== el) { x.classList.remove("tilting"); x.style.transform = ""; } });
  if (!el) return;
  const r = el.getBoundingClientRect(), x = (e.clientX - r.left) / r.width - 0.5, y = (e.clientY - r.top) / r.height - 0.5;
  el.classList.add("tilting");
  el.style.transform = `perspective(700px) rotateY(${x * 9}deg) rotateX(${-y * 9}deg) translateY(-3px)`;
  el.style.setProperty("--gx", `${(x + 0.5) * 100}%`); el.style.setProperty("--gy", `${(y + 0.5) * 100}%`);
}, { passive: true });
function countUp(root = document) {
  if (reduce.matches) return;
  root.querySelectorAll(".kpi .v:not([data-nocount])").forEach((el) => {
    const node = [...el.childNodes].find((n) => n.nodeType === 3 && /\d/.test(n.textContent));
    if (!node) return;
    const target = Number(node.textContent.replace(/,/g, "")); if (!target || target < 3) return;
    const t0 = performance.now(), dur = 700 + Math.min(500, Math.log10(target) * 160);
    const step = (t) => { const k = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - k, 3); node.textContent = fmt(Math.round(target * e)); if (k < 1) requestAnimationFrame(step); };
    requestAnimationFrame(step);
  });
}
function stagger(root = document) {
  root.querySelectorAll(".shelf .tile, .mlist .mrow, .rlist .ritem, .blist .brow, .pls .pl").forEach((el, i) => el.style.setProperty("--i", Math.min(i, 24)));
}

/* ---------------------------------------------------------------- you: what your own data says about your taste */
function renderYou(v) {
  setTitle("You");
  const tab = ["diary", "numbers"].includes(S.arg) ? S.arg : "taste";
  const tabs = `<div class="tabs" role="tablist">${[["taste", "Taste"], ["diary", "Diary and goals"], ["numbers", "Numbers"]].map(([k, l]) => `<button role="tab" data-ytab="${k}" aria-selected="${tab === k}">${l}</button>`).join("")}</div>`;
  if (tab !== "taste") {
    v.innerHTML = `<div class="title-row"><div><h1>You</h1><p class="sub">${tab === "diary" ? "What you finished and when, in your own words if you like." : "What is in your library and where it lives."}</p></div></div>${tabs}${tab === "diary" ? renderDiary() : renderNumbers()}`;
    return;
  }
  const items = all();
  const screen = items.filter((i) => ["movie", "tv", "anime"].includes(i.medium));
  const rated = screen.filter((i) => i.rating != null);
  const y = new Date().getFullYear();
  const inYear = (i) => [i.dates?.finished, i.dates?.last, i.dates?.rated].some((d) => d && d.startsWith(String(y)));
  const doneThisYear = screen.filter((i) => i.status === "completed" && inYear(i));
  const music = items.filter((i) => i.medium === "music");
  const yearSlug = (S.lib?.meta?.["spotify-made-for-you"] || []).find((p) => p.name === `Your Top Songs ${y}`)?.slug;
  const songOfYear = yearSlug ? music.find((i) => i.extra?.["rank:" + yearSlug] === 1) : null;
  const games = items.filter((i) => hours(i)).sort((a, b) => hours(b) - hours(a));
  const duo = items.find((i) => i.medium === "learning");

  // genres by your own average rating (at least 5 rated titles in the genre)
  const g = {};
  for (const i of rated) for (const name of i.genres || []) { const k = name.trim(); (g[k] = g[k] || []).push(i.rating); }
  const genres = Object.entries(g).filter(([, r]) => r.length >= 5).map(([k, r]) => [k, r.reduce((a, b) => a + b, 0) / r.length, r.length])
    .sort((a, b) => b[1] - a[1] || b[2] - a[2]);
  // rating spread 1..10
  const dist = Array.from({ length: 10 }, (_, n) => rated.filter((i) => Math.round(i.rating) === n + 1).length);
  const dmax = Math.max(...dist, 1);
  // decades
  const dec = {};
  for (const i of screen) if (i.year && i.status === "completed") { const d = Math.floor(i.year / 10) * 10; (dec[d] = dec[d] || []).push(i); }
  const decades = Object.entries(dec).sort((a, b) => a[0] - b[0]);
  const decMax = Math.max(...decades.map(([, l]) => l.length), 1);
  // disagreements with the crowd
  const crowd = (i) => Number(i.extra?.imdb_rating) || Number(i.extra?.tmdb_score) || (i.extra?.public_score ? i.extra.public_score / 10 : null);
  const diffs = rated.map((i) => [i, crowd(i)]).filter(([, c]) => c).map(([i, c]) => [i, c, i.rating - c]);
  const loveMore = [...diffs].sort((a, b) => b[2] - a[2]).slice(0, 5);
  const loveLess = [...diffs].sort((a, b) => a[2] - b[2]).slice(0, 5);
  const tens = rated.filter((i) => i.rating >= 10).sort((a, b) => (b.year || 0) - (a.year || 0));
  // artists by plays, and by how many of their songs you liked
  const byArtist = {};
  for (const i of music) for (const a of (i.creator || "").split(/,\s*/).filter(Boolean)) { const x = (byArtist[a] = byArtist[a] || { plays: 0, liked: 0 }); x.plays += i.extra?.listens || 0; if (i.extra?.liked) x.liked++; }
  const artists = Object.entries(byArtist).sort((a, b) => b[1].plays - a[1].plays || b[1].liked - a[1].liked).slice(0, 8);
  const amax = Math.max(...artists.map(([, x]) => x.plays), 1);
  const dirs = {};
  for (const i of screen) if (i.medium === "movie" && i.creator && i.status === "completed") for (const d of i.creator.split(/,\s*/)) (dirs[d] = dirs[d] || []).push(i);
  const directors = Object.entries(dirs).filter(([, l]) => l.length >= 2).sort((a, b) => b[1].length - a[1].length).slice(0, 6);
  const avg = rated.length ? rated.reduce((a, i) => a + i.rating, 0) / rated.length : null;
  const bar = (label, value, max, right, id) => `<div class="brow"${id ? ` data-id="${esc(id)}" role="link" tabindex="0"` : ""}><span class="n">${label}</span><span class="t"><i style="width:${Math.max(2, (value / max) * 100)}%"></i></span><span class="v">${right}</span></div>`;
  const chip = (i, note) => `<a class="ychip" href="#item/${encodeURIComponent(i.id)}">${art(i, "sm")}<span><b>${esc(i.title)}</b><small>${note}</small></span></a>`;

  v.innerHTML = `
  <div class="title-row"><div><h1>You</h1><p class="sub">What ${fmt(rated.length)} ratings, ${fmt(music.length)} songs and ${fmt(games.length)} games say about your taste.</p></div></div>
  ${tabs}
  <section class="yhero">
    <div class="yh-cell"><span class="l">Logged in ${y}</span><b>${fmt(doneThisYear.length)}</b><span class="c">films and series marked watched this year (your Simkl import counts here too)</span></div>
    <div class="yh-cell"><span class="l">Average rating</span><b>${avg != null ? fmt(avg, 1) : "–"}</b><span class="c">across ${fmt(rated.length)} titles</span></div>
    <div class="yh-cell"><span class="l">Time in games</span><b>${fmt(games.reduce((a, i) => a + hours(i), 0))}<small> h</small></b><span class="c">${games[0] ? `${esc(games[0].title)} leads` : ""}</span></div>
    <div class="yh-cell"><span class="l">Song of ${y}</span><b class="song">${songOfYear ? esc(songOfYear.title) : "–"}</b><span class="c">${songOfYear ? esc(songOfYear.creator || "") : "capture Top Songs to see it"}</span></div>
    ${duo ? `<div class="yh-cell"><span class="l">Duolingo streak</span><b>${fmt(duo.extra?.streak_days)}</b><span class="c">days without a break</span></div>` : ""}
  </section>
  <div class="ygrid">
    <section class="card" aria-labelledby="h-gen"><div class="card-head"><h2 id="h-gen">Genres you rate highest</h2><span class="meta">your average, 5 or more rated</span></div>
      <div class="blist">${genres.slice(0, 9).map(([k, a, n]) => bar(esc(k), a - 5, 5, `${fmt(a, 1)} <small>· ${n}</small>`)).join("") || `<p class="empty-line">Rate more titles to see this.</p>`}</div>
      ${genres.length > 9 ? `<p class="faint" style="margin:12px 0 0;font-size:13px">Lowest: ${genres.slice(-3).reverse().map(([k, a]) => `${esc(k)} ${fmt(a, 1)}`).join(", ")}</p>` : ""}</section>
    <section class="card" aria-labelledby="h-dist"><div class="card-head"><h2 id="h-dist">How you rate</h2><span class="meta">${fmt(rated.length)} ratings</span></div>
      <div class="hist">${dist.map((n, k) => `<div class="hb" title="${n} rated ${k + 1}"><i style="height:${(n / dmax) * 100}%"></i><span>${k + 1}</span><em>${n || ""}</em></div>`).join("")}</div>
      <p class="faint" style="margin:14px 0 0;font-size:13px">${dist[9] + dist[8]} of your ratings are a 9 or 10; ${dist.slice(0, 5).reduce((a, b) => a + b, 0)} are 5 or below.</p></section>
    <section class="card" aria-labelledby="h-more"><div class="card-head"><h2 id="h-more">You liked these more than most</h2><span class="meta">you vs IMDb or TMDB</span></div>
      <div class="ychips">${loveMore.map(([i, c, d]) => chip(i, `you ${fmt(i.rating, 0)} · them ${fmt(c, 1)} · +${fmt(d, 1)}`)).join("")}</div></section>
    <section class="card" aria-labelledby="h-less"><div class="card-head"><h2 id="h-less">And these less</h2><span class="meta">you vs IMDb or TMDB</span></div>
      <div class="ychips">${loveLess.map(([i, c, d]) => chip(i, `you ${fmt(i.rating, 0)} · them ${fmt(c, 1)} · ${fmt(d, 1)}`)).join("")}</div></section>
    <section class="card" aria-labelledby="h-dec"><div class="card-head"><h2 id="h-dec">Your decades</h2><span class="meta">finished titles by release year</span></div>
      <div class="blist">${decades.map(([d, l]) => bar(`${d}s`, l.length, decMax, fmt(l.length))).join("")}</div></section>
    <section class="card wide-v" aria-labelledby="h-art"><div class="card-head"><h2 id="h-art">Artists you play most</h2><span class="meta">plays in your all-time top songs</span></div>
      <div class="blist">${artists.map(([a, x]) => bar(esc(a), x.plays, amax, `${fmt(x.plays)}<small>${x.liked ? ` · ${x.liked} liked` : ""}</small>`)).join("")}</div></section>
    ${directors.length ? `<section class="card" aria-labelledby="h-dir"><div class="card-head"><h2 id="h-dir">Directors you keep returning to</h2><span class="meta">films finished</span></div>
      <div class="ychips">${directors.map(([d, l]) => `<div class="ydir"><b>${esc(d)}</b><span class="faint">${l.map((i) => esc(i.title)).join(", ")}</span></div>`).join("")}</div></section>` : ""}
    ${tens.length ? `<section class="card wide" aria-labelledby="h-ten"><div class="card-head"><h2 id="h-ten">Your 10 out of 10s</h2><span class="meta">${fmt(tens.length)}</span></div>
      <div class="tenrow">${tens.slice(0, 24).map((i) => `<a href="#item/${encodeURIComponent(i.id)}" class="ten" title="${esc(i.title)}">${art(i)}</a>`).join("")}</div></section>` : ""}
  </div>`;
}

/* ---------------------------------------------------------------- library */
/* The library is drawn in two parts: the header (title, kinds, music and language panels) once per visit,
   and the body (filters and the shelf) on every filter, sort or view change, so the page never rebuilds. */
const SORTS = {
  smart: ["Status, then recent", "Status order", "Reversed"], recent: ["Recently active", "Newest first", "Oldest first"],
  rating: ["Your rating", "Highest first", "Lowest first"], title: ["Title", "A to Z", "Z to A"], year: ["Year", "Newest first", "Oldest first"],
  played: ["Hours played", "Most first", "Least first"], listens: ["Most played", "Most first", "Least first"], xp: ["Most XP", "Most first", "Least first"],
};
function libList() {
  const k = S.kind;
  const items = all().filter((i) => hit(i, S.q));
  let list = items.filter((i) => k === "all" || i.medium === k);
  if (k === "music" && S.list) list = list.filter((i) => (i.extra?.lists || []).includes(S.list));
  const counts = {}; for (const i of list) counts[i.status] = (counts[i.status] || 0) + 1;
  if (S.fStatus !== "all") list = list.filter((i) => i.status === S.fStatus);
  if (k === "music" && S.list && S.sort === "listens") {
    const slug = (S.lib?.meta?.["spotify-made-for-you"] || []).find((p) => p.list === S.list)?.slug;
    list = slug ? [...list].sort((a, b) => (a.extra?.["rank:" + slug] ?? 999) - (b.extra?.["rank:" + slug] ?? 999)) : sorted(list);
  } else list = sorted(list);
  if (S.asc) list.reverse();
  return { items, list, counts };
}
function sortChoices(k) {
  const keys = k === "music" ? ["listens", "title", "recent"] : k === "learning" ? ["xp", "title"]
    : ["smart", "recent", "rating", "title", "year", ...(k === "all" || k === "game" ? ["played"] : [])];
  return keys.map((key) => [key, key === "listens" && S.list ? "List order" : SORTS[key][0]]);
}
function renderLibrary(v) {
  const k = S.kind;
  setTitle(k === "all" ? "Library" : KINDS[k].label);
  const { items, list } = libList();
  const byKind = {}; for (const i of items) byKind[i.medium] = (byKind[i.medium] || 0) + 1;
  const kindKeys = Object.keys(KINDS);
  v.innerHTML = `
  <div class="title-row">
    <div><h1>${k === "all" ? "Library" : esc(KINDS[k].label)}</h1>
      <p class="sub">${S.q ? `Titles matching <b>${esc(S.q)}</b>. <button class="textlink" data-act="clearq">Clear search</button>` : libSub(k, list)}</p></div>
    <div class="actions"><button class="pill" data-act="add">${icon("plus")}Add a title</button></div>
  </div>
  <div class="kinds" style="--n:${kindKeys.length + 1}" role="group" aria-label="Kind">
    <button class="kc" data-kind="all" aria-pressed="${k === "all"}"><span class="l">Everything</span><span class="v">${fmt(items.length)}</span></button>
    ${kindKeys.map((m) => `<button class="kc${byKind[m] ? "" : " zero"}" data-kind="${m}" aria-pressed="${k === m}"><span class="l">${KINDS[m].label}</span><span class="v">${fmt(byKind[m] || 0)}</span></button>`).join("")}
  </div>
  ${k === "music" && !S.q ? musicPanels() : ""}
  ${k === "learning" && !S.q ? learningPanel(list) : ""}
  <div id="libBody">${libBody()}</div>`;
  const row = $(".kinds"), sel = $('.kc[aria-pressed="true"]');
  if (row && sel && row.scrollWidth > row.clientWidth) row.scrollLeft = sel.offsetLeft - row.offsetLeft - 16;
  watchMore();
}
function libBody() {
  const k = S.kind;
  const { list, counts } = libList();
  const statuses = STATUS_ORDER.filter((s) => counts[s]);
  const shown = list.slice(0, S.limit);
  const dirLabel = (SORTS[S.sort] || SORTS.title)[S.asc ? 2 : 1];
  return `
  ${k === "music" && !S.q ? `<h2 class="sec-head">${S.list ? esc(S.list.replace(/^Spotify: /, "")) : "All tracks"} <span class="meta">${plural(list.length, "track")}</span>
    ${S.list ? `<button class="textlink" data-pl="">Show all tracks</button>` : ""}</h2>` : ""}
  <div class="tools">
    ${statuses.length > 1 && !["music", "learning"].includes(k) ? `<div class="seg" role="group" aria-label="Status">
      <button data-status="all" aria-pressed="${S.fStatus === "all"}">All<span class="c">${fmt(Object.values(counts).reduce((a, b) => a + b, 0))}</span></button>
      ${statuses.map((s) => `<button data-status="${s}" aria-pressed="${S.fStatus === s}">${esc(statusLabel(s, k === "all" ? "movie" : k))}<span class="c">${fmt(counts[s])}</span></button>`).join("")}
    </div>` : ""}
    <div class="right">
      ${list.length > 1 ? `<button class="pill" data-act="surprise">${icon("shuffle")}Surprise me</button>` : ""}
      ${menu("sort", sortChoices(k), S.sort, "Sort")}
      <button class="pill dir" data-act="dir" aria-label="Sort direction: ${esc(dirLabel)}" title="${esc(dirLabel)}">${icon(S.asc ? "up" : "down")}<span>${esc(dirLabel)}</span></button>
      <div class="seg icons" role="group" aria-label="Layout"><button data-view="grid" aria-pressed="${S.view === "grid"}" aria-label="Covers">${icon("grid")}</button><button data-view="list" aria-pressed="${S.view === "list"}" aria-label="Rows">${icon("rows")}</button></div>
    </div>
  </div>
  ${!list.length ? emptyLibrary(k) : S.view === "grid" ? `<div class="shelf" id="shelf">${shown.map(tile).join("")}</div>` : rowsTable(shown, k)}
  ${list.length > S.limit ? `<div class="more" id="more" aria-hidden="true"><span class="faint">Loading more…</span></div>` : ""}`;
}
function refreshLib() {
  const body = $("#libBody"); if (!body) return render();
  body.innerHTML = libBody(); stagger(body); watchMore();
  const sub = $(".title-row .sub"); if (sub && !S.q) sub.innerHTML = libSub(S.kind, libList().list);
}
// Infinite scroll: the next 120 titles are added when the end of the shelf comes into view.
let moreObs;
function watchMore() {
  moreObs?.disconnect();
  const m = $("#more"); if (!m) return;
  moreObs = new IntersectionObserver((es) => {
    if (!es.some((e) => e.isIntersecting)) return;
    const { list } = libList(); const from = S.limit; S.limit += 120;
    const host = $("#shelf") || $(".table tbody");
    if (!host) return refreshLib();
    const add = list.slice(from, S.limit);
    if ($("#shelf")) host.insertAdjacentHTML("beforeend", add.map(tile).join(""));
    else return refreshLib();
    if (S.limit >= list.length) { m.remove(); moreObs.disconnect(); }
  }, { rootMargin: "800px" });
  moreObs.observe(m);
}

/* A dropdown that behaves like a native one: click or Enter opens, arrows move, Enter picks, Esc closes. */
const MENUS = {};
function menu(id, options, value, label) {
  const cur = options.find(([v]) => v === value) || options[0];
  return `<div class="menu" data-menu="${id}">
    <button class="pill dd-btn" aria-haspopup="listbox" aria-expanded="false" aria-label="${esc(label)}: ${esc(cur[1])}"><span class="ml">${esc(label)}</span><b>${esc(cur[1])}</b>${icon("chev")}</button>
    <div class="menu-pop" role="listbox" tabindex="-1" hidden>${options.map(([v, l]) => `<button role="option" class="mo" data-mv="${esc(v)}" aria-selected="${v === cur[0]}">${esc(l)}${v === cur[0] ? icon("check") : ""}</button>`).join("")}</div>
  </div>`;
}
function closeMenus(except) {
  document.querySelectorAll(".menu-pop:not([hidden])").forEach((p) => { if (p.parentElement !== except) { p.hidden = true; p.previousElementSibling.setAttribute("aria-expanded", "false"); } });
}
document.addEventListener("click", (e) => {
  const btn = e.target.closest(".dd-btn");
  const opt = e.target.closest(".mo");
  if (opt) {
    const m = opt.closest(".menu"); closeMenus();
    m.querySelector(".dd-btn b").textContent = opt.textContent;
    m.querySelectorAll(".mo").forEach((o) => { o.setAttribute("aria-selected", String(o === opt)); o.querySelector("svg")?.remove(); });
    opt.insertAdjacentHTML("beforeend", icon("check"));
    m.querySelector(".dd-btn").focus();
    const fn = MENUS[m.dataset.menu]; if (fn) fn(opt.dataset.mv);
    e.stopPropagation(); return;
  }
  if (btn) {
    const m = btn.parentElement, pop = m.querySelector(".menu-pop"), open = pop.hidden;
    closeMenus(m); pop.hidden = !open; btn.setAttribute("aria-expanded", String(open));
    if (open) (pop.querySelector('[aria-selected="true"]') || pop.querySelector(".mo"))?.focus();
    e.stopPropagation(); return;
  }
  if (!e.target.closest(".menu")) closeMenus();
}, true);
document.addEventListener("keydown", (e) => {
  const pop = e.target.closest?.(".menu-pop"); if (!pop) return;
  const opts = [...pop.querySelectorAll(".mo")], i = opts.indexOf(document.activeElement);
  if (e.key === "ArrowDown") { e.preventDefault(); opts[Math.min(opts.length - 1, i + 1)]?.focus(); }
  if (e.key === "ArrowUp") { e.preventDefault(); opts[Math.max(0, i - 1)]?.focus(); }
  if (e.key === "Home") { e.preventDefault(); opts[0]?.focus(); }
  if (e.key === "End") { e.preventDefault(); opts[opts.length - 1]?.focus(); }
  if (e.key === "Escape" || e.key === "Tab") { closeMenus(); pop.previousElementSibling.focus(); }
});
MENUS.status = (v) => { const f = $("#fStatus"); if (f) f.value = v; };
MENUS.sort = (v) => { S.sort = v; S.asc = false; S.limit = 140; refreshLib(); };

function libSub(k, list) {
  if (k === "game") {
    const h = list.reduce((a, i) => a + (hours(i) || 0), 0);
    return `${plural(list.length, "game")}, ${fmt(h)} hours played in all.`;
  }
  if (k === "music") {
    const music = all().filter((i) => i.medium === "music");
    const top = music.filter((i) => i.extra?.listens).sort((a, b) => b.extra.listens - a.extra.listens)[0];
    const pls = (S.lib?.meta?.["spotify-playlists"] || []).length + (S.lib?.meta?.["spotify-made-for-you"] || []).length;
    return `${plural(music.length, "track")} across ${plural(pls, "playlist")}.` + (top ? ` Your most played is <b>${esc(top.title)}</b>, ${fmt(top.extra.listens)} plays.` : "");
  }
  if (k === "learning") {
    const d = all().find((i) => i.medium === "learning");
    return d ? `Duolingo, a <b>${fmt(d.extra?.streak_days)}-day</b> streak.` : "No courses synced yet.";
  }
  const on = k === "all" ? SITES.filter(siteOn) : SITES.filter((s) => s.kinds.includes(k) && siteOn(s));
  return `${plural(list.length, "title")}${on.length ? ` from ${esc(on.map((s) => s.name).join(", "))}` : ", no site connected for this kind yet"}.`;
}
/* Music: what you play most, this year's list, and every playlist as a filter for the tracks below */
function musicPanels() {
  const music = all().filter((i) => i.medium === "music");
  const yours = S.lib?.meta?.["spotify-playlists"] || [];
  const made = S.lib?.meta?.["spotify-made-for-you"] || [];
  const top = music.filter((i) => i.extra?.listens).sort((a, b) => b.extra.listens - a.extra.listens).slice(0, 10);
  const yearList = made.filter((p) => /Top Songs \d{4}/.test(p.name)).sort((a, b) => b.name.localeCompare(a.name))[0];
  const year = yearList ? music.filter((i) => i.extra?.["rank:" + yearList.slug]).sort((a, b) => a.extra["rank:" + yearList.slug] - b.extra["rank:" + yearList.slug]).slice(0, 10) : [];
  const max = top[0]?.extra.listens || 1;
  const row = (it, rank, right) => `<div class="mrow" data-id="${esc(it.id)}" role="link" tabindex="0"><span class="rk num">${it.ids?.spotify ? `<span class="rplay" role="button" tabindex="0" aria-label="Play ${esc(it.title)}" data-play="${esc(it.ids.spotify)}" data-title="${esc(it.title)}">${icon("play")}</span>` : ""}<span class="rn">${rank}</span></span>${art(it, "sm")}
      <span class="who"><span class="rt">${esc(it.title)}</span><span class="rs">${esc(it.creator || "")}</span></span>${right}</div>`;
  const order = (p) => (p.name === "Liked Songs" ? 0 : /All-Time/.test(p.name) ? 1 : /Top Songs (\d{4})/.test(p.name) ? 4000 - Number(p.name.match(/\d{4}/)[0]) : 9000);
  const cards = [...made, ...yours].sort((a, b) => order(a) - order(b) || b.tracks - a.tracks)
    .map((p) => `<button class="pl" data-pl="${esc(p.list)}" aria-pressed="${S.list === p.list}">
      <span class="art sq">${p.cover ? `<img alt="" loading="lazy" decoding="async" src="${esc(src(p.cover))}">` : ""}</span>
      <span class="pn">${esc(p.name)}</span><span class="pm">${plural(p.tracks, "track")}${p.kind === "made-for-you" ? " · made for you" : p.minutes ? ` · ${fmt(p.minutes / 60, 1)} h` : ""}</span></button>`).join("");
  return `
  <div class="mgrid">
    <section class="card" aria-labelledby="h-mp"><div class="card-head"><h2 id="h-mp">Most played</h2><span class="meta">all time, plays on Spotify</span></div>
      ${top.length ? `<div class="mlist">${top.map((it, i) => row(it, i + 1, `<span class="bar"><i style="width:${(it.extra.listens / max) * 100}%"></i></span><span class="pc num">${fmt(it.extra.listens)}</span>`)).join("")}</div>`
        : `<p class="empty-line">Play counts live in Spotify's private "Your All-Time Top Songs" list. Ask Claude to refresh your Spotify top songs and they appear here.</p>`}
    </section>
    <section class="card" aria-labelledby="h-yr"><div class="card-head"><h2 id="h-yr">${yearList ? esc(yearList.name.replace("Your ", "")) : "This year"}</h2><span class="meta">Spotify's ranking</span></div>
      ${year.length ? `<div class="mlist">${year.map((it, i) => row(it, i + 1, `<span class="pc faint">${esc(it.extra?.album || "")}</span>`)).join("")}</div>`
        : `<p class="empty-line">Spotify's yearly top list has not been captured yet.</p>`}
    </section>
  </div>
  <h2 class="sec-head">Playlists <span class="meta">${plural(yours.length + made.length, "list")}</span></h2>
  <div class="pls" role="group" aria-label="Playlists">${cards}</div>`;
}
/* Learning: the streak and XP as the lead, then each course */
function learningPanel(list) {
  const d = list[0] || all().find((i) => i.medium === "learning");
  if (!d) return "";
  const started = list.filter((i) => i.progress?.done).length;
  const lead = [...list].sort((a, b) => (b.progress?.done || 0) - (a.progress?.done || 0))[0];
  const since = d.extra?.joined ? new Date(d.extra.joined + "T12:00:00").getFullYear() : null;
  const hellos = [...new Map(list.filter((i) => i.extra?.hello).sort((a, b) => (b.progress?.done || 0) - (a.progress?.done || 0)).map((i) => [i.extra.hello, i])).values()];
  return `${hellos.length ? `<div class="hello-band"><span class="hello" data-hellos="${esc(JSON.stringify(hellos.map((i) => [i.extra.hello, i.extra.hello_roman || "", i.extra.learning])))}" lang="${esc(hellos[0].extra.learning)}">${esc(hellos[0].extra.hello)}</span>
    <span class="hello-sub">${hellos[0].extra.hello_roman ? esc(hellos[0].extra.hello_roman) + " · " : ""}hello in ${fmt(hellos.length)} of your languages</span></div>` : ""}
  <div class="kpis" style="margin-bottom:22px">
    <div class="kpi"><div class="l">Streak</div><div class="v">${fmt(d.extra?.streak_days)}<small>days</small></div><div class="c">about ${fmt((d.extra?.streak_days || 0) / 365, 1)} years without a break</div></div>
    <div class="kpi"><div class="l">Total XP</div><div class="v">${fmt(d.extra?.total_xp)}</div><div class="c">${lead ? `${fmt((lead.progress.done / (d.extra?.total_xp || 1)) * 100)}% of it in ${esc(lead.title)}` : ""}</div></div>
    <div class="kpi"><div class="l">Courses</div><div class="v">${fmt(list.length)}</div><div class="c">${fmt(started)} with XP, ${fmt(list.length - started)} not started</div></div>
    <div class="kpi"><div class="l">On Duolingo since</div><div class="v" data-nocount>${since || "–"}</div><div class="c"><a class="textlink" href="${esc(d.url || "https://www.duolingo.com")}" target="_blank" rel="noopener">Open profile</a></div></div>
  </div>`;
}
function emptyLibrary(k) {
  const sites = SITES.filter((s) => k === "all" || s.kinds.includes(k));
  return `<div class="blank"><h2>${S.q ? "No title matches that search" : `No ${esc(k === "all" ? "titles" : KINDS[k].label.toLowerCase())} yet`}</h2>
    <p>${S.q ? "Try fewer words, or search by year or genre." : `They come in from ${esc(sites.map((s) => s.name).join(", "))}. Connect one, or add a title by hand.`}</p>
    <div class="panel-actions">${S.q ? `<button class="pill" data-act="clearq">Clear search</button>` : `<a class="pill" href="#connections">Open Connections</a><button class="pill" data-act="add">${icon("plus")}Add a title</button>`}</div></div>`;
}
function tile(it) {
  const sq = ["music", "learning"].includes(it.medium);
  const sub = ["game", "learning"].includes(it.medium) ? progText(it) : it.medium === "music" ? it.creator : it.year;
  const pct = it.progress?.total ? Math.min(100, (it.progress.done / it.progress.total) * 100) : null;
  const plays = it.medium === "music" && it.extra?.listens ? `<span class="state">${fmt(it.extra.listens)} plays</span>` : "";
  const badge = plays || (!["unknown", "saved"].includes(it.status) && it.medium !== "learning" ? `<span class="state">${esc(statusLabel(it.status, it.medium))}</span>` : "");
  const playBtn = it.medium === "music" && it.ids?.spotify ? `<span class="playbtn" role="button" tabindex="0" aria-label="Play ${esc(it.title)}" data-play="${esc(it.ids.spotify)}" data-title="${esc(it.title)}">${icon("play")}</span>` : "";
  return `<a class="tile" href="#item/${encodeURIComponent(it.id)}">
    <span class="art${sq ? " sq" : ""}">${cover(it)}${badge}${playBtn}
      ${it.favorite ? `<span class="fav" title="Favourite">${icon("heart")}</span>` : ""}${pct != null && it.status === "in_progress" ? `<span class="prog"><i style="width:${pct}%"></i></span>` : ""}</span>
    <span class="tt">${esc(it.title)}</span>
    <span class="tm"><span>${esc(sub || "")}</span>${marks(it)}${it.rating != null ? `<span class="rt">${fmt(it.rating, 1)}</span>` : ""}</span></a>`;
}
function rowsTable(list, k) {
  return `<table class="table"><thead><tr><th>Title</th>${k === "all" ? `<th class="hide-sm">Kind</th>` : ""}<th>Status</th><th class="hide-sm">Progress</th><th class="hide-sm">Lives on</th><th class="num">Rating</th></tr></thead><tbody>
  ${list.map((it) => `<tr class="row" data-id="${esc(it.id)}" tabindex="0">
    <td><div class="idcell">${art(it)}<div style="min-width:0"><div class="rt">${esc(it.title)}</div><div class="rs">${esc([it.year, it.creator].filter(Boolean).join(" · ") || "–")}</div></div></div></td>
    ${k === "all" ? `<td class="hide-sm muted">${esc(KINDS[it.medium]?.one || it.medium)}</td>` : ""}
    <td><span class="status s-${it.status}">${esc(statusLabel(it.status, it.medium))}</span></td>
    <td class="hide-sm muted num">${esc(progText(it) || "–")}</td>
    <td class="hide-sm">${marks(it) || `<span class="faint">–</span>`}</td>
    <td class="num">${it.rating != null ? fmt(it.rating, 1) : `<span class="faint">–</span>`}</td></tr>`).join("")}
  </tbody></table>`;
}

/* ---------------------------------------------------------------- one title */
function siteLink(it, s) {
  const id = it.ids || {};
  const m = it.medium;
  return {
    simkl: id.simkl && `https://simkl.com/${m === "movie" ? "movies" : m === "anime" ? "anime" : "tv"}/${id.simkl}`,
    imdb: id.imdb && `https://www.imdb.com/title/${id.imdb}/`,
    letterboxd: id.letterboxd ? `https://boxd.it/${id.letterboxd}` : id.tmdb && m === "movie" && `https://letterboxd.com/tmdb/${id.tmdb}/`,
    mal: id.mal && `https://myanimelist.net/${m === "manga" ? "manga" : "anime"}/${id.mal}`,
    anilist: id.anilist && `https://anilist.co/${m === "manga" ? "manga" : "anime"}/${id.anilist}`,
    steam: id.steam && `https://store.steampowered.com/app/${id.steam}`,
    epic: `https://store.epicgames.com/browse?q=${encodeURIComponent(it.title)}`,
    spotify: id.spotify && `https://open.spotify.com/track/${id.spotify}`,
    duolingo: it.url,
  }[s.key] || null;
}
function renderItem(v) {
  const it = (S.lib?.items || []).find((i) => i.id === S.arg);
  if (!it) { v.innerHTML = `<div class="blank"><h1 style="font-size:20px;margin:0 0 6px">That title is not in your library</h1><p>It may have been merged with another one in the last sync.</p><a class="pill" href="#library">Back to the library</a></div>`; return; }
  setTitle(it.title);
  const ext = it.extra || {};
  const relevant = SITES.filter((s) => s.kinds.includes(it.medium));
  const links = relevant.map((s) => [s, siteLink(it, s)]).filter(([s, u]) => u && (onSite(it, s) || s.key === "epic"));
  if (it.ids?.tmdb) links.push([{ name: "TMDB" }, `https://www.themoviedb.org/${it.medium === "movie" ? "movie" : "tv"}/${it.ids.tmdb}`]);
  const facts = [
    ["Progress", progText(it)], ["Last active", lastActive(it) && when(lastActive(it))], ["Finished", it.dates?.finished], ["Started", it.dates?.started],
    ["Added", it.dates?.added], ["By", it.creator], ["Format", ext.format || ext.anime_type], ["Runtime", ext.runtime_min && `${ext.runtime_min} min`],
    ["IMDb score", ext.imdb_rating && `${ext.imdb_rating} of 10`], ["TMDB score", !ext.imdb_rating && ext.tmdb_score && `${fmt(ext.tmdb_score, 1)} of 10`], ["Steam reviews", ext.steam_score && `${Math.round(ext.steam_score * 10)}% positive`],
    ["Seasons", ext.seasons && `${ext.seasons}${ext.episodes_total ? `, ${fmt(ext.episodes_total)} episodes` : ""}`], ["AniList score", ext.public_score && `${ext.public_score} of 100`], ["Released", ext.release],
    ["Also called", ext.alt_title || ext.original_title], ["Last 2 weeks", ext.played_2_weeks_hours && `${ext.played_2_weeks_hours} h`],
    ["Installed", ext.installed ? "Yes" : ""], ["On lists", (ext.lists || []).join(", ")], ["Streak", ext.streak_days && `${fmt(ext.streak_days)} days`],
    ["Total XP", ext.total_xp && fmt(ext.total_xp)],
    ["Length", ext.duration_ms && `${Math.floor(ext.duration_ms / 60000)}:${String(Math.round(ext.duration_ms / 1000) % 60).padStart(2, "0")}`],
    ["Why it is here", ext.signal],
  ].filter(([, x]) => x);
  const myR = it.my_rating ?? it.rating;
  const statuses = STATUS_ORDER.filter((s) => s !== "saved" || it.medium === "music");
  const editProg = it.progress && !["minutes", "XP"].includes(it.progress.unit);

  v.innerHTML = `
  <button class="back" data-act="back">${icon("back")}${esc(S.backLabel || "Library")}</button>
  <header class="obj${ext.backdrop ? " has-bd" : ""}">${ext.backdrop ? `<span class="bd" style="background-image:url('${esc(src(ext.backdrop))}')"></span>` : ""}
    ${art(it)}
    <div style="min-width:0">
      <div class="faint">${esc([KINDS[it.medium]?.one, it.year].filter(Boolean).join(" · "))}</div>
      <h1>${esc(it.title)}</h1>${ext.tagline ? `<div class="tagline">${esc(ext.tagline)}</div>` : ""}
      <div class="meta"><span class="status s-${it.status}">${esc(statusLabel(it.status, it.medium))}</span>
        ${it.rating != null ? `<span class="num">Rated <b>${fmt(it.rating, it.rating % 1 ? 1 : 0)}</b> of 10</span>` : ""}
        ${progText(it) ? `<span>${esc(progText(it))}</span>` : ""}${marks(it)}</div>
      ${(it.genres || []).length ? `<div class="genres">${esc(it.genres.slice(0, 6).join(", "))}</div>` : ""}
    </div>
    <div class="acts">${it.medium === "music" && it.ids?.spotify ? `<button class="pill small primary" data-play="${esc(it.ids.spotify)}" data-title="${esc(it.title)}">${icon("play")}Play</button>` : ""}${links.map(([s, u]) => `<a class="pill small" href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(s.name)}${icon("ext")}</a>`).join("")
      || `<a class="pill small" href="https://duckduckgo.com/?q=${encodeURIComponent(it.title + " " + (it.year || ""))}" target="_blank" rel="noopener noreferrer">Search the web${icon("ext")}</a>`}</div>
  </header>
  <div class="six">
    <section class="card s4" aria-labelledby="h-yours">
      <div class="card-head"><h2 id="h-yours">Yours</h2><span class="meta">${it.edited ? `edited ${esc(when(it.edited))}` : "kept across every sync"}</span></div>
      <div class="form">
        <div class="field-l"><span>Status</span>${menu("status", statuses.map((s) => [s, statusLabel(s, it.medium)]), it.status, "Status")}<input type="hidden" id="fStatus" value="${esc(it.status)}"></div>
        ${editProg ? `<label>Progress, in ${esc(it.progress.unit)}<input id="fProg" type="number" min="0" ${it.progress.total ? `max="${it.progress.total}"` : ""} value="${it.progress.done}"></label>` : `<label>Tags<input id="fTags" value="${esc((it.tags || []).join(", "))}" placeholder="comfort, rewatch, with friends"></label>`}
        <div class="wide"><div style="font-weight:500;margin-bottom:8px">Your rating <span class="faint" id="rOut" style="font-weight:400">${myR != null ? fmt(myR, myR % 1 ? 1 : 0) + " of 10" : "not rated"}</span></div>
          <div class="rate" id="rate" role="group" aria-label="Your rating">${[1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((n) => `<button data-r="${n}" class="${myR != null && n <= Math.floor(myR) ? "on" : myR != null && n === Math.ceil(myR) && myR % 1 ? "half" : ""}" aria-label="${n} of 10">${n}</button>`).join("")}
            <button data-r="0" aria-label="Clear rating" style="width:auto;padding:0 12px">Clear</button></div></div>
        ${editProg ? `<label class="wide">Tags<input id="fTags" value="${esc((it.tags || []).join(", "))}" placeholder="comfort, rewatch, with friends"></label>` : ""}
        <label class="wide">Notes<textarea id="fNotes" placeholder="What stayed with you, who recommended it, where you stopped">${esc(it.notes || "")}</textarea></label>
      </div>
      <div class="save-row">
        <button class="pill primary" id="fSave">Save</button>
        <button class="toggle" data-do="queue" data-key="${esc(it.id)}" aria-pressed="${queued(it.id)}"><span>Up next</span></button>
        <button class="toggle" id="fFav" aria-pressed="${!!it.favorite}">${icon("heart")}<span>Favourite</span></button>
        <span class="stamp" id="fStamp"></span>
        <button class="textlink" id="fHide" style="margin-left:auto;color:var(--muted)">${it.hidden ? "Show in library" : "Hide from library"}</button>
      </div>
    </section>
    <div class="stack s2">
    ${historyCard(it)}
    <section class="card" aria-labelledby="h-lives">
      <div class="card-head"><h2 id="h-lives">Where it lives</h2></div>
      <div class="lives">${relevant.map((s) => {
        const has = onSite(it, s), on = siteOn(s);
        const src = it.sources.find((x) => s.srcs.includes(x.name));
        const r = it.ratings.find((x) => s.srcs.includes(x.source));
        const what = has ? [r ? `${r.raw || fmt(r.value, 1)}` : "", src && src.status !== "unknown" ? statusLabel(src.status, it.medium) : "In your library"].filter(Boolean).join(" · ")
          : !on ? "Not connected" : s.peer ? "Missing" : "Not there";
        const body = !has && on && s.peer ? `<a href="#connections/sync">${what}</a>` : !on ? `<a href="#connections/${s.key}">${what}</a>` : esc(what);
        return `<div class="live"><i class="mk${has ? "" : on && s.peer ? " miss" : " weak"}"></i><b>${esc(s.name)}</b><span class="what${has ? " has" : ""}">${body}</span></div>`;
      }).join("")}
      ${it.sources.filter((x) => ["manual", "history"].includes(x.name)).map((x) => `<div class="live"><i class="mk weak"></i><b>${esc(SRC_NAME[x.name])}</b><span class="what">${x.confidence === "low" ? "a weak signal" : "by hand"}</span></div>`).join("")}</div>
    </section>
    ${it.ratings.length ? `<section class="card" aria-labelledby="h-rat"><div class="card-head"><h2 id="h-rat">Ratings by site</h2><span class="meta">out of 10</span></div>
      <div class="ratings">${it.ratings.map((r) => `<div class="rating"><span>${esc(SRC_NAME[r.source] || r.source)}</span><span class="t"><i style="width:${r.value * 10}%"></i></span><span class="v">${fmt(r.value, r.value % 1 ? 1 : 0)}</span></div>`).join("")}</div></section>` : ""}
    ${facts.length ? `<section class="card" aria-labelledby="h-det"><div class="card-head"><h2 id="h-det">Details</h2></div>
      <dl class="kv">${facts.map(([a, b]) => `<dt>${esc(a)}</dt><dd>${esc(b)}</dd>`).join("")}</dl></section>` : ""}
    </div>
    ${ext.valorant ? valorantCard(ext.valorant) : ""}
    ${ext.overview && !ext.valorant ? `<section class="card s6 about${ext.image ? " has-fig" : ""}" aria-labelledby="h-about"><div class="card-head"><h2 id="h-about">About</h2>${ext.wiki ? `<a class="meta textlink" href="${esc(ext.wiki)}" target="_blank" rel="noopener noreferrer">Wikipedia</a>` : ""}</div>
      ${ext.image ? `<figure class="about-fig"><img alt="" loading="lazy" decoding="async" src="${esc(src(ext.image))}"></figure>` : ""}
      ${ext.hello ? `<p class="say"><span class="say-w" lang="${esc(ext.learning || "")}">${esc(ext.hello)}</span>${ext.hello_roman ? `<span class="say-r">${esc(ext.hello_roman)}</span>` : ""}<span class="say-l">is how you say hello</span></p>` : ""}
      <p class="prose">${esc(ext.overview)}</p>${ext.script ? `<p class="prose faint" style="margin-top:10px">Written in: ${esc(ext.script)}</p>` : ""}</section>` : ""}
    <div id="itemMore" class="s6 six"></div>
    ${ext.review ? `<section class="card s6" aria-labelledby="h-rev"><div class="card-head"><h2 id="h-rev">Your review</h2><span class="meta">from Letterboxd</span></div><p class="prose">${esc(ext.review)}</p></section>` : ""}
  </div>`;

  itemMore(it);
  let rating = it.my_rating !== undefined ? it.my_rating : null, touched = false;
  $("#rate").onclick = (e) => {
    const b = e.target.closest("[data-r]"); if (!b) return;
    const n = Number(b.dataset.r); rating = n || null; touched = true;
    $("#rate").querySelectorAll("[data-r]").forEach((x) => { const r = Number(x.dataset.r); x.className = r && rating && r <= rating ? "on" : ""; });
    $("#rOut").textContent = rating ? `${rating} of 10` : "not rated";
  };
  $("#fFav").onclick = (e) => e.currentTarget.setAttribute("aria-pressed", e.currentTarget.getAttribute("aria-pressed") !== "true");
  $("#fHide").onclick = () => save(it, { hidden: !it.hidden }, it.hidden ? "Back in your library." : "Hidden. It is listed at the end of Sources.");
  $("#fSave").onclick = () => {
    const f = { status: $("#fStatus").value, favorite: $("#fFav").getAttribute("aria-pressed") === "true", notes: $("#fNotes").value.trim(),
      tags: $("#fTags").value.split(",").map((t) => t.trim()).filter(Boolean) };
    if (touched) f.my_rating = rating;
    const p = $("#fProg"); if (p) f.progress = { ...it.progress, done: Math.max(0, Number(p.value) || 0) };
    save(it, f);
  };
}
function valorantCard(v) {
  const c = v.competitive || {};
  const stat = (l, val, sub) => `<div class="vs"><span class="l">${l}</span><b>${val}</b>${sub ? `<span class="c">${sub}</span>` : ""}</div>`;
  const amax = Math.max(...(v.agents || []).map((a) => a.hours), 1);
  return `<section class="card s6 valo" aria-labelledby="h-valo">
    <div class="card-head"><h2 id="h-valo">Competitive</h2><span class="meta">${esc(v.riot_id || "")} · from tracker.gg, ${esc(v.captured || "")}</span></div>
    <div class="valo-top">
      <div class="rank"><span class="l">Rank now</span><b>${esc(v.rank || "–")}</b><span class="c">peak ${esc(v.peak || "–")}${v.peak_act ? ` in ${esc(v.peak_act)}` : ""} · level ${fmt(v.level)}</span></div>
      <div class="vgrid">
        ${stat("Matches", fmt(c.matches), `${fmt(c.wins)} won · ${fmt(c.losses)} lost`)}
        ${stat("Win rate", `${fmt(c.win_pct, 1)}%`)}
        ${stat("K/D", fmt(c.kd, 2), `${fmt(c.kills)} kills`)}
        ${stat("Headshots", `${fmt(c.headshot_pct, 1)}%`)}
        ${stat("Combat score", fmt(c.acs, 1), "per round")}
        ${stat("Clutches", fmt(c.clutches_1v1), "won one versus one")}
      </div>
    </div>
    <h3 class="sub-h">Agents you play most</h3>
    <div class="blist">${(v.agents || []).map((a) => `<div class="brow"><span class="n">${esc(a.name)}</span><span class="t"><i style="width:${(a.hours / amax) * 100}%"></i></span><span class="v">${fmt(a.hours)}<small> h · ${fmt(a.win_pct, 1)}% won</small></span></div>`).join("")}</div>
    ${v.this_act ? `<p class="faint" style="margin:14px 0 0;font-size:13px">This act (${esc(v.this_act.act)}): ${v.this_act.matches} matches, ${v.this_act.wins} won, K/D ${fmt(v.this_act.kd, 2)}.</p>` : ""}
  </section>`;
}
// Your history with one title, oldest first, each date with where it came from.
function historyCard(it) {
  const ev = [];
  const d = it.dates || {};
  const kind = KINDS[it.medium] || KINDS.movie;
  if (d.added) ev.push([d.added, it.medium === "game" && it.extra?.owned ? "Added to your library" : `Added to ${kind.plan.toLowerCase()}`]);
  if (d.started) ev.push([d.started, `Started ${kind.doing.toLowerCase()}`]);
  if (d.finished) ev.push([d.finished, kind.done]);
  for (const r of it.ratings || []) if (r.date) ev.push([r.date, `Rated ${fmt(r.value, r.value % 1 ? 1 : 0)} on ${SRC_NAME[r.source] || r.source}`]);
  if (d.last && d.last !== d.finished) ev.push([d.last, it.medium === "game" ? "Last played" : it.medium === "music" ? "Last heard" : "Last watched"]);
  if (it.extra?.liked_added) ev.push([null, `Liked on Spotify (${it.extra.liked_added})`]);
  if (it.edited) ev.push([it.edited.slice(0, 10), "You edited it here"]);
  const seen = new Set();
  const rows = ev.filter(([dt, l]) => { const k = dt + l; if (seen.has(k)) return false; seen.add(k); return true; })
    .sort((a, b) => (a[0] || "9999").localeCompare(b[0] || "9999"));
  if (!rows.length) return "";
  return `<section class="card" aria-labelledby="h-hist"><div class="card-head"><h2 id="h-hist">Your history</h2></div>
    <ol class="tl">${rows.map(([dt, l]) => `<li><span class="tl-d">${dt ? esc(new Date(dt.slice(0, 10) + "T12:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })) : "–"}</span><span class="tl-l">${esc(l)}</span></li>`).join("")}</ol></section>`;
}
/* If you turned on "send my changes to Simkl", a status or rating change here is sent there as well. */
async function sendToSimkl(id) {
  if (!S.status?.services?.simkl?.write_through) return;
  const r = await api("push-item", { id }).catch((e) => ({ ok: false, why: e.message }));
  if (r.skipped) return;
  toast(r.ok ? `Saved here and on Simkl (${r.did.join(", ")}).` : `Saved here. Simkl was not updated: ${r.why}`);
  if (r.ok) startJob("sync", { services: ["simkl"] }, null);
}
async function save(it, fields, msg) {
  const btn = $("#fSave"); if (btn) btn.disabled = true;
  try {
    const res = await api("edit", { id: it.id, keys: it.keys, fields });
    S.lib = await api("library");
    const changed = (fields.status !== undefined && fields.status !== it.status) || fields.my_rating !== undefined;
    if (changed) sendToSimkl((res.item || it).id);
    if (res.item && res.item.id !== it.id) location.hash = "item/" + encodeURIComponent(res.item.id);
    else render();
    const st = $("#fStamp"); if (st) st.textContent = "Saved";
    if (msg) toast(msg);
  } catch (e) { toast("Could not save: " + e.message); if (btn) btn.disabled = false; }
}

/* ---------------------------------------------------------------- connections */
/* One card per account. Every card has one clear action: connect it, drop its export on it, or leave it be. */
const CONNS = [
  { key: "simkl", srcs: ["simkl"], name: "Simkl", mode: "oauth", gives: "Your films, series and anime with ratings and progress. It is also the one site that changes made here can be sent back to." },
  { key: "imdb", srcs: ["imdb"], name: "IMDb", mode: "file", folder: "imdb", accept: ".csv,.zip", what: "your IMDb export", gives: "Your ratings and watchlist. IMDb has no connection option, so you give the app the files IMDb lets you export.",
    how: [`Open <a href="https://www.imdb.com/list/ratings" target="_blank" rel="noopener">your ratings</a>, choose the three dots, then Export. Do the same on <a href="https://www.imdb.com/list/watchlist" target="_blank" rel="noopener">your watchlist</a>.`,
      `Download the files from <a href="https://www.imdb.com/exports/" target="_blank" rel="noopener">Your exports</a>, then drop them here.`] },
  { key: "letterboxd", srcs: ["letterboxd"], name: "Letterboxd", mode: "file", folder: "letterboxd", accept: ".zip,.csv", what: "your Letterboxd export", gives: "Every film you logged, with ratings, diary dates, likes and reviews.",
    how: [`Open <a href="https://letterboxd.com/settings/data/" target="_blank" rel="noopener">Settings, Data</a> and choose Export your data.`, "Drop the ZIP here. There is no need to unzip it."] },
  { key: "mal", srcs: ["mal"], name: "MyAnimeList", mode: "user", cfg: "myanimelist", field: "username", label: "MyAnimeList username", gives: "Anime and manga lists with scores and progress. Your list needs to be public.", folder: "mal", accept: ".xml,.gz",
    how: [`Private list? <a href="https://myanimelist.net/panel.php?go=export" target="_blank" rel="noopener">Export it</a> and drop the file here instead.`] },
  { key: "anilist", srcs: ["anilist"], name: "AniList", mode: "user", cfg: "anilist", field: "username", label: "AniList username", gives: "Anime and manga lists with scores, progress and covers. Your username is all it needs." },
  { key: "steam", srcs: ["steam", "steam_local"], name: "Steam", mode: "steam", gives: "Every game you have played and for how long, read from the Steam app on this computer." },
  { key: "epic", srcs: ["epic"], name: "Epic Games", mode: "epic", folder: "epic", accept: ".txt,.csv,.json", what: "a list of your Epic games", gives: "Games installed through the Epic launcher. Epic has no public library, so for your full list drop a text file with one game per line.",
    how: [`Open <a href="https://www.epicgames.com/account/transactions" target="_blank" rel="noopener">your Epic purchases</a>, copy the game names into a text file (one per line), and drop it here.`] },
  { key: "spotify", srcs: ["spotify", "spotify_top"], name: "Spotify", mode: "user", cfg: "spotify", field: "user_id", label: "Your Spotify profile link", gives: "Every public playlist on your profile, with album art. Liked Songs and play counts are private, so they are not included.",
    how: [`In Spotify choose your profile, then Share, then Copy link to profile, and paste it here.`] },
  { key: "duolingo", srcs: ["duolingo"], name: "Duolingo", mode: "user", cfg: "duolingo", field: "username", label: "Duolingo username", gives: "Your courses, XP and streak, from your public profile." },
  { key: "tmdb", srcs: [], name: "TMDB", mode: "key", cfg: "tmdb", field: "api_key", label: "TMDB API key", optional: true, gives: "Optional. Posters, summaries and backdrops for films and series, and the recommendations on Discover.",
    how: [`Create a free account at <a href="https://www.themoviedb.org/signup" target="_blank" rel="noopener">themoviedb.org</a>.`, `Request a key at <a href="https://www.themoviedb.org/settings/api" target="_blank" rel="noopener">Settings, API</a> (choose personal use) and paste it here.`] },
];
const lastReport = (c) => (S.status?.log?.[0]?.report || []).find((r) => (c.srcs || []).includes(r.service));
const connCount = (c) => (c.srcs || []).reduce((a, k) => a + srcCount(k), 0);
function connCard(c) {
  const svc = S.status?.services || {};
  const count = connCount(c), rep = lastReport(c), cfgv = svc[c.cfg || c.key] || {};
  const failed = rep?.ok === false;
  const state = count ? ["ok", `Connected · ${fmt(count)}`] : c.key === "tmdb" && cfgv.api_key ? ["ok", "Key saved"] : failed ? ["bad", "Needs attention"] : [c.optional ? "opt" : "todo", c.optional ? "Optional" : "Not connected"];
  const files = c.folder ? (svc.exports?.[c.folder] || []) : [];
  let body = "";
  if (c.mode === "oauth") {
    body = count || svc.simkl?.connected
      ? `<label class="check"><input type="checkbox" data-cfgtoggle="simkl:write_through" ${svc.simkl?.write_through ? "checked" : ""}><span>Send my status and rating changes to Simkl too</span></label>
         <button class="pill small" data-act="simkl-connect">Reconnect</button>`
      : `<button class="pill primary" data-act="simkl-connect">Connect Simkl</button>`;
  } else if (c.mode === "user" || c.mode === "key") {
    const val = c.mode === "key" ? "" : (cfgv[c.field] || "");
    body = `<div class="cx-form"><input class="field" type="${c.mode === "key" ? "password" : "text"}" data-cfg="${c.cfg}" data-field="${c.field}" value="${esc(val)}" placeholder="${c.mode === "key" && cfgv.api_key ? "Saved. Type to replace it." : esc(c.label)}" aria-label="${esc(c.label)}" autocomplete="off" spellcheck="false">
      <button class="pill primary small" data-connect="${c.cfg}:${c.field}:${c.key}">${count || cfgv.api_key ? "Save" : "Connect"}</button></div>`;
  } else if (c.mode === "steam") {
    const det = svc.detected?.steam || [];
    body = det.length ? `<p class="cx-note">Found on this computer: <b>${esc(det.join(", "))}</b>. It is read automatically.</p>` : `<p class="cx-note">The Steam app was not found on this computer.</p>`;
    body += `<details class="how"><summary>Also include games I own but never launched</summary><div class="cx-form"><input class="field" type="password" data-cfg="steam" data-field="api_key" placeholder="${cfgv.api_key ? "Saved. Type to replace it." : "Steam Web API key (free)"}" aria-label="Steam Web API key" autocomplete="off">
      <button class="pill small" data-connect="steam:api_key:steam">Save</button></div><p class="cx-note">Get a free key at <a href="https://steamcommunity.com/dev/apikey" target="_blank" rel="noopener">steamcommunity.com/dev/apikey</a>.</p></details>`;
  } else if (c.mode === "epic") {
    body = svc.detected?.epic ? `<p class="cx-note">Installed games are read from the Epic launcher automatically.</p>` : "";
  }
  if (c.folder) body += `<label class="drop" data-folder="${c.folder}" data-key="${c.key}" tabindex="0"><input type="file" hidden multiple accept="${c.accept}"><b>Drop ${esc(c.what || "an export")} here</b><span>or choose a file</span></label>
    ${files.length ? `<p class="cx-note">${files.length === 1 ? "Using" : "Using " + files.length + " files:"} ${esc(files.slice(0, 3).join(", "))}${files.length > 3 ? "…" : ""}. Drop a newer one to update.</p>` : ""}`;
  return `<article class="cx" id="cx-${c.key}" aria-labelledby="cxh-${c.key}">
    <header><h3 id="cxh-${c.key}">${esc(c.name)}</h3><span class="cx-state s-${state[0]}">${esc(state[1])}</span></header>
    <p class="cx-gives">${c.gives}</p>
    ${failed ? `<p class="cx-err">${esc(rep.notes?.[0] || "The last update did not work.")}</p>` : ""}
    <div class="cx-body">${body}</div>
    ${c.how ? `<details class="how"><summary>How do I get this?</summary><ol class="steps">${c.how.map((h) => `<li>${h}</li>`).join("")}</ol></details>` : ""}
    ${count && c.srcs?.length ? `<footer><button class="textlink" data-sync="${c.srcs[0]}">Update now</button></footer>` : ""}
  </article>`;
}
function renderConnections(v) {
  setTitle("Connections");
  const tab = S.arg === "sync" ? "sync" : "accounts";
  const on = SITES.filter(siteOn).length;
  const st = S.status || {};
  const hidden = (S.lib?.items || []).filter((i) => i.hidden);
  v.innerHTML = `
  <div class="title-row"><div><h1>Connections</h1><p class="sub">${tab === "sync" ? "Keep your sites in step with each other." : `<b>${on} of ${SITES.length}</b> accounts connected. Everything updates by itself in the background.`}</p></div></div>
  <div class="tabs" role="tablist"><button role="tab" data-tab="accounts" aria-selected="${tab === "accounts"}">Accounts</button>
    <button role="tab" data-tab="sync" aria-selected="${tab === "sync"}">Keep in step${gapTotal() ? ` <span class="c">${fmt(gapTotal())}</span>` : ""}</button></div>
  ${tab === "accounts" ? `
    <section class="you-card"><label for="pname">What should it call you?</label><input id="pname" class="field" value="${esc(st.services?.profile?.name || "")}" placeholder="Your name" autocomplete="off"><span class="stamp" id="pnameStamp"></span></section>
    <div class="cx-grid">${CONNS.map(connCard).join("")}</div>
    <details class="advanced"><summary>Advanced</summary>
      <div class="adv-row"><button class="pill small" data-sync="">Update every account now</button><button class="pill small" data-act="refresh-disc">Refresh recommendations</button></div>
      <h3>Activity</h3><pre class="log" id="log">${esc((st.job?.lines || []).join("\n") || "Nothing has run since the app started.")}</pre>
      ${hidden.length ? `<h3>Hidden titles</h3><div class="glist">${hidden.map((i) => `<div class="grow" data-id="${esc(i.id)}" role="link" tabindex="0"><span class="gt">${esc(i.title)}</span><span class="gw">${esc(KINDS[i.medium]?.one || "")}</span><span></span></div>`).join("")}</div>` : ""}
    </details>` : renderGapsBody()}`;
  const target = S.arg && S.arg !== "sync" ? document.getElementById("cx-" + S.arg) : null;
  if (target) requestAnimationFrame(() => { target.scrollIntoView({ block: "center" }); target.classList.add("flash"); });
}
/* first run: nothing connected yet */
const hasData = () => (S.lib?.sources || []).some((x) => x.count > 0 && !["manual", "history"].includes(x.name));
function renderWelcome(v) {
  setTitle("Welcome");
  const st = S.status || {};
  v.innerHTML = `
  <section class="welcome"><h1>Welcome to Otium</h1>
    <p>One place for everything you watch, play, read, listen to and learn. Connect an account below and your library fills in. You can start with just one.</p>
    <section class="you-card"><label for="pname">What should it call you?</label><input id="pname" class="field" value="${esc(st.services?.profile?.name || "")}" placeholder="Your name" autocomplete="off"><span class="stamp" id="pnameStamp"></span></section></section>
  <div class="cx-grid">${CONNS.map(connCard).join("")}</div>`;
}
/* the sync and gap part of the connections page */
const GAP_HOW = {
  simkl: "Simkl can be filled in directly. Preview first; nothing is sent until you press Send.",
  letterboxd: `Upload the file at <a href="https://letterboxd.com/import/" target="_blank" rel="noopener">letterboxd.com/import</a>. <button class="textlink" data-act="open-folder">Open the folder</button>`,
  mal: `Upload the file at <a href="https://myanimelist.net/import.php" target="_blank" rel="noopener">myanimelist.net/import.php</a>. <button class="textlink" data-act="open-folder">Open the folder</button>`,
  anilist: `Upload the same file in <a href="https://anilist.co/settings/import" target="_blank" rel="noopener">AniList settings, Import</a>. <button class="textlink" data-act="open-folder">Open the folder</button>`,
  imdb: `IMDb has no import, so each title below opens its IMDb page. <button class="textlink" data-act="open-folder">Open the checklist folder</button>`,
};
function renderGapsBody() {
  const g = S.gaps?.gaps || {};
  const total = gapTotal();
  const pairs = Object.keys(KINDS).map((k) => [k, SITES.filter((s) => s.kinds.includes(k) && s.peer)]).filter(([, l]) => l.length > 1);
  return `<p class="cx-note" style="margin:0 0 18px">Each site only knows part of your history. Nothing is deleted anywhere, and a rating that already exists on a site is never overwritten.</p>
  ${total ? Object.entries(g).map(([site, rows]) => {
    const name = SITES.find((s) => s.srcs.includes(site))?.name || site;
    return `<section class="gsite" aria-labelledby="g-${site}">
      <div class="slabel"><h2 id="g-${site}">${esc(name)} <span class="status s-paused">${fmt(rows.length)} missing</span></h2><p>${GAP_HOW[site] || ""}</p>
        ${site === "simkl" ? `<div class="panel-actions" style="margin-top:14px"><button class="pill" data-act="simkl-preview">Preview</button><button class="pill primary" data-act="simkl-send">Send to Simkl</button></div>` : ""}</div>
      <div class="spanel"><div class="glist">${rows.slice(0, 10).map((r) => `<div class="grow" data-id="${esc(r.id)}" role="link" tabindex="0">
        <span class="gt">${esc(r.title)} <span class="faint" style="font-weight:400">${esc(r.year || "")}</span></span>
        <span class="gw">${esc(r.why)}${r.rating ? ` · your ${fmt(r.rating, r.rating % 1 ? 1 : 0)}` : ""}</span>
        <span class="gw">from ${esc(r.from.map((f) => SRC_NAME[f] || f).join(", "))}</span></div>`).join("")}</div>
        ${rows.length > 10 ? `<div class="files">and ${fmt(rows.length - 10)} more in the file</div>` : ""}</div></section>`;
  }).join("") : `<section class="gsite"><div class="slabel"><h2>Everything matches</h2><p>A gap shows up once two connected sites track the same kind of title.</p></div>
    <div class="spanel"><div class="glist">${pairs.map(([k, l]) => `<div class="grow" data-go="library/${k}" role="link" tabindex="0"><span class="gt">${esc(KINDS[k].label)}</span>
      <span class="gw">${l.map((s) => `${esc(s.name)}${siteOn(s) ? "" : " (not connected)"}`).join(", ")}</span><span class="gw">${l.filter(siteOn).length} of ${l.length} connected</span></div>`).join("")}</div></div></section>`}
  <pre class="log" id="log" ${total ? "" : "hidden"}>${esc((S.status?.job?.lines || []).join("\n"))}</pre>`;
}

/* ---------------------------------------------------------------- the update pill and background work */
const ago = (iso) => { const m = Math.max(0, Math.round((Date.now() - new Date(iso)) / 60000)); return m < 1 ? "just now" : m < 60 ? `${m} min ago` : m < 1440 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} d ago`; };
function chipState() {
  if (S.job || S.status?.job?.running) return ["busy", "Updating…"];
  const rep = S.status?.log?.[0]?.report || [];
  const bad = rep.filter((r) => r.ok === false).length;
  if (bad) return ["warn", `${bad} need${bad === 1 ? "s" : ""} attention`];
  const at = S.status?.log?.[0]?.at;
  return at ? ["ok", `Updated ${ago(at)}`] : ["idle", "Not updated yet"];
}
function paintChip() {
  const chip = $("#chip"); if (!chip) return;
  const [k, t] = chipState();
  chip.dataset.state = k; $("#chipText").textContent = t; chip.title = t; chip.setAttribute("aria-label", `Update status: ${t}`);
  $("#progress").hidden = k !== "busy";
  if (!$("#chipPop").hidden) paintChipPop();
}
function paintChipPop() {
  const failed = new Set((S.status?.log?.[0]?.report || []).filter((r) => r.ok === false).map((r) => r.service));
  const rows = (S.lib?.sources || []).filter((x) => x.count > 0 && !["manual", "history"].includes(x.name));
  $("#chipPop").innerHTML = `<div class="cp-head">${chipState()[1]}</div>
    <div class="cp-list">${rows.length ? rows.map((r) => `<div class="cp-row"><i class="dot ${failed.has(r.name) ? "warn" : "ok"}"></i><span>${esc(SRC_NAME[r.name] || r.name)}</span><em>${failed.has(r.name) ? "needs attention" : `${fmt(r.count)} · ${r.retrieved ? ago(r.retrieved) : ""}`}</em></div>`).join("")
      : `<p class="empty-line">Nothing is connected yet.</p>`}</div>
    <div class="cp-foot"><button class="pill small primary" data-sync="" ${S.job ? "disabled" : ""}>Update now</button><a class="pill small" href="#connections">Connections</a></div>`;
}
// A request made by the user waits for the update that is already running instead of being dropped.
// Background updates (done === null) just skip a turn when something is running.
async function startJob(path, body = {}, done = "Done.", opts = {}) {
  const patient = !opts.background;
  for (let tries = 0; ; tries++) {
    if (S.job && !patient) return false;
    if (!S.job) {
      let r; try { r = await api(path, body); } catch (e) { toast(e.message); return false; }
      if (r.started) break;
      if (!patient) return false;
    }
    if (tries === 0 && done !== null) toast("An update is already running. Yours starts right after it.");
    if (tries > 150) { toast("The running update is taking very long. Try again in a minute."); return false; }
    await new Promise((res) => setTimeout(res, 1500));
    try { const j = await api("job"); if (!j.running) S.job = false; } catch { /* keep waiting */ }
  }
  S.job = true; paintChip();
  return new Promise((resolve) => {
    const poll = async () => {
      let j; try { j = await api("job"); } catch { return setTimeout(poll, 1500); }
      const log = $("#log"); if (log) { log.textContent = j.lines.join("\n"); log.scrollTop = log.scrollHeight; log.hidden = false; }
      if (j.running) return setTimeout(poll, 700);
      S.job = false;
      await load(); paintChip();
      if (done !== null) toast(typeof done === "function" ? done(j) : done);
      resolve(j);
    };
    poll();
  });
}
const syncDone = () => `Updated. ${plural(S.lib.count, "title")} in your library.`;
// quiet background updates: when the app is open and the last update is over an hour old
setInterval(() => {
  const at = S.status?.log?.[0]?.at;
  if (document.hidden || S.job || !hasData() || (at && Date.now() - new Date(at) < 3600e3)) return;
  startJob("sync", {}, null, { background: true });
}, 300000);
setInterval(paintChip, 30000);

/* connecting things */
async function connectField(cfgSvc, field, key) {
  const inp = document.querySelector(`input[data-cfg="${cfgSvc}"][data-field="${field}"]`);
  const value = inp.value.trim(); if (!value) return inp.focus();
  try {
    const r = await api("config", { service: cfgSvc, field, value }); S.status.services = r.services;
  } catch (e) { return toast(e.message); }
  if (key !== "tmdb") toast("Saved. Connecting…");
  if (key === "tmdb") { toast("Key saved. Fetching posters and recommendations…"); await startJob("sync", {}, null); await api("world/refresh", { kinds: ["movie", "tv"] }); await loadWorld(); return render(); }
  await startJob("sync", { services: [key] }, null);
  const c = CONNS.find((x) => x.key === key), n = c ? connCount(c) : 0;
  toast(n ? `Connected. ${plural(n, "item")} found.` : "Saved, but nothing came back. Check the spelling, and that the list is public.");
  render();
}
async function uploadFiles(folder, files, key) {
  let ok = 0;
  for (const f of files) {
    const r = await fetch(`/api/upload?folder=${folder}&name=${encodeURIComponent(f.name)}`, { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: f });
    if (r.ok) ok++; else toast(`${f.name}: ${(await r.json().catch(() => ({}))).error || "could not be added"}`);
  }
  if (!ok) return;
  S.status = await api("status");
  toast(`Reading ${ok === 1 ? "your file" : ok + " files"}…`);
  await startJob("sync", { services: [key] }, null);
  const c = CONNS.find((x) => x.key === key), n = c ? connCount(c) : 0;
  toast(n ? `Done. ${plural(n, "item")} from ${c.name}.` : "The file was added, but nothing could be read from it. Is it the right export?");
  render();
}
async function simklConnect() {
  const dlg = $("#loginDlg"), codeEl = $("#loginCode"), msg = $("#loginMsg"), go = $("#loginGo");
  codeEl.textContent = "…"; msg.textContent = "Getting a code from Simkl…"; go.hidden = true; dlg.showModal();
  let r; try { r = await api("simkl-login", { write: true }); } catch (e) { msg.textContent = e.message; return; }
  if (!r.started) { msg.textContent = "Something else is running. Try again in a moment."; return; }
  S.job = true; paintChip();
  const poll = async () => {
    const j = await api("job").catch(() => null); if (!j) return setTimeout(poll, 1200);
    const line = j.lines.find((l) => /enter the code/i.test(l));
    if (line && codeEl.textContent === "…") {
      const code = line.split(":").pop().trim(); codeEl.textContent = code;
      go.href = `https://simkl.com/pin?user_code=${encodeURIComponent(code)}`; go.hidden = false;
      msg.textContent = "Open Simkl, check that the code matches, and press Allow. This window closes by itself.";
    }
    if (j.running) return setTimeout(poll, 1200);
    S.job = false; const ok = j.lines.some((l) => /connected/i.test(l));
    if (ok) { dlg.close(); toast("Simkl connected. Bringing in your library…"); await load(); await startJob("sync", { services: ["simkl"] }, null); render(); toast(`Simkl connected. ${fmt(srcCount("simkl"))} items.`); }
    else { msg.textContent = j.lines.filter((l) => !/enter the code/i.test(l)).slice(-1)[0] || "The code ran out before it was approved. Close this and try again."; paintChip(); }
  };
  poll();
}

/* ---------------------------------------------------------------- add */
function setupAdd() {
  const f = $("#addForm"), dlg = $("#addDlg");
  f.medium.innerHTML = Object.entries(KINDS).map(([k, d]) => `<option value="${k}">${d.one}</option>`).join("");
  const fill = () => { f.status.innerHTML = STATUS_ORDER.filter((s) => s !== "unknown").map((s) => `<option value="${s}">${statusLabel(s, f.medium.value)}</option>`).join(""); f.status.value = "planned"; };
  f.medium.onchange = fill;
  S.openAdd = () => { f.reset(); f.medium.value = S.route === "library" && S.kind !== "all" ? S.kind : "movie"; fill(); dlg.showModal(); f.title.focus(); };
  $("#addOk").onclick = async (e) => {
    e.preventDefault();
    if (!f.title.value.trim()) return f.title.focus();
    const ids = {}, x = f.extid.value.trim();
    if (/^tt\d+$/.test(x)) ids.imdb = x; else { const m = x.match(/^(mal|steam|anilist)\s*:\s*(\d+)$/i); if (m) ids[m[1].toLowerCase()] = m[2]; }
    try {
      const r = await api("add", { title: f.title.value.trim(), medium: f.medium.value, year: f.year.value || null, status: f.status.value,
        rating: f.rating.value ? Number(f.rating.value) : null, ids });
      dlg.close(); await load(); toast("Added to your library."); if (r.id) sendToSimkl(r.id);
      if (r.id) location.hash = "item/" + encodeURIComponent(r.id);
    } catch (err) { toast(err.message); }
  };
}

/* ---------------------------------------------------------------- events */
function openId(id) { location.hash = "item/" + encodeURIComponent(id); }
document.addEventListener("click", (e) => {
  const t = e.target.closest("[data-act],[data-id],[data-go],[data-kind],[data-status],[data-view],[data-sync],[data-save],[data-pl],[data-play],[data-connect],[data-tab]");
  if (!t) return;
  const d = t.dataset;
  if (d.connect) { const [cs, cf, ck] = d.connect.split(":"); return connectField(cs, cf, ck); }
  if (d.tab) { location.hash = d.tab === "sync" ? "connections/sync" : "connections"; return; }
  if (d.play) { e.preventDefault(); e.stopPropagation(); return play(d.play, d.title); }
  if (d.pl !== undefined) {
    S.list = d.pl && d.pl !== S.list ? d.pl : null; S.limit = 140; S.sort = "listens"; S.asc = false; refreshLib();
    document.querySelectorAll(".pl").forEach((p) => p.setAttribute("aria-pressed", String(p.dataset.pl === S.list)));
    $("#libBody")?.scrollIntoView({ block: "start", behavior: reduce.matches ? "auto" : "smooth" });
    return;
  }
  if (d.id) return openId(d.id);
  if (d.go) { location.hash = d.go; return; }
  if (d.kind) { location.hash = d.kind === "all" ? "library" : "library/" + d.kind; return; }
  if (d.status) { S.fStatus = d.status; S.limit = 140; return refreshLib(); }
  if (d.view) { S.view = d.view; store("view", "", d.view); return refreshLib(); }
  if (d.sync !== undefined) { $("#chipPop").hidden = true; return startJob("sync", d.sync ? { services: [d.sync] } : {}, syncDone); }
  if (d.save) {
    const [svc, field] = d.save.split(":");
    const inp = document.querySelector(`input[data-svc="${svc}"][data-field="${field}"]`);
    return api("config", { service: svc, field, value: inp.value }).then((r) => { S.status.services = r.services; toast("Saved. Sync to use it."); render(); }).catch((err) => toast(err.message));
  }
  switch (d.act) {
    case "shuffle": return reshuffle();
    case "surprise": { const pool = [...document.querySelectorAll(".shelf .tile, .table tr.row")]; const el = pool[Math.floor(Math.random() * pool.length)];
      if (el) { const id = el.dataset.id || decodeURIComponent((el.getAttribute("href") || "").split("item/")[1] || ""); if (id) openId(id); } return; }
    case "closeplayer": { audio?.pause(); const k = $("#dock"); if (k) { k.classList.remove("on"); k.innerHTML = ""; } document.body.classList.remove("has-dock"); return; }
    case "add": return S.openAdd();
    case "more": S.limit += 280; return refreshLib();
    case "dir": S.asc = !S.asc; S.limit = 140; return refreshLib();
    case "clearq": S.q = ""; $("#q").value = ""; return render();
    case "back": return S.cameFrom ? history.back() : (location.hash = "library");
    case "simkl-connect": return simklConnect();
    case "open-folder": return api("open-folder", {}).catch(() => toast("Open the exports/to-import folder in the project."));
    case "simkl-preview": return startJob("push-simkl", { apply: false }, "Preview ready in the log. Nothing was sent.");
    case "simkl-send": {
      const n = S.gaps?.gaps?.simkl?.length || 0;
      if (confirm(`Add ${plural(n, "title")} and their ratings to your Simkl account? Nothing on Simkl is deleted or overwritten.`)) startJob("push-simkl", { apply: true }, "Sent to Simkl.");
    }
  }
});
document.addEventListener("keydown", (e) => {
  const tag = document.activeElement?.tagName;
  if (e.key === "/" && !["INPUT", "TEXTAREA", "SELECT"].includes(tag)) { e.preventDefault(); $(".search").classList.add("open"); $("#q").focus(); }
  if (e.key === "Escape") { $("#sheet").hidden = true; $("#menuBtn").setAttribute("aria-expanded", "false"); $(".search").classList.remove("open"); }
  if (e.key === "Enter" && e.target.matches("[role=link],tr.row")) e.target.click();
  if ((e.key === "Enter" || e.key === " ") && e.target.matches("[role=button][data-play]")) { e.preventDefault(); e.target.click(); }
});
let qT;
$(".search").addEventListener("click", (e) => { if (e.target.closest(".s-pop")) return; $(".search").classList.add("open"); $("#q").focus(); });
$("#q").addEventListener("blur", () => { if (!$("#q").value) $(".search").classList.remove("open"); });
$("#chip").onclick = (e) => { const pop = $("#chipPop"); pop.hidden = !pop.hidden; $("#chip").setAttribute("aria-expanded", String(!pop.hidden)); if (!pop.hidden) paintChipPop(); e.stopPropagation(); };
document.addEventListener("click", (e) => { if (!e.target.closest(".chip-wrap")) { $("#chipPop").hidden = true; $("#chip").setAttribute("aria-expanded", "false"); } });
$("#menuBtn").onclick = () => { const s = $("#sheet"); s.hidden = !s.hidden; $("#menuBtn").setAttribute("aria-expanded", String(!s.hidden)); };
$("#sheet").addEventListener("click", (e) => { if (e.target.closest("a")) { $("#sheet").hidden = true; $("#menuBtn").setAttribute("aria-expanded", "false"); } });
addEventListener("scroll", () => $("#bar").classList.toggle("scrolled", scrollY > 4), { passive: true });
addEventListener("hashchange", () => {
  S.scroll[S.lastHash] = scrollY;
  const from = S.route;
  parseHash();
  const deep = ["item", "title"].includes(S.route);
  S.cameFrom = deep;
  if (deep) S.backLabel = { overview: "Today", discover: "Discover", deck: "The deck", calendar: "Calendar", you: "You", connections: "Connections", library: S.kind === "all" ? "Library" : KINDS[S.kind].label }[from] || "Back";
  render(true);
  S.lastHash = location.hash;
  const y = S.scroll[location.hash];
  scrollTo(0, !deep && y ? y : 0);
});

parseHash(); S.lastHash = location.hash;
setupAdd();
$("#view").innerHTML = `<div class="title-row"><div><span class="sk" style="width:180px;height:30px"></span><span class="sk" style="width:420px;height:18px;margin-top:8px"></span></div></div>
  <div class="split"><div class="stack"><span class="sk" style="height:108px;border-radius:20px"></span><span class="sk" style="height:360px;border-radius:20px"></span></div><div class="stack"><span class="sk" style="height:480px;border-radius:20px"></span></div></div>`;
load().catch((e) => { $("#view").innerHTML = `<div class="blank"><h1 style="font-size:20px;margin:0 0 6px">Otium is not running</h1><p>Open Otium, then reload this page. (${esc(e.message)})</p></div>`; });

/* drop zones, the name field, toggles */
document.addEventListener("dragover", (e) => { const z = e.target.closest(".drop"); if (z) { e.preventDefault(); z.classList.add("over"); } });
document.addEventListener("dragleave", (e) => { e.target.closest?.(".drop")?.classList.remove("over"); });
document.addEventListener("drop", (e) => {
  const z = e.target.closest(".drop"); if (!z) return;
  e.preventDefault(); z.classList.remove("over");
  uploadFiles(z.dataset.folder, [...e.dataTransfer.files], z.dataset.key);
});
document.addEventListener("change", async (e) => {
  const z = e.target.closest(".drop");
  if (z && e.target.type === "file") { const f = [...e.target.files]; e.target.value = ""; return uploadFiles(z.dataset.folder, f, z.dataset.key); }
  const tg = e.target.closest("[data-cfgtoggle]");
  if (tg) { const [cs, cf] = tg.dataset.cfgtoggle.split(":"); const r = await api("config", { service: cs, field: cf, value: tg.checked ? "1" : "" }).catch((x) => toast(x.message)); if (r) { S.status.services = r.services; toast(tg.checked ? "Your changes will be sent to Simkl too." : "Changes stay on this computer."); } }
  if (e.target.id === "pname") {
    const r = await api("config", { service: "profile", field: "name", value: e.target.value.trim() }).catch(() => null);
    if (r) { S.status.services = r.services; chrome(); const st = $("#pnameStamp"); if (st) st.textContent = "Saved"; }
  }
});
document.addEventListener("keydown", (e) => { if ((e.key === "Enter" || e.key === " ") && e.target.matches?.(".drop")) { e.preventDefault(); e.target.querySelector("input")?.click(); } if (e.key === "Enter" && e.target.matches?.(".cx-form .field")) e.target.nextElementSibling?.click(); });
if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
