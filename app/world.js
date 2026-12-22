"use strict";
/* Everything beyond the library: today's picks, Discover, the deck, title pages, the calendar, search, the queue and the diary.
   Loaded after app.js and shares its helpers. All of it reads /api/world and /api/radar, which the tracker keeps on disk. */

const WKINDS = ["movie", "tv", "anime", "manga", "game", "book", "music"];
const ONE = { movie: "film", tv: "series", anime: "anime", manga: "manga", game: "game", book: "book", music: "track" };
const MOODS = {
  light:   ["Light", ["Comedy", "Family", "Slice of Life", "Relaxing", "Sports"], ["Horror", "Thriller", "Crime"]],
  tense:   ["Tense", ["Thriller", "Crime", "Horror", "Mystery", "Stealth"], []],
  big:     ["Big", ["Action", "Adventure", "Sci-Fi", "Fantasy", "Open World", "RPG"], []],
  moving:  ["Moving", ["Drama", "Romance", "Story Rich"], ["Horror"]],
  strange: ["Strange", ["Psychological", "Supernatural", "Atmospheric", "Roguelike", "Mystery"], []],
  real:    ["Real", ["Documentary", "History", "War", "Biography", "Ideas"], []],
};
const ERAS = [["any", "Any time"], ["2020", "2020s"], ["2010", "2010s"], ["2000", "2000s"], ["1990", "1990s"], ["1980", "1980s"], ["old", "Before 1980"]];
const LANG_NAME = { en: "English", ko: "Korean", ja: "Japanese", hi: "Hindi", es: "Spanish", fr: "French", bn: "Bengali", de: "German", it: "Italian", da: "Danish", sv: "Swedish", tr: "Turkish",
  pt: "Portuguese", zh: "Chinese", cn: "Cantonese", ta: "Tamil", te: "Telugu", ml: "Malayalam", fa: "Persian", ar: "Arabic", pl: "Polish", no: "Norwegian", th: "Thai", nl: "Dutch", ru: "Russian" };

Object.assign(S, { world: null, radar: null, idx: new Map(), taken: new Map(), gone: new Set(), dkind: "all", mood: "", era: "any", lang: "any", short: false, seed: Math.random(), dlimit: 42, dealt: new Set() });

/* ---------------------------------------------------------------- loading */
const reg = (list) => { for (const c of list || []) if (c?.key) S.idx.set(c.key, { ...(S.idx.get(c.key) || {}), ...c }); return list || []; };
const cardOf = (k) => S.idx.get(k);
async function loadWorld() {
  const w = await api("world").catch(() => null); if (!w) return;
  const before = S.world?.cards?.length || 0;
  S.world = w; S.me = w.me; reg(w.cards); reg(w.daily?.cards); for (const q of S.me.queue) if (q.card) reg([q.card]);
  if (["overview", "discover", "deck"].includes(S.route) && (!before || Math.abs(w.cards.length - before) > 20) && !document.querySelector("dialog[open]") && (S.route !== "deck" || !before)) render(!before);
  clearTimeout(loadWorld.t); if (w.building) loadWorld.t = setTimeout(loadWorld, 5000);
}
async function loadRadar() {
  const r = await api("radar").catch(() => null); if (!r) return;
  const before = S.radar?.built; S.radar = r;
  reg(r.unfinished); reg((r.events || []).map((e) => e.card));
  if (["overview", "calendar", "discover"].includes(S.route) && r.built !== before && !document.querySelector("dialog[open]")) render();
  clearTimeout(loadRadar.t); if (r.building) loadRadar.t = setTimeout(loadRadar, 5000);
}
const world = () => (S.world?.cards || []).filter((c) => !S.gone.has(c.key));
const me = () => S.me || { queue: [], diary: [], goals: {}, prefs: {}, feedback: {} };
const adventure = () => Number(me().prefs?.adventure ?? 30) / 100;

/* ---------------------------------------------------------------- choosing */
function noise(key) { let h = 2166136261 ^ Math.floor(S.seed * 1e9); for (let i = 0; i < key.length; i++) h = Math.imul(h ^ key.charCodeAt(i), 16777619); return ((h >>> 0) % 1000) / 1000; }
// Near your taste, the match counts. Far from it, quality counts and closeness works against a title.
function rankBy(a) {
  return (c) => { const q = ((c.score || 7) - 6.8) * 0.55; return (1 - a) * c.s + a * (q * 1.6 - (c.s - q) + (c.tags?.includes("wild") ? 0.4 : 0)) + noise(c.key) * (0.5 + a * 0.6); };
}
function spread(list, n, per = 2) {
  const out = [], seeds = {}, gen = {}, by = {};
  for (const c of list) {
    const s = c.because?.[0], g = c.genres?.[0] || c.key;
    if ((s && (seeds[s] || 0) >= per) || (gen[g] || 0) >= Math.max(3, n / 3) || (c.creator && c.medium !== "game" && (by[c.creator] || 0) >= 1)) continue;
    if (s) seeds[s] = (seeds[s] || 0) + 1; gen[g] = (gen[g] || 0) + 1; if (c.creator) by[c.creator] = (by[c.creator] || 0) + 1;
    out.push(c); if (out.length >= n) break;
  }
  return out;
}
const ranked = (list, a = adventure()) => { const f = rankBy(a); return list.map((c) => [f(c), c]).sort((x, y) => y[0] - x[0]).map((x) => x[1]); };
function inMood(c, m) { if (!m) return true; const [, yes, no] = MOODS[m], g = c.genres || []; return g.slice(0, 3).some((x) => yes.includes(x)) && !g.some((x) => no.includes(x)); }
function filtered() {
  return world().filter((c) => (S.dkind === "all" || c.medium === S.dkind) && inMood(c, S.mood) && (S.lang === "any" || c.lang === S.lang) && (!S.short || c.tags?.includes("short"))
    && (S.era === "any" || (c.year && (S.era === "old" ? c.year < 1980 : c.year >= +S.era && c.year < +S.era + 10))));
}
function deal(list) {                                      // one at random, better matches more often, no repeats this session
  let l = ranked(list.filter((c) => !S.dealt.has(c.key) && !S.taken.has(c.key)));
  if (!l.length) { S.dealt.clear(); l = ranked(list); }
  const c = l[Math.floor(l.length * Math.pow(Math.random(), 2.4 - 1.6 * adventure()))]; if (c) S.dealt.add(c.key); return c;
}

/* ---------------------------------------------------------------- acting on a card */
const slim = (c) => ({ key: c.key, medium: c.medium, title: c.title, year: c.year, poster: c.poster, alt_poster: c.alt_poster, creator: c.creator, genres: c.genres, url: c.url, source: c.source, ids: c.ids, score: c.score });
const mark = (key) => document.querySelectorAll(`[data-card="${CSS.escape(key)}"]`);
async function mine(op) { S.me = await api("me", op); if (S.world) S.world.me = S.me; return S.me; }
async function take(key, status = "planned", rating = null) {
  const c = cardOf(key); if (!c) return;
  const r = await api("add", { title: c.title, medium: c.medium, year: c.year, status, rating, poster: c.poster, bd: c.bd, overview: c.overview, genres: c.genres, score: c.score, source: c.source, creator: c.creator,
    album: c.album, url: c.url, ids: c.ids });
  S.taken.set(key, r.id); S.lib = await api("library");
  await mine({ op: "feedback", key, v: "yes", card: slim(c) });
  mark(key).forEach((el) => { el.classList.add("taken"); const b = el.querySelector("[data-do=plan]"); if (b) b.innerHTML = `${icon("check")}${status === "planned" ? "Planned" : "Seen"}`; });
  const k = KINDS[c.medium];
  toast(r.already ? `"${c.title}" is already in your library.` : status === "planned" ? `Added to ${k.plan.toLowerCase()}.` : `Marked as ${k.done.toLowerCase()}${rating ? `, ${rating} of 10` : ""}.`,
    r.already ? null : async () => { await api("unadd", { uid: r.uid }); S.taken.delete(key); await mine({ op: "feedback", key, v: null }); S.lib = await api("library"); render(); });
  chrome(); return r;
}
async function refuse(key) {
  const c = cardOf(key); if (!c) return;
  S.gone.add(key); await mine({ op: "feedback", key, v: "no", card: slim(c) });
  mark(key).forEach((el) => { if (el.matches(".wt")) { el.classList.add("leaving"); setTimeout(() => el.remove(), reduce.matches ? 0 : 260); } });
  toast(`You won't see "${c.title}" again.`, async () => { S.gone.delete(key); await mine({ op: "feedback", key, v: null }); render(); });
}
async function enqueue(ref) {
  const inIt = queued(ref), c = cardOf(ref);
  await mine(c && !S.taken.get(ref) ? { op: "queue", card: slim(c), to: inIt ? "out" : null } : { op: "queue", id: S.taken.get(ref) || ref, to: inIt ? "out" : null });
  toast(inIt ? "Taken out of Up next." : "Added to Up next.");
  document.querySelectorAll(`[data-do=queue][data-key="${CSS.escape(ref)}"]`).forEach((b) => b.setAttribute("aria-pressed", String(!inIt)));
}
const queued = (ref) => me().queue.some((q) => (q.id || q.card.key) === ref || q.id === S.taken.get(ref));
function askRating(key) {
  const c = cardOf(key), d = $("#rateDlg"); if (!c) return;
  d.dataset.key = key; $("#rateTitle").textContent = c.title;
  $("#rateBtns").innerHTML = Array.from({ length: 10 }, (_, i) => `<button data-rate="${i + 1}" aria-label="${i + 1} of 10">${i + 1}</button>`).join("");
  d.showModal();
  return new Promise((res) => { d.onclose = () => { const v = d.returnValue; d.returnValue = ""; res(v === "" || v === "cancel" ? undefined : Number(v) || null); }; });
}
async function sawIt(key) { const r = await askRating(key); if (r === undefined) return false; await take(key, "completed", r); return true; }

/* ---------------------------------------------------------------- small pieces */
const pseudo = (c) => ({ medium: c.medium, title: c.title, poster: c.poster, extra: { header: c.alt_poster } });
const wart = (c, cls = "") => `<span class="art${c.medium === "music" ? " sq" : ""}${cls ? " " + cls : ""}">${cover(pseudo(c))}</span>`;
const hrefOf = (c) => { const id = c.in || S.taken.get(c.key); return id ? `#item/${encodeURIComponent(id)}` : `#title/${encodeURIComponent(c.key)}`; };
const factLine = (c) => [c.year, c.medium === "music" ? c.creator : c.medium === "book" ? c.creator : (c.genres || []).slice(0, 2).join(", "), c.score && `${c.source} ${c.source === "Steam" ? Math.round(c.score * 10) + "%" : fmt(c.score, 1)}`].filter(Boolean).join(" · ");
const planBtn = (c, cls = "mini") => { const has = c.in || S.taken.has(c.key); return `<button class="${cls}" data-do="plan" data-key="${esc(c.key)}"${has ? " disabled" : ""} aria-label="${has ? "In your library" : `Add ${esc(c.title)} to your plan`}">${icon(has ? "check" : "plus")}${has ? "Have it" : "Plan"}</button>`; };
function wtile(c, o = {}) {
  return `<div class="tile wt${c.in || S.taken.has(c.key) ? " taken" : ""}" data-card="${esc(c.key)}">
    <a class="art${c.medium === "music" ? " sq" : ""}" href="${hrefOf(c)}" aria-label="${esc(c.title)}">${cover(pseudo(c))}${o.badge ? `<span class="state">${esc(o.badge)}</span>` : ""}</a>
    ${c.medium === "music" ? `<button class="playbtn on" data-do="hear" data-key="${esc(c.key)}" aria-label="Hear 30 seconds of ${esc(c.title)}">${icon("play")}</button>` : ""}
    ${o.kind ? `<span class="wk">${esc(KINDS[c.medium].one)}${c.wildcard ? `<em>Wild card</em>` : ""}</span>` : ""}
    <a class="tt" href="${hrefOf(c)}">${esc(c.title)}</a>
    <span class="wm">${esc(o.sub || factLine(c))}</span>
    ${o.why !== false && c.why ? `<span class="why">${esc(c.why)}</span>` : ""}
    <span class="wa">${planBtn(c)}${c.in ? "" : `<button class="mini ic" data-do="no" data-key="${esc(c.key)}" aria-label="Not for me: ${esc(c.title)}" title="Not for me">${icon("close")}</button>`}</span></div>`;
}
const shelfRow = (title, sub, cards, o = {}) => (cards.length ? `<section class="dshelf"><h2 class="sec-head">${esc(title)} <span class="meta">${esc(sub)}</span>${o.more ? `<button class="textlink" data-more="${esc(o.more)}">See all</button>` : ""}</h2><div class="dshelf-row${cards.every((c) => c.medium === "music") ? " sqs" : ""}">${cards.map((c) => wtile(c, o.tile ? o.tile(c) : {})).join("")}</div></section>` : "");
const dayName = (iso) => { const d = new Date(iso + "T12:00:00"), n = Math.round((d - new Date(new Date().toDateString())) / 864e5 - 0.5); return n <= 0 ? "Today" : n === 1 ? "Tomorrow" : n < 7 ? d.toLocaleDateString("en-GB", { weekday: "long" }) : d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: d.getFullYear() !== new Date().getFullYear() ? "numeric" : undefined }); };
const clock = (at) => (at ? new Date(at * 1000).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" }) : "");
const working = (what) => `<div class="blank slim"><h2>${esc(what)}</h2><p>The first time takes about a minute. You can keep using the app; this fills in by itself.</p></div>`;

/* ---------------------------------------------------------------- today */
const HPOOLS = { any: "Anything", movie: "Film", tv: "Series", anime: "Anime", manga: "Manga", game: "Game", book: "Book", music: "Music", mine: "From my library" };
function minePool() {
  const l = all().filter((i) => i.poster), sets = [l.filter((i) => i.status === "planned" && i.medium !== "music"), l.filter((i) => i.medium === "game" && !hours(i) && i.extra?.owned), l.filter((i) => i.medium === "music" && i.extra?.liked && i.ids?.spotify),
    l.filter((i) => i.status === "completed" && i.rating >= 9)].filter((x) => x.length);
  return sets.length ? sets[Math.floor(Math.random() * sets.length)] : l;
}
function newPick() {
  const pool = store("hpool", "any");
  if (pool === "mine") { const l = minePool(); S.pick = l.length ? { item: l[Math.floor(Math.random() * l.length)] } : null; return; }
  const kinds = WKINDS.filter((k) => world().some((c) => c.medium === k));
  const k = pool === "any" ? kinds[Math.floor(Math.random() * kinds.length)] : pool;
  const c = deal(world().filter((x) => x.medium === k)); S.pick = c ? { card: c } : null;
}
function hero(finding) {
  const pool = store("hpool", "any");
  if (!S.pick || (S.pick.card && S.gone.has(S.pick.card.key))) newPick();
  const p = S.pick, c = p?.card, it = p?.item, x = c || it, bd = c ? c.bd : it?.extra?.backdrop, ext = it?.extra || {};
  const blurb = c ? c.overview : ext.overview, short = blurb && blurb.length > 230 ? blurb.slice(0, 226).replace(/\s+\S*$/, "") + "…" : blurb;
  const href = c ? hrefOf(c) : it ? `#item/${encodeURIComponent(it.id)}` : "#discover";
  const why = c ? c.why : it ? (it.medium === "music" ? "One you liked" : it.medium === "game" && !hours(it) ? "In your library, never launched" : it.status === "completed" ? `You gave it ${fmt(it.rating, 0)} of 10. Again?` : "Waiting on your plan") : "";
  return `<section class="hero" aria-labelledby="h-hello"${c ? ` data-card="${esc(c.key)}"` : ""}>
    <div class="hero-bg${bd ? " sharp" : ""}" style="${bd || x?.poster ? `background-image:url('${esc(src(bd || x.poster))}')` : ""}"></div>
    <div class="hero-in">
      <div class="hero-text">
        <h1 id="h-hello">${greeting()}, ${esc(profileName())}</h1><p class="sub">${finding}</p>
        ${x ? `<div class="pick-label">${c ? `${esc(KINDS[c.medium].one)} you don't have` : `${esc(KINDS[it.medium].one)} from your library`}</div>
        <a class="pick-title" href="${href}">${esc(x.title)}</a>
        <div class="pick-meta">${esc(c ? factLine(c) : [it.year, it.creator, (it.genres || []).slice(0, 2).join(", ")].filter(Boolean).join(" · "))}</div>
        <div class="pick-why">${esc(why)}</div>${short ? `<p class="pick-blurb">${esc(short)}</p>` : ""}`
        : `<div class="pick-label">${S.world?.building || !S.world ? "Looking around the world for you…" : "Nothing here yet"}</div><p class="pick-blurb">${pool === "movie" || pool === "tv" ? "Films and series need a free TMDB key (Connections)." : "The first picks take about a minute to gather."}</p>`}
        <div class="pick-actions">
          ${c ? `${planBtn(c, "pill primary")}${c.medium === "music" ? `<button class="pill" data-do="hear" data-key="${esc(c.key)}">${icon("play")}Listen</button>` : ""}<a class="pill" href="${href}">Look closer</a><button class="pill" data-do="no" data-key="${esc(c.key)}" data-then="pick">Not for me</button>`
            : it ? (it.ids?.spotify && it.medium === "music" ? `<button class="pill primary" data-play="${esc(it.ids.spotify)}" data-title="${esc(it.title)}">${icon("play")}Play it</button>` : `<a class="pill primary" href="${href}">Open</a>`) : ""}
          <button class="pill" data-act="shuffle">${icon("shuffle")}Another</button>
        </div>
        <div class="seg pools" role="group" aria-label="Suggest">${Object.entries(HPOOLS).map(([k, l]) => `<button data-hpool="${k}" aria-pressed="${pool === k}">${l}</button>`).join("")}</div>
      </div>
      ${x ? `<a class="hero-cover tilt${x.medium === "music" ? " sq" : ""}" href="${href}" tabindex="-1" aria-hidden="true">${c ? wart(c) : art(it)}</a>` : ""}
    </div></section>`;
}
function reshuffle() {
  newPick(); const h = $(".hero"); if (!h) return render();
  const p = S.pick?.card || S.pick?.item; for (const u of [p?.bd || p?.extra?.backdrop, p?.poster]) if (u) new Image().src = src(u);
  const swap = () => { const t = document.createElement("div"); t.innerHTML = hero(S.finding || "").trim(); const n = t.firstElementChild; h.replaceWith(n); applyTint(n, n.querySelector(".hero-cover img")); if (!reduce.matches) requestAnimationFrame(() => n.classList.add("swapped")); n.querySelector("[data-act=shuffle]").focus({ preventScroll: true }); };
  if (reduce.matches) return swap(); h.classList.add("swap"); setTimeout(swap, 180);
}
function continueCard(it) {
  const p = it.progress || {}, step = ["episodes", "chapters"].includes(p.unit), air = S.radar?.aired?.[it.id], out = air?.n || p.total;
  const left = step && out ? Math.max(0, out - p.done) : null, pct = p.total ? Math.min(100, (p.done / p.total) * 100) : null;
  return `<div class="cont" data-cont="${esc(it.id)}"><a href="#item/${encodeURIComponent(it.id)}">${art(it)}</a><div class="cont-b"><a class="rt" href="#item/${encodeURIComponent(it.id)}">${esc(it.title)}</a>
    <span class="rs">${esc(step ? (left === 0 ? "You are up to date" : `${fmt(p.done)} of ${fmt(air?.ended && air.n ? air.n : p.total || out)}${left ? `, ${fmt(left)} left` : ""}`) : progText(it) || statusLabel(it.status, it.medium))}</span>
    ${pct != null ? `<span class="cbar"><i style="width:${pct}%"></i></span>` : ""}
    ${step && left !== 0 ? `<button class="mini" data-step="${esc(it.id)}">${icon("check")}${p.unit === "chapters" ? "Read" : "Watched"} ${fmt(p.done + 1)}</button>` : ""}</div></div>`;
}
function queueList() {
  const q = me().queue.map((e) => (e.id ? { ref: e.id, it: all().find((i) => i.id === e.id) } : { ref: e.card.key, c: e.card })).filter((x) => x.it || x.c);
  if (!q.length) return `<p class="empty-line">Nothing lined up. Open any title and press Up next to put it here.</p>`;
  return `<ol class="queue">${q.map(({ ref, it, c }, n) => `<li>${it ? art(it, "sm") : wart(c, "sm")}<a href="${it ? `#item/${encodeURIComponent(it.id)}` : hrefOf(c)}"><b>${esc((it || c).title)}</b><small>${esc(KINDS[(it || c).medium].one)}</small></a>
    ${n ? `<button class="icon-btn" data-qup="${esc(ref)}" data-n="${n}" aria-label="Move ${esc((it || c).title)} up">${icon("up")}</button>` : ""}<button class="icon-btn" data-qout="${esc(ref)}" aria-label="Take ${esc((it || c).title)} out">${icon("close")}</button></li>`).join("")}</ol>`;
}
function freeCard() {
  const f = (S.radar?.free || []).filter((g) => new Date(g.until) > new Date()), now = f.filter((g) => g.when === "now" && new Date(g.from) <= new Date()), next = f.filter((g) => !now.includes(g));
  if (!f.length) return "";
  return `<h2 class="rail-head">Free to keep</h2><div class="card free">${[...now, ...next.slice(0, 2)].map((g) => `<a href="${esc(g.url)}" target="_blank" rel="noopener noreferrer" class="fg">
    <span class="fg-art">${g.wide || g.poster ? `<img alt="" loading="lazy" src="${esc(src(g.wide || g.poster))}" onerror="this.remove()">` : ""}</span>
    <b>${esc(g.title)}</b><small>${now.includes(g) ? `On ${esc(g.store)} until ${esc(new Date(g.until).toLocaleString("en-GB", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }))}${g.have ? ". You own it already." : ""}` : `From ${esc(new Date(g.from).toLocaleString("en-GB", { weekday: "long", hour: "2-digit", minute: "2-digit" }))}`}</small></a>`).join("")}</div>`;
}
function goalRows() {
  const y = new Date().getFullYear(), g = Object.entries(me().goals).filter(([, v]) => v.year === y);
  return g.map(([k, v]) => { const n = finishedIn(y, k); return `<div class="goal"><span>${esc(KINDS[k].label)}</span><span class="t"><i style="width:${Math.min(100, (n / v.n) * 100)}%"></i></span><b class="num">${fmt(n)}<small> of ${fmt(v.n)}</small></b></div>`; }).join("");
}
function finishedIn(y, kind) {
  const ids = new Set(all().filter((i) => i.medium === kind && i.status === "completed" && (i.dates?.finished || "").startsWith(String(y))).map((i) => i.id));
  for (const e of me().diary) if (e.what === "finished" && e.medium === kind && e.date.startsWith(String(y))) ids.add(e.ref || e.id);
  return ids.size;
}
function renderOverview(v) {
  if (!hasData()) return renderWelcome(v);
  setTitle("Today");
  const items = all(), daily = S.world?.daily?.cards || [], ev = (S.radar?.events || []).filter((e) => e.date >= localDay());
  const doing = items.filter((i) => i.status === "in_progress" && ["tv", "anime", "manga", "movie", "book"].includes(i.medium)).sort((a, b) => lastActive(b).localeCompare(lastActive(a)));
  const yours = ev.filter((e) => e.yours).slice(0, 5), un = (S.radar?.unfinished || []).filter((c) => !S.gone.has(c.key) && !S.taken.has(c.key));
  const finding = S.finding = `${new Date().toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" })}. ${S.world ? `<b>${fmt(world().length)}</b> things out there that you don't have, ready to suggest.` : ""}`;
  const goals = goalRows();
  v.innerHTML = `${hero(finding)}
  ${daily.length ? `<section class="seven" aria-labelledby="h-seven"><h2 class="sec-head" id="h-seven">Today's ${["", "one", "two", "three", "four", "five", "six", "seven"][daily.length]} <span class="meta">one of each kind, new every morning</span><button class="textlink" data-act="decide">Help me choose</button></h2>
    <div class="seven-row">${daily.map((c) => wtile(c, { kind: true })).join("")}</div></section>` : S.world?.building ? working("Gathering today's picks") : ""}
  <div class="split home"><div class="stack">
    ${doing.length ? `<h2 class="rail-head">Carry on</h2><div class="conts">${doing.slice(0, 6).map(continueCard).join("")}</div>` : ""}
    ${un.length ? shelfRow("You never went on with these", "the next part of something you finished", un.slice(0, 12), { tile: (c) => ({ sub: `After ${c.after}`, why: false }), more: "unfinished" }) : ""}
    </div>
    <aside class="stack" aria-label="Next">
      <h2 class="rail-head">Up next</h2><div class="card">${queueList()}</div>
      ${yours.length ? `<h2 class="rail-head">Coming up <a class="meta textlink" href="#calendar">Calendar</a></h2><div class="card"><div class="cal-mini">${yours.map((e) => `<a href="${e.id ? `#item/${encodeURIComponent(e.id)}` : hrefOf(e.card)}"><b>${esc(e.title)}</b><small>${esc(e.sub)}</small><em>${esc(dayName(e.date))}</em></a>`).join("")}</div></div>` : ""}
      ${freeCard()}
      ${goals ? `<h2 class="rail-head">Goals for ${new Date().getFullYear()} <a class="meta textlink" href="#you/diary">Change</a></h2><div class="card goals">${goals}</div>` : ""}
    </aside></div>
  ${onThisDay(items)}`;
}
const localDay = (d = new Date()) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

/* ---------------------------------------------------------------- discover */
function renderDiscover(v) {
  setTitle("Discover");
  const L = world(), n = {}; for (const c of L) n[c.medium] = (n[c.medium] || 0) + 1;
  const langs = {}; for (const c of L) if ((S.dkind === "all" || c.medium === S.dkind) && c.lang && c.lang !== "en") langs[c.lang] = (langs[c.lang] || 0) + 1;
  const langOpts = [["any", "Any language"], ["en", "English"], ...Object.entries(langs).filter(([, x]) => x >= 4).sort((a, b) => b[1] - a[1]).map(([k]) => [k, LANG_NAME[k] || k.toUpperCase()])];
  v.innerHTML = `<div class="title-row"><div><h1>Discover</h1><p class="sub">${L.length ? `<b>${fmt(L.length)}</b> things you don't have. The list changes every day.` : "Things you don't have, from everywhere."}</p></div>
    <div class="actions"><button class="pill" data-act="decide">Help me choose</button><a class="pill primary" href="#deck">${icon("shuffle")}Open the deck</a></div></div>
  <div class="kinds" style="--n:8" role="group" aria-label="Kind">${["all", ...WKINDS].map((k) => `<button class="kc" data-dkind="${k}" aria-pressed="${S.dkind === k}"><span class="l">${k === "all" ? "Everything" : KINDS[k].label}</span><span class="v">${fmt(k === "all" ? L.length : n[k] || 0)}</span></button>`).join("")}</div>
  <div class="tools dtools"><div class="seg" role="group" aria-label="Mood">${Object.entries(MOODS).map(([k, [l]]) => `<button data-mood="${k}" aria-pressed="${S.mood === k}">${l}</button>`).join("")}</div>
    ${menu("era", ERAS, S.era, "From")}${langOpts.length > 2 ? menu("lang", langOpts, S.lang, "In") : ""}<button class="pill quiet" data-act="short" aria-pressed="${S.short}">Short</button>
    <label class="far"><span>My taste</span><input type="range" id="far" min="0" max="100" step="5" value="${Math.round(adventure() * 100)}" aria-label="How far from your usual taste"><span>Far from it</span></label></div>
  <div id="dBody">${discBody()}</div>`;
}
const plain = () => S.dkind === "all" && !S.mood && S.era === "any" && S.lang === "any" && !S.short && !S.view1;
function discBody() {
  const L = world();
  if (!L.length) return S.world?.building || !S.world ? working("Looking through seven catalogues") : `<div class="blank"><h2>Nothing arrived</h2><p>The catalogues could not be reached. It tries again by itself the next time you open the app.</p><button class="pill" data-act="refresh-disc">Try now</button></div>`;
  if (!plain()) {
    const un = S.view1 === "unfinished", list = un ? (S.radar?.unfinished || []).filter((c) => !S.gone.has(c.key)) : ranked(filtered()), show = list.slice(0, S.dlimit);
    return `<h2 class="sec-head">${un ? "You never went on with these" : plural(list.length, "match", "matches")} <button class="textlink" data-act="dclear">Clear</button>${un ? "" : `<button class="textlink" data-act="redeal">Shuffle these</button>`}</h2>
      ${list.length ? `<div class="shelf${S.dkind === "music" ? " sqs" : ""}">${show.map((c) => wtile(c, un ? { sub: `After ${c.after}`, why: false } : { kind: S.dkind === "all" })).join("")}</div>${list.length > show.length ? `<div class="more"><button class="pill" data-act="dmore">Show more</button></div>` : ""}`
      : `<div class="blank slim"><h2>Nothing fits all of that</h2><p>Loosen one of the choices above.</p></div>`}`;
  }
  const a = adventure(), top = ranked(L), of = (f, n = 14, per) => spread(top.filter(f), n, per), k = (m) => (c) => c.medium === m;
  const used = new Set(), once = (list) => list.filter((c) => !used.has(c.key) && used.add(c.key));
  const seeds = {}; for (const c of L) if (["movie", "tv", "anime"].includes(c.medium)) for (const b of (c.because || []).slice(0, 1)) (seeds[b] = seeds[b] || []).push(c);
  const sl = Object.entries(seeds).filter(([, l]) => l.length >= 6).sort((x, y) => noise(y[0]) - noise(x[0])).slice(0, 2);
  const un = (S.radar?.unfinished || []).filter((c) => !S.gone.has(c.key) && !S.taken.has(c.key));
  const kind = { tile: () => ({ kind: true }) };
  return [
    shelfRow(a > 0.65 ? "Far from your usual" : "Picked for you", "a mix of every kind", once(WKINDS.flatMap((m) => of(k(m), 2)).sort((x, y) => noise(x.key) - noise(y.key))), kind),
    shelfRow("You never went on with these", "the next part of something you finished", un.slice(0, 14), { tile: (c) => ({ sub: `After ${c.after}`, why: false }), more: "unfinished" }),
    shelfRow("Games to try", "by tags you play, and well reviewed", once(of(k("game"))), { more: "game" }),
    shelfRow("Loved by the few who found them", "high marks, small crowds", once(spread(top.filter((c) => c.tags?.includes("gem") && c.medium !== "music"), 14, 1)), kind),
    shelfRow("Artists you have not saved yet", "press play for 30 seconds", once(of(k("music"), 14, 3)), { more: "music" }),
    ...sl.map(([s, l]) => shelfRow(`After ${s}`, "what others who loved it went to", once(ranked(l).slice(0, 14)))),
    shelfRow("Books", "nothing in your library yet, so this starts from the stories you like on screen", once(of(k("book"))), { more: "book" }),
    shelfRow("Manga", "including the source of anime you loved", once(of(k("manga"))), { more: "manga" }),
    shelfRow("From somewhere else", "films and series in other languages", once(spread(top.filter((c) => c.tags?.includes("abroad") && ["movie", "tv"].includes(c.medium)), 14)), { tile: (c) => ({ sub: [LANG_NAME[c.lang], c.year].filter(Boolean).join(" · ") }) }),
    shelfRow("Short ones", "for when there is not much time", once(spread(top.filter((c) => c.tags?.includes("short")), 14)), kind),
    shelfRow("Wild cards", "well made, and nothing like your usual", once(spread(ranked(L.filter((c) => c.tags?.includes("wild") && (c.score || 0) >= 7.3), 1), 14)), kind),
    shelfRow("Everyone is watching", "popular this week", once(top.filter((c) => c.tags?.includes("trending") && c.medium !== "game").slice(0, 14)), kind),
  ].join("") + `<div class="more"><button class="pill" data-act="refresh-disc">${icon("sync")}Bring in new things</button></div>`;
}
function refreshDisc() { const b = $("#dBody"); if (!b) return render(); b.innerHTML = discBody(); stagger(b); }

/* ---------------------------------------------------------------- the deck: one at a time, four answers */
function renderDeck(v) {
  setTitle("The deck");
  const pool = filtered();
  if (!S.card || S.gone.has(S.card.key) || S.taken.has(S.card.key) || !pool.some((c) => c.key === S.card.key)) S.card = deal(pool);
  const c = S.card;
  if (!c) { v.innerHTML = S.world ? `<div class="blank"><h2>${S.world.building ? "Shuffling the deck…" : "No cards fit"}</h2><p>Clear the choices on Discover to use the whole deck.</p><a class="pill" href="#discover">Discover</a></div>` : working("Shuffling the deck"); return; }
  v.innerHTML = `<div class="deck" data-card="${esc(c.key)}"><div class="deck-bg" style="${c.bd || c.poster ? `background-image:url('${esc(src(c.bd || c.poster))}')` : ""}"></div>
    <div class="deck-top"><div class="seg" role="group" aria-label="Kind">${["all", ...WKINDS].map((k) => `<button data-dkind="${k}" aria-pressed="${S.dkind === k}">${k === "all" ? "Everything" : KINDS[k].label}</button>`).join("")}</div><a class="icon-btn" href="#discover" aria-label="Leave the deck">${icon("close")}</a></div>
    <div class="deck-in"><a href="${hrefOf(c)}" class="deck-cover tilt" tabindex="-1" aria-hidden="true">${wart(c)}</a>
      <div class="deck-t"><span class="pick-label">${esc(KINDS[c.medium].one)}</span><h1><a href="${hrefOf(c)}">${esc(c.title)}</a></h1><div class="pick-meta">${esc([factLine(c), c.genres?.slice(2, 5).join(", "), LANG_NAME[c.lang] && c.lang !== "en" ? LANG_NAME[c.lang] : "", c.price].filter(Boolean).join(" · "))}</div>
        <div class="pick-why">${esc(c.why || "")}</div>${c.overview ? `<p class="pick-blurb">${esc(c.overview)}</p>` : ""}
        ${c.medium === "music" ? `<button class="pill" data-do="hear" data-key="${esc(c.key)}">${icon("play")}Listen</button>` : ""}</div></div>
    <div class="deck-acts"><button data-deck="no"><kbd>←</kbd>Not for me</button><button data-deck="seen"><kbd>↑</kbd>${["game"].includes(c.medium) ? "Played it" : ["book", "manga"].includes(c.medium) ? "Read it" : c.medium === "music" ? "Know it" : "Seen it"}</button><button data-deck="skip"><kbd>↓</kbd>Maybe later</button><button class="yes" data-deck="yes"><kbd>→</kbd>${esc(KINDS[c.medium].plan)}</button></div></div>`;
}
async function deckDo(a) {
  const c = S.card; if (!c || deckDo.busy) return; deckDo.busy = true;
  try {
    if (a === "seen" && !(await sawIt(c.key))) return;
    const el = $(".deck-in"); if (el && !reduce.matches) { el.dataset.out = a; await new Promise((r) => setTimeout(r, 190)); }
    if (a === "yes") await take(c.key); if (a === "no") await refuse(c.key);
    S.card = null; render(); const n = $(".deck-in"); if (n && !reduce.matches) n.classList.add("in");
  } catch (e) { toast(e.message); } finally { deckDo.busy = false; }
}

/* ---------------------------------------------------------------- help me choose: time and mood in, three out */
const TIMES = { half: ["Half an hour", ["tv", "anime", "manga", "music"]], film: ["An hour or two", ["movie", "game", "anime", "tv"]], night: ["The whole evening", ["game", "movie", "book", "tv"]] };
function paintDecide() {
  S.time = S.time || "film"; S.dm = S.dm || "";
  const kinds = TIMES[S.time][1], ok = (c) => kinds.includes(c.medium) && inMood(c, S.dm) && (S.time !== "half" || c.medium !== "game" || c.tags?.includes("short"));
  const out = [], own = all().filter((i) => i.status === "planned" && i.poster && ok({ medium: i.medium, genres: (i.genres || []).map((g) => ({ "Science Fiction": "Sci-Fi", Suspense: "Thriller" }[g] || g)) }));
  if (own.length) out.push({ it: own[Math.floor(Math.random() * own.length)] });
  for (let n = 0; out.length < 3 && n < 20; n++) { const c = deal(world().filter((x) => ok(x) && !out.some((o) => o.c?.medium === x.medium && kinds.length > 2))); if (c) out.push({ c }); else break; }
  $("#decideBody").innerHTML = `<div class="dq"><div class="seg" role="group" aria-label="Time">${Object.entries(TIMES).map(([k, [l]]) => `<button data-time="${k}" aria-pressed="${S.time === k}">${l}</button>`).join("")}</div>
    <div class="seg" role="group" aria-label="Mood"><button data-dm="" aria-pressed="${!S.dm}">Any mood</button>${Object.entries(MOODS).map(([k, [l]]) => `<button data-dm="${k}" aria-pressed="${S.dm === k}">${l}</button>`).join("")}</div></div>
    <div class="three">${out.length ? out.map(({ it, c }) => { const x = it || c; return `<a class="th" href="${it ? `#item/${encodeURIComponent(it.id)}` : hrefOf(c)}">${it ? art(it) : wart(c)}<span class="wk">${esc(KINDS[x.medium].one)}</span><b>${esc(x.title)}</b><small>${esc(it ? "On your plan already" : c.why)}</small></a>`; }).join("") : `<p class="empty-line">Nothing fits that. Try another mood.</p>`}</div>
    <div class="dlg-foot"><button class="pill" data-act="redecide">${icon("shuffle")}Three others</button></div>`;
}

/* ---------------------------------------------------------------- any title in the world */
const facts = (l) => (l?.length ? `<dl class="kv">${l.map(([a, b]) => `<dt>${esc(a)}</dt><dd>${esc(b)}</dd>`).join("")}</dl>` : "");
function moreBlocks(d) {
  const w = d.where, links = w?.links || [];
  return `${d.trailer ? `<section class="card s6 trailer"><button data-yt="${esc(d.trailer)}" aria-label="Play the trailer"><img alt="" loading="lazy" src="${esc(src(`https://i.ytimg.com/vi/${d.trailer}/maxresdefault.jpg`))}" onerror="this.onerror=null;this.src='${esc(src(`https://i.ytimg.com/vi/${d.trailer}/hqdefault.jpg`))}'"><span>${icon("play")}Trailer</span></button></section>` : ""}
  ${d.shots?.length ? `<section class="s6 shots" aria-label="Screenshots">${d.shots.map((s) => `<a href="${esc(s.l)}" target="_blank" rel="noopener noreferrer"><img alt="" loading="lazy" src="${esc(src(s.l))}"></a>`).join("")}</section>` : ""}
  ${d.tracks?.length ? `<section class="card s6"><div class="card-head"><h2>Start with these</h2><span class="meta">30-second previews</span></div><div class="mlist">${d.tracks.map((t, i) => `<button class="mrow trk" data-hear="${esc(t.key)}" data-t="${esc(t.title)}" data-a="${esc(d.artist?.name || "")}" data-c="${esc(d.card.poster || "")}"><span class="rk num">${i + 1}</span>${icon("play")}<span class="who"><span class="rt">${esc(t.title)}</span></span><span class="pc num">${Math.floor(t.secs / 60)}:${String(t.secs % 60).padStart(2, "0")}</span></button>`).join("")}</div></section>` : ""}
  ${w?.names?.length || links.length ? `<section class="card s6 where"><h2>Where to ${["manga", "book"].includes(d.card.medium) ? "read" : "watch"}</h2><p>${links.length ? links.map(([n, u]) => `<a class="pill small" href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(n)}${icon("ext")}</a>`).join("") : `${esc(w.names.join(", "))} <span class="faint">in ${w.region === "Bangladesh" ? "Bangladesh" : "the United States"}${w.region === "Bangladesh" ? "" : "; no listing for Bangladesh"}. Data from JustWatch.</span>`}</p></section>` : ""}
  ${d.cast?.length ? `<section class="s6"><h2 class="sec-head">${["anime", "manga"].includes(d.card.medium) ? "Characters" : "Cast"}</h2><div class="cast">${d.cast.map((p) => `<div><span class="face">${p.img ? `<img alt="" loading="lazy" src="${esc(src(p.img))}" onerror="this.remove()">` : ""}</span><b>${esc(p.name)}</b>${p.as ? `<small>${esc(p.as)}</small>` : ""}</div>`).join("")}</div></section>` : ""}
  ${d.related?.length ? `<div class="s6">${shelfRow("Part of the same story", "", d.related, { tile: (c) => ({ sub: [c.rel, c.year].filter(Boolean).join(" · "), why: false }) })}</div>` : ""}
  ${d.similar?.length ? `<div class="s6">${shelfRow(d.similar_title || "More like this", d.card.medium === "game" ? "shares the most tags" : "", d.similar, { tile: (c) => ({ badge: c.in ? "In your library" : "", why: false }) })}</div>` : ""}`;
}
async function renderTitle(v) {
  const key = S.arg; let c = cardOf(key); setTitle(c?.title || "Title");
  const draw = (d) => {
    c = d?.card || c; if (!c) return;
    setTitle(c.title);
    const id = c.in || S.taken.get(key), sp = `https://open.spotify.com/search/${encodeURIComponent(`${c.title} ${c.creator || ""}`)}`;
    v.innerHTML = `<button class="back" data-act="back">${icon("back")}${esc(S.backLabel || "Back")}</button>
    <header class="obj big${c.bd ? " has-bd" : ""}" data-card="${esc(key)}">${c.bd ? `<span class="bd" style="background-image:url('${esc(src(c.bd))}')"></span>` : ""}${wart(c)}
      <div style="min-width:0"><div class="faint">${esc([KINDS[c.medium].one, c.year, c.fmt && c.fmt !== KINDS[c.medium].one ? c.fmt : ""].filter(Boolean).join(" · "))}</div><h1>${esc(c.title)}</h1>${d?.tagline ? `<div class="tagline">${esc(d.tagline)}</div>` : ""}
        <div class="meta">${c.creator ? `<span>${esc(c.creator)}</span>` : ""}${c.score ? `<span>${esc(c.source)} <b class="num">${c.source === "Steam" ? Math.round(c.score * 10) + "%" : fmt(c.score, 1)}</b></span>` : ""}${c.price ? `<span>${esc(c.price)}${c.off ? `, ${c.off}% off` : ""}</span>` : ""}</div>
        ${c.genres?.length ? `<div class="genres">${esc(c.genres.join(", "))}</div>` : ""}${d?.known && c.why ? `<div class="pick-why">${esc(c.why)}</div>` : ""}
        <div class="pick-actions">${id ? `<a class="pill primary" href="#item/${encodeURIComponent(id)}">${icon("check")}In your library</a>` : `${planBtn(c, "pill primary")}<button class="pill" data-do="seen" data-key="${esc(key)}">${c.medium === "game" ? "Played it" : ["book", "manga"].includes(c.medium) ? "Read it" : c.medium === "music" ? "Know it" : "Seen it"}</button>`}
          ${c.medium === "music" ? `<button class="pill" data-do="hear" data-key="${esc(key)}">${icon("play")}Listen</button><a class="pill" href="${esc(sp)}" target="_blank" rel="noopener noreferrer">Spotify${icon("ext")}</a>` : ""}
          <button class="pill" data-do="queue" data-key="${esc(key)}" aria-pressed="${queued(key)}">Up next</button>
          ${id ? "" : `<button class="pill" data-do="no" data-key="${esc(key)}" data-then="back">Not for me</button>`}<a class="pill" href="${esc(c.url)}" target="_blank" rel="noopener noreferrer">${esc(c.source)}${icon("ext")}</a></div></div></header>
    <div class="six">${c.overview ? `<section class="card ${d?.facts?.length ? "s4" : "s6"}"><div class="card-head"><h2>About</h2></div><p class="prose">${esc(c.overview).replace(/\n+/g, "<br><br>")}</p></section>` : ""}
      ${d?.facts?.length ? `<section class="card ${c.overview ? "s2" : "s6"}"><div class="card-head"><h2>Details</h2></div>${facts(d.facts)}</section>` : ""}
      ${d ? moreBlocks(d) : `<div class="s6"><span class="sk" style="height:220px;border-radius:20px"></span></div>`}</div>`;
    applyTint(document.body, v.querySelector(".obj img"));
  };
  if (S.page?.key === key) return draw(S.page.d);
  if (c) draw(null); else v.innerHTML = `<div class="title-row"><span class="sk" style="width:300px;height:30px"></span></div><span class="sk" style="height:320px;border-radius:20px"></span>`;
  try {
    const d = await api("title?key=" + encodeURIComponent(key)); reg([d.card]); reg(d.similar); reg(d.related); S.page = { key, d };
    if (S.route === "title" && S.arg === key) draw(d);
  } catch (e) {
    if (S.route !== "title" || S.arg !== key) return;
    if (c) { v.querySelector(".sk")?.parentElement.remove(); toast(`More details could not be loaded: ${e.message}`); } else v.innerHTML = `<div class="blank"><h2>This page could not be loaded</h2><p>${esc(e.message)}</p><a class="pill" href="#discover">Discover</a></div>`;
  }
}
async function itemMore(it) {                              // the same extras under a title you own
  const box = $("#itemMore"); if (!box) return;
  const d = await api("title?id=" + encodeURIComponent(it.id)).catch(() => null);
  if (!d || d.none || S.route !== "item" || S.arg !== it.id || !$("#itemMore")) return;
  reg(d.similar); reg(d.related); $("#itemMore").innerHTML = moreBlocks({ ...d, tracks: it.medium === "music" ? d.tracks : null });
}

/* ---------------------------------------------------------------- calendar */
function renderCalendar(v) {
  setTitle("Calendar");
  const only = store("calmine", "all") === "mine", ev = (S.radar?.events || []).filter((e) => e.date >= localDay() && (!only || e.yours));
  const now = new Date(), week = localDay(new Date(now.getFullYear(), now.getMonth(), now.getDate() + 7)), groups = new Map();
  for (const e of ev) { const g = e.date < week ? "In the next seven days" : new Date(e.date + "T12:00:00").toLocaleDateString("en-GB", { month: "long", year: "numeric" }); groups.set(g, [...(groups.get(g) || []), e]); }
  const row = (e) => { const d = new Date(e.date + "T12:00:00"), c = e.card; return `<div class="ev${e.yours ? " yours" : ""}"${c ? ` data-card="${esc(c.key)}"` : ""}><span class="ed"><b>${d.getDate()}</b><small>${d.toLocaleDateString("en-GB", { weekday: "short" })}</small></span>
    <a href="${e.id ? `#item/${encodeURIComponent(e.id)}` : hrefOf(c)}" class="ea">${wart({ medium: e.kind, title: e.title, poster: e.poster }, "sm")}<span><b>${esc(e.title)}</b><small>${esc([KINDS[e.kind].one, e.sub, clock(e.at)].filter(Boolean).join(" · "))}</small></span></a>
    <span class="ew">${e.yours ? `<em>${e.id ? "You follow this" : "Next for you"}</em>` : ""}</span>${c ? planBtn(c) : ""}</div>`; };
  const deals = S.radar?.deals || [];
  v.innerHTML = `<div class="title-row"><div><h1>Calendar</h1><p class="sub">New episodes of what you follow, and films and games on the way that fit your taste.</p></div>
    <div class="actions"><div class="seg" role="group" aria-label="Show"><button data-cal="all" aria-pressed="${!only}">Everything</button><button data-cal="mine" aria-pressed="${only}">Only mine</button></div></div></div>
  <div class="split"><div>${groups.size ? [...groups].map(([g, l]) => `<section class="evs"><h2 class="sec-head">${esc(g)} <span class="meta">${fmt(l.length)}</span></h2>${l.map(row).join("")}</section>`).join("") : S.radar?.building || !S.radar ? working("Checking release dates") : `<div class="blank slim"><h2>Nothing dated yet</h2><p>Dates show up here as soon as they are announced.</p></div>`}</div>
    <aside class="stack">${freeCard()}${deals.length ? `<h2 class="rail-head">On your list, on sale</h2><div class="card"><div class="cal-mini deals">${deals.slice(0, 12).map((d) => `<a href="${esc(d.url)}" target="_blank" rel="noopener noreferrer"><b>${esc(d.title)}</b><small>${esc(d.price || "")} on Steam, US price</small><em>${d.off}% off</em></a>`).join("")}</div></div>` : ""}</aside></div>`;
}

/* ---------------------------------------------------------------- search: your library at once, the world a moment later */
const grid = (c) => (c.medium === "movie" || c.medium === "tv" ? "screen" : c.medium);
function sline(c, own) {
  const x = own || c;
  return `<a class="sr" href="${own ? `#item/${encodeURIComponent(own.id)}` : hrefOf(c)}" role="option">${own ? art(own, "sm") : wart(c, "sm")}<span><b>${esc(x.title)}</b><small>${esc([KINDS[x.medium].one, x.year, x.creator].filter(Boolean).join(" · "))}</small></span><em>${own ? esc(statusLabel(own.status, own.medium)) : c.in ? "In your library" : ""}</em></a>`;
}
let sTimer, sNo = 0;
function searchType(q) {
  const p = $("#sPop"); S.sq = q; clearTimeout(sTimer);
  if (q.trim().length < 2) { p.hidden = true; return; }
  const own = sorted(all().filter((i) => hit(i, q))).sort((a, b) => b.title.toLowerCase().startsWith(q.toLowerCase()) - a.title.toLowerCase().startsWith(q.toLowerCase()));
  const paint = (r, state) => {
    const seen = new Set(own.map((i) => i.id)), ext = (r?.items || []).filter((c) => !c.in || !seen.has(c.in)); reg(ext);
    const by = {}; for (const c of ext) (by[grid(c)] = by[grid(c)] || []).push(c);
    const NAMES = { screen: "Films and series", anime: "Anime", manga: "Manga", game: "Games", book: "Books", music: "Music" };
    p.innerHTML = `${own.length ? `<h3>In your library <button class="textlink" data-act="liball">Show all ${fmt(own.length)}</button></h3>${own.slice(0, 4).map((i) => sline(null, i)).join("")}` : ""}
      ${Object.keys(NAMES).filter((k) => by[k]).map((k) => `<h3>${NAMES[k]}</h3>${by[k].slice(0, 4).map((c) => sline(c)).join("")}`).join("")}
      ${state ? `<p class="s-note">Searching everywhere else…</p>` : !own.length && !ext.length ? `<p class="s-note">Nothing found for "${esc(q)}". <button class="textlink" data-act="add">Add it by hand</button></p>` : r?.missing?.length ? `<p class="s-note">Some catalogues did not answer, so this may not be everything.</p>` : ""}`;
    p.hidden = false;
  };
  paint(null, true); const n = ++sNo;
  sTimer = setTimeout(async () => { const r = await api("search?q=" + encodeURIComponent(q.trim())).catch(() => ({ items: [], missing: ["all"] })); if (n === sNo && !p.hidden) paint(r, false); }, 320);
}
function closeSearch() { sNo++; clearTimeout(sTimer); $("#sPop").hidden = true; }

/* ---------------------------------------------------------------- 30-second previews */
let audio;
async function hear(key, title, artist, coverUrl) {
  const c = cardOf(key) || {}, id = key.split("-")[1]; title = title || c.title; artist = artist || c.creator; coverUrl = coverUrl || c.poster;
  let dock = $("#dock"); if (!dock) { dock = document.createElement("div"); dock.id = "dock"; document.body.appendChild(dock); }
  dock.innerHTML = `<div class="pv"><span class="art sq">${coverUrl ? `<img alt="" src="${esc(src(coverUrl))}">` : ""}</span><div><b>${esc(title)}</b><small>${esc(artist || "")} · 30-second preview</small><span class="cbar"><i></i></span></div>
    <button class="icon-btn" data-act="pvtoggle" aria-label="Pause or play">${icon("pause")}</button><a class="pill small" href="https://open.spotify.com/search/${encodeURIComponent(`${title} ${artist || ""}`)}" target="_blank" rel="noopener noreferrer">Spotify${icon("ext")}</a></div><button class="icon-btn" data-act="closeplayer" aria-label="Close the player">${icon("close")}</button>`;
  dock.classList.add("on"); document.body.classList.add("has-dock"); audio?.pause();
  const a = (audio = new Audio());
  try {
    const { url } = await api("preview?id=" + id); if (!url) throw new Error("this track has no preview"); if (audio !== a) return;
    a.src = url; a.volume = 0.8;
    a.ontimeupdate = () => { const i = dock.querySelector(".cbar i"); if (i && audio === a) i.style.width = `${(a.currentTime / (a.duration || 30)) * 100}%`; };
    a.onplay = a.onpause = () => { const b = dock.querySelector("[data-act=pvtoggle]"); if (b && audio === a) b.innerHTML = icon(a.paused ? "play" : "pause"); };
    await a.play();
  } catch (e) { if (audio === a && e.name !== "AbortError") toast(`Could not play it: ${e.message}`); }
}

/* ---------------------------------------------------------------- diary, goals and the year */
function renderDiary() {
  const y = new Date().getFullYear(), days = {}, add = (d, n = 1) => { if (d && d.startsWith(String(y))) days[d.slice(0, 10)] = (days[d.slice(0, 10)] || 0) + n; };
  for (const i of all()) if (i.medium !== "music" && i.medium !== "learning") for (const d of new Set([i.dates?.finished, i.dates?.last])) add(d);
  const bulk = Object.entries(days).filter(([, n]) => n > 10).map(([d]) => d); bulk.forEach((d) => delete days[d]);
  for (const e of me().diary) add(e.date);
  const start = new Date(y, 0, 1), lead = (start.getDay() + 6) % 7, total = Math.round((new Date(y, 11, 31) - start) / 864e5) + 1;
  const cells = Array.from({ length: total }, (_, n) => { const d = new Date(y, 0, 1 + n), k = localDay(d), c = days[k] || 0; return `<i data-l="${c ? Math.min(4, Math.ceil(Math.sqrt(c))) : 0}"${d > new Date() ? ' class="f"' : ""} title="${d.toLocaleDateString("en-GB", { day: "numeric", month: "long" })}: ${c ? plural(c, "title") : "nothing"}"></i>`; });
  const WHAT = { finished: (e) => (KINDS[e.medium]?.done || "Finished"), episodes: (e) => `Watched ${plural(e.n || 1, "episode")} of`, chapters: (e) => `Read ${plural(e.n || 1, "chapter")} of`, note: () => "" };
  const past = all().filter((i) => i.dates?.finished && i.medium !== "music" && !bulk.includes(i.dates.finished.slice(0, 10))).map((i) => ({ date: i.dates.finished.slice(0, 10), what: "finished", medium: i.medium, title: i.title, ref: i.id }));
  const logged = new Set(me().diary.map((e) => e.what + e.ref)), list = [...me().diary, ...past.filter((e) => !logged.has(e.what + e.ref))].sort((a, b) => b.date.localeCompare(a.date)).slice(0, 80), by = new Map();
  for (const e of list) by.set(e.date, [...(by.get(e.date) || []), e]);
  const active = Object.keys(days).length;
  return `<section class="card"><div class="card-head"><h2>Your ${y}</h2><span class="meta">${plural(active, "day")} with something logged</span></div>
    <div class="heat-w"><div class="heat">${"<b></b>".repeat(lead)}${cells.join("")}</div></div>${bulk.length ? `<p class="faint sm-note">${plural(bulk.length, "day")} with more than 10 titles ${bulk.length === 1 ? "is" : "are"} left out: that is an import, not a day of watching.</p>` : ""}</section>
  <div class="split" style="margin-top:14px"><section class="card"><div class="card-head"><h2>Diary</h2><span class="meta">only on this computer</span></div>
      <form id="noteForm" class="note"><input class="field" name="note" placeholder="Write a line about today" autocomplete="off" aria-label="A line about today"><button class="pill">Save</button></form>
      ${list.length ? [...by].map(([d, es]) => `<div class="dd"><h3>${esc(new Date(d + "T12:00:00").toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "long", year: "numeric" }))}</h3>${es.map((e) => `<p>${WHAT[e.what] ? esc(WHAT[e.what](e)) : ""} ${e.title ? (e.ref && all().some((i) => i.id === e.ref) ? `<a href="#item/${encodeURIComponent(e.ref)}">${esc(e.title)}</a>` : `<b>${esc(e.title)}</b>`) : ""} ${e.note ? `<q>${esc(e.note)}</q>` : ""}${e.id ? `<button class="icon-btn" data-unlog="${esc(e.id)}" aria-label="Remove this line">${icon("close")}</button>` : ""}</p>`).join("")}</div>`).join("") : `<p class="empty-line">Finish something, or count an episode on Today, and it is written here.</p>`}</section>
    <aside class="stack"><section class="card goals"><div class="card-head"><h2>Goals for ${y}</h2></div>${goalRows() || `<p class="empty-line">Set a number below and Today shows how far along you are.</p>`}
      <div class="gset">${["movie", "tv", "anime", "game", "book", "manga"].map((k) => `<label>${KINDS[k].label}<input type="number" min="0" max="9999" inputmode="numeric" data-goal="${k}" value="${me().goals[k]?.year === y ? me().goals[k].n : ""}" placeholder="–"></label>`).join("")}</div></section></aside></div>`;
}
function renderNumbers() {
  const items = all(), games = items.filter((i) => hours(i)).sort((a, b) => hours(b) - hours(a)), gh = games.reduce((a, g) => a + hours(g), 0), rated = items.filter((i) => i.rating != null);
  return `<div class="stack"><div class="kpis"><div class="kpi"><div class="l">Titles</div><div class="v">${fmt(items.length)}</div><div class="c">everything in your library</div></div><div class="kpi"><div class="l">Time in games</div><div class="v">${fmt(gh)}<small>h</small></div><div class="c">${plural(games.length, "game")} with playtime</div></div>
    <div class="kpi"><div class="l">Your ratings</div><div class="v">${fmt(rated.length)}</div><div class="c">${rated.length ? `average ${fmt(rated.reduce((a, i) => a + i.rating, 0) / rated.length, 1)} of 10` : "none yet"}</div></div><div class="kpi"><div class="l">Sites connected</div><div class="v">${SITES.filter(siteOn).length}<small>of ${SITES.length}</small></div><div class="c">updated ${esc(ago(S.status?.log?.[0]?.at || Date.now()))}</div></div></div>
  <section class="card"><div class="card-head"><h2>Where your library lives</h2><span class="meta">titles per site</span></div>${ledger(items)}</section>
  ${games.length ? `<section class="card"><div class="card-head"><h2>Time played</h2><span class="meta">Steam and Riot, all time</span></div><div class="blist">${games.slice(0, 12).map((g, i) => `<div class="brow" data-id="${esc(g.id)}" role="link" tabindex="0"><span class="n">${esc(g.title)}</span><span class="t"><i class="${i ? "rest" : ""}" style="width:${(hours(g) / hours(games[0])) * 100}%"></i></span><span class="v">${fmt(hours(g), hours(g) < 10 ? 1 : 0)}<small> h</small></span></div>`).join("")}</div></section>` : ""}</div>`;
}

/* ---------------------------------------------------------------- events */
const stay = (fn) => { const y = scrollY; fn(); scrollTo(0, y); };
document.addEventListener("click", async (e) => {
  const t = e.target.closest("[data-do],[data-deck],[data-dkind],[data-mood],[data-more],[data-hpool],[data-step],[data-qout],[data-qup],[data-yt],[data-hear],[data-cal],[data-time],[data-dm],[data-unlog],[data-rate],[data-ytab],[data-act]"); if (!t) return;
  const d = t.dataset;
  try {
    if (d.do) {
      e.preventDefault();
      if (t.disabled) return; t.disabled = d.do !== "hear" && d.do !== "queue";
      if (d.do === "plan") { await take(d.key); if (S.route === "title") { S.page = null; render(); } }
      if (d.do === "seen") { if (await sawIt(d.key)) { S.page = null; render(); } else t.disabled = false; }
      if (d.do === "no") { await refuse(d.key); if (d.then === "pick") reshuffle(); if (d.then === "back") history.back(); }
      if (d.do === "queue") await enqueue(d.key);
      if (d.do === "hear") hear(d.key);
      return;
    }
    if (d.deck) return deckDo(d.deck);
    if (d.dkind) { S.dkind = d.dkind; S.view1 = ""; S.dlimit = 42; if (S.route === "deck") S.card = null; S.lang = "any"; return stay(() => render()); }
    if (d.mood) { S.mood = S.mood === d.mood ? "" : d.mood; S.view1 = ""; S.dlimit = 42; document.querySelectorAll("[data-mood]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.mood === S.mood))); return refreshDisc(); }
    if (d.more) { if (d.more === "unfinished") S.view1 = "unfinished"; else S.dkind = d.more; if (S.route === "discover") { render(); scrollTo(0, 0); } else location.hash = "discover"; return; }
    if (d.hpool) { store("hpool", "", d.hpool); return reshuffle(); }
    if (d.step) { t.disabled = true; const r = await api("step", { id: d.step }); [S.lib, S.me] = await Promise.all([api("library"), api("me")]); toast(r.finished ? "Finished. That is in your diary now." : "Counted."); return stay(() => render()); }
    if (d.qout) { const q = me().queue.find((x) => (x.id || x.card.key) === d.qout); await mine({ op: "queue", ...(q.id ? { id: q.id } : { card: q.card }), to: "out" }); return stay(() => render()); }
    if (d.qup) { const q = me().queue.find((x) => (x.id || x.card.key) === d.qup); await mine({ op: "queue", ...(q.id ? { id: q.id } : { card: q.card }), to: Number(d.n) - 1 }); return stay(() => render()); }
    if (d.yt) { t.parentElement.innerHTML = `<iframe title="Trailer" src="https://www.youtube-nocookie.com/embed/${encodeURIComponent(d.yt)}?autoplay=1&rel=0" allow="autoplay; encrypted-media; fullscreen; picture-in-picture" referrerpolicy="strict-origin-when-cross-origin"></iframe>`; return; }
    if (d.hear) return hear(d.hear, d.t, d.a, d.c);
    if (d.cal) { store("calmine", "", d.cal); return render(); }
    if (d.time) { S.time = d.time; return paintDecide(); }
    if (d.dm !== undefined) { S.dm = d.dm; return paintDecide(); }
    if (d.unlog) { await mine({ op: "unlog", id: d.unlog }); return stay(() => render()); }
    if (d.rate !== undefined) return $("#rateDlg").close(d.rate);
    if (d.ytab) { location.hash = d.ytab === "taste" ? "you" : "you/" + d.ytab; return; }
    switch (d.act) {
      case "decide": paintDecide(); return $("#decideDlg").showModal();
      case "redecide": return paintDecide();
      case "short": S.short = !S.short; t.setAttribute("aria-pressed", String(S.short)); return refreshDisc();
      case "dclear": Object.assign(S, { dkind: "all", mood: "", era: "any", lang: "any", short: false, view1: "" }); return render();
      case "redeal": S.seed = Math.random(); return refreshDisc();
      case "dmore": S.dlimit += 60; return refreshDisc();
      case "refresh-disc": await api("world/refresh", {}); toast("Bringing in new things. They appear as they arrive."); S.world.building = true; clearTimeout(loadWorld.t); loadWorld.t = setTimeout(loadWorld, 4000); return;
      case "pvtoggle": return audio?.paused ? audio.play() : audio?.pause();
      case "closeplayer": return audio?.pause();
      case "liball": closeSearch(); S.q = S.sq; if (location.hash === "#library") return render(); S.kind = "all"; location.hash = "library"; return;
    }
  } catch (err) { t.disabled = false; toast(`That did not work: ${err.message}`); }
});
document.addEventListener("click", (e) => { if (e.target.closest("#decideDlg a")) $("#decideDlg").close(); if (e.target.closest("#sPop a")) { closeSearch(); $("#q").value = ""; } else if (!e.target.closest(".search")) closeSearch(); });
document.addEventListener("change", (e) => {
  if (e.target.id === "far") { mine({ op: "pref", k: "adventure", v: Number(e.target.value) }).catch(() => {}); S.me.prefs.adventure = Number(e.target.value); refreshDisc(); }
  if (e.target.dataset.goal) mine({ op: "goal", kind: e.target.dataset.goal, n: e.target.value }).then(() => stay(() => render())).catch((x) => toast(x.message));
});
document.addEventListener("submit", (e) => { if (e.target.id !== "noteForm") return; e.preventDefault(); const n = e.target.note.value.trim(); if (n) mine({ op: "log", what: "note", note: n }).then(() => render()).catch((x) => toast(x.message)); });
document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); $(".search").classList.add("open"); $("#q").focus(); $("#q").select(); return; }
  if (e.target.closest(".search")) {
    const rows = [...document.querySelectorAll("#sPop .sr")], i = rows.indexOf(document.activeElement);
    if (e.key === "ArrowDown" && rows.length) { e.preventDefault(); rows[Math.min(rows.length - 1, i + 1)].focus(); }
    if (e.key === "ArrowUp" && rows.length) { e.preventDefault(); i <= 0 ? $("#q").focus() : rows[i - 1].focus(); }
    if (e.key === "Enter" && e.target.id === "q" && rows[0]) { e.preventDefault(); rows[0].click(); $("#q").blur(); }
    if (e.key === "Escape") { closeSearch(); $("#q").value = ""; $("#q").blur(); }
    return;
  }
  if (/INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName) || document.querySelector("dialog[open]") || e.ctrlKey || e.metaKey || e.altKey) return;
  if (S.route === "deck") { const a = { ArrowLeft: "no", ArrowRight: "yes", ArrowUp: "seen", ArrowDown: "skip" }[e.key]; if (a) { e.preventDefault(); deckDo(a); } }
});
$("#q").addEventListener("input", (e) => searchType(e.target.value));
$("#q").addEventListener("focus", (e) => { if (e.target.value.trim().length > 1) searchType(e.target.value); });
MENUS.era = (v) => { S.era = v; S.view1 = ""; refreshDisc(); };
MENUS.lang = (v) => { S.lang = v; S.view1 = ""; refreshDisc(); };
