// What IGDB knows about a game, for Otium.
//
// IGDB is free, but whoever asks needs a secret that must not be shipped inside a program people install, and all copies of Otium together
// may ask four times a second. So this small service keeps the secret, asks one thing at a time, and lets Vercel remember every answer:
// the second person who opens a game does not reach IGDB at all. IGDB's own rules want it that way ("we prefer if you store and serve the data").
// It only answers two questions, "which games are called this" and "what is this game". It keeps no record of who asked.
const API = () => process.env.IGDB_SITE || "https://api.igdb.com/v4";
const ID = () => process.env.IGDB_SITE ? `${process.env.IGDB_SITE}/token` : "https://id.twitch.tv/oauth2/token";
const GAP = 260;                                                    // four a second, and a little air
const DAY = 86400;

const say = (status, what, keep = 0) => new Response(JSON.stringify(what), { status, headers: { "Content-Type": "application/json", "X-Content-Type-Options": "nosniff", "Cache-Control": keep ? `public, max-age=0, s-maxage=${keep}, stale-while-revalidate=${30 * DAY}` : "no-store" } });

let pass = null, passing = null, last = Promise.resolve();
async function token(refused) {                                     // one that was refused is replaced once, however many were asking with it
  if (pass && pass.token !== refused && Date.now() < pass.until) return pass.token;
  passing ||= (async () => {
    const r = await fetch(ID(), { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" }, body: new URLSearchParams({ client_id: process.env.IGDB_CLIENT_ID, client_secret: process.env.IGDB_CLIENT_SECRET, grant_type: "client_credentials" }), signal: AbortSignal.timeout(10000) });
    const d = await r.json().catch(() => ({}));
    if (!r.ok || !d.access_token) throw new Error("Twitch gave no permission");
    pass = { token: d.access_token, until: Date.now() + Math.max(60, (d.expires_in || 0) - 3600) * 1000 };
    return pass.token;
  })().finally(() => { passing = null; });
  return passing;
}
const turn = () => { const mine = last; last = mine.then(() => new Promise((go) => setTimeout(go, GAP))); return mine; };

async function ask(what, query, tries = 3) {
  let refused = null;
  for (let n = 0; n < tries; n++) {
    const t = await token(refused);
    await turn();
    const r = await fetch(`${API()}/${what}`, { method: "POST", headers: { "Client-ID": process.env.IGDB_CLIENT_ID, Authorization: `Bearer ${t}`, Accept: "application/json" }, body: query, signal: AbortSignal.timeout(12000) });
    if (r.ok) return await r.json();
    if (r.status === 401) refused = t;                             // the permission ran out before its time
    else if (r.status === 429) await new Promise((go) => setTimeout(go, 700 * (n + 1)));
    else throw new Error(`IGDB answered ${r.status}`);
  }
  throw new Error("IGDB is busy");
}

const FEW = "name,first_release_date,cover.image_id,total_rating,total_rating_count,game_type,version_parent,themes,hypes,genres.name";
const LINE = ["name", "first_release_date", "cover.image_id", "total_rating", "total_rating_count", "hypes", "game_type", "version_parent", "themes", "genres.name"];
const under = (what) => LINE.map((f) => `${what}.${f}`).join(",");
const ALL = [FEW, "slug,url,summary,aggregated_rating,aggregated_rating_count,rating,rating_count,artworks.image_id,artworks.width,artworks.height,artworks.alpha_channel,artworks.artwork_type.name,screenshots.image_id,screenshots.width,screenshots.height,videos.name,videos.video_id",
  "themes.name,game_modes.name,player_perspectives.name,platforms.name,platforms.abbreviation,game_engines.name,involved_companies.developer,involved_companies.publisher,involved_companies.company.name",
  "external_games.uid,external_games.external_game_source,release_dates.human,release_dates.date", under("franchises.games"), under("collections.games"), under("similar_games")].join(",").replace("version_parent,themes,", "version_parent,");

const GAME = new Set([0, 4, 8, 9, 10, 11]);                         // no add-ons, bundles, mods, seasons or updates
const LINES = new Set([...GAME, 2]);                                 // the row of a series may also show its big expansions
const REAL = `version_parent = null & game_type = (${[...GAME].join(",")})`;
const clean = (g) => g && g.name && !(g.themes || []).some((t) => (t?.id ?? t) === 42);       // 42: erotic
const year = (g) => (g.first_release_date ? new Date(g.first_release_date * 1000).getUTCFullYear() : null);
const small = (g) => ({ id: g.id, name: g.name, year: year(g), date: g.first_release_date || null, cover: g.cover?.image_id || null, score: g.total_rating || null, votes: g.total_rating_count || 0, hypes: g.hypes || 0, genres: (g.genres || []).map((x) => x.name).filter(Boolean) });
const names = (list) => (list || []).map((x) => x?.name).filter(Boolean);
const quoted = (text) => `"${text.replace(/["\\;]/g, " ").replace(/\s+/g, " ").trim()}"`;
const bare = (text) => (text || "").normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();

// The games of a series in the order they came out: no special editions, and of a long series the ones people know. The same name
// twice is the same game on another machine, unless years lie between them: then it is the original and its remake.
function line(g) {
  const known = (x) => (x.total_rating_count || 0) + (x.hypes || 0), same = (a, b) => bare(a.name) === bare(b.name) && (!year(a) || !year(b) || Math.abs(year(a) - year(b)) < 4);
  const own = (g.collections || []).flatMap((c) => c.games || []), rows = own.length > 1 ? own : (g.franchises || []).flatMap((c) => c.games || []), kept = [];
  for (const x of [...rows].sort((a, b) => known(b) - known(a))) {
    if (clean(x) && x.id !== g.id && !x.version_parent && x.cover && LINES.has(x.game_type ?? 0) && ![g, ...kept].some((k) => same(k, x))) kept.push(x);
  }
  return kept.slice(0, 24).sort((a, b) => (a.first_release_date || 9e12) - (b.first_release_date || 9e12)).map(small);
}

function whole(g, time) {
  const series = line(g), seen = new Set([g.id, ...series.map((x) => x.id)]), row = (list) => (list || []).filter((x) => clean(x) && !seen.has(x.id) && seen.add(x.id)).map(small);
  const pics = (list) => (list || []).filter((p) => p.image_id && !p.alpha_channel).map((p) => ({ id: p.image_id, w: p.width || 0, h: p.height || 0, ...(p.artwork_type?.name ? { is: p.artwork_type.name } : {}) }));
  const by = (role) => [...new Set((g.involved_companies || []).filter((c) => c[role]).map((c) => c.company?.name).filter(Boolean))];
  return {
    ...small(g), slug: g.slug, url: g.url, summary: g.summary || "", critics: g.aggregated_rating ? { score: g.aggregated_rating, count: g.aggregated_rating_count || 0 } : null, players: g.rating ? { score: g.rating, count: g.rating_count || 0 } : null,
    art: pics(g.artworks).slice(0, 12), shots: pics(g.screenshots).slice(0, 24), videos: (g.videos || []).filter((v) => /^[\w-]{11}$/.test(v.video_id || "")).map((v) => ({ name: v.name || "Trailer", id: v.video_id })).slice(0, 12),
    themes: names(g.themes), modes: names(g.game_modes), views: names(g.player_perspectives), platforms: (g.platforms || []).map((p) => p.abbreviation || p.name).filter(Boolean), engines: names(g.game_engines), made: by("developer"), published: by("publisher"),
    steam: (g.external_games || []).find((x) => x.external_game_source === 1 && /^\d+$/.test(x.uid || ""))?.uid || null, time: time ? { story: time.hastily || 0, normal: time.normally || 0, full: time.completely || 0, count: time.count || 0 } : null, series, similar: row(g.similar_games).slice(0, 14),
  };
}

const guarded = (fn) => async (request) => {
  if (!process.env.IGDB_CLIENT_ID || !process.env.IGDB_CLIENT_SECRET) return say(503, { error: "not set up yet" });
  try {
    return await fn(new URL(request.url).searchParams);
  } catch {
    return say(502, { error: "IGDB did not answer" });
  }
};

export const search = guarded(async (q) => {
  const text = (q.get("q") || "").trim();
  if (text.length < 2 || text.length > 80) return say(400, { error: "a name, please" });
  // What is nearest to the words, which also knows short names such as "gta", and the best known ones that have the words in their name.
  const [near, known] = await Promise.all([ask("games", `search ${quoted(text)}; fields ${FEW}; where ${REAL}; limit 50;`), ask("games", `fields ${FEW}; where name ~ *${quoted(text)}* & ${REAL} & total_rating_count > 0; sort total_rating_count desc; limit 20;`).catch(() => [])]);
  const seen = new Set(), rows = [...near.slice(0, 14), ...known, ...near.slice(14)].filter((g) => clean(g) && g.cover && GAME.has(g.game_type ?? 0) && !seen.has(g.id) && seen.add(g.id));
  return say(200, { games: rows.map(small).slice(0, 40) }, DAY);
});

async function find(q) {
  const id = q.get("id"), steam = q.get("steam"), name = (q.get("name") || "").trim(), when = Number(q.get("year")) || 0;
  if (id) return Number(id);
  if (steam) return (await ask("external_games", `fields game; where uid = "${steam}" & external_game_source = 1; limit 1;`))[0]?.game;
  const rows = (await ask("games", `search ${quoted(name)}; fields ${FEW}; where ${REAL}; limit 50;`)).filter((g) => clean(g) && GAME.has(g.game_type ?? 0) && bare(g.name) === bare(name) && (!when || !year(g) || Math.abs(year(g) - when) <= 1));
  return rows.sort((a, b) => (year(b) === when) - (year(a) === when) || (b.total_rating_count || 0) - (a.total_rating_count || 0))[0]?.id;
}

export const one = guarded(async (q) => {
  const given = ["id", "steam"].filter((k) => q.has(k)), name = (q.get("name") || "").trim();
  if (given.some((k) => !/^\d{1,10}$/.test(q.get(k))) || (!given.length && (!name || name.length > 120)) || !/^\d{0,4}$/.test(q.get("year") || "")) return say(400, { error: "which game?" });
  const id = await find(q);
  const [rows, time] = id ? await Promise.all([ask("games", `fields ${ALL}; where id = ${id};`), ask("game_time_to_beats", `fields hastily,normally,completely,count; where game_id = ${id}; limit 1;`).catch(() => [])]) : [[], []];
  return clean(rows[0]) ? say(200, whole(rows[0], time[0]), 7 * DAY) : say(404, { error: "IGDB does not have it" }, DAY);
});
