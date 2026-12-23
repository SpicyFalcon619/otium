// The games part of the service on this PC, with a stand-in for IGDB behind it. Used by test_igdb.py; nothing goes online.
import { createServer } from "node:http";
import { pathToFileURL } from "node:url";

const serve = (fn) => new Promise((done) => {
  const s = createServer(async (req, res) => {
    let body = "";
    for await (const x of req) body += x;
    const r = await fn(new Request(`http://${req.headers.host}${req.url}`, { method: req.method, headers: req.headers, body: ["GET", "HEAD"].includes(req.method) ? undefined : body }));
    res.writeHead(r.status, Object.fromEntries(r.headers));
    res.end(Buffer.from(await r.arrayBuffer()));
  }).listen(0, "127.0.0.1", () => done(s.address().port));
});

const game = (id, name, year, more = {}) => ({ id, name, first_release_date: Date.UTC(year, 4, 6) / 1000, game_type: 0, cover: { id: 1, image_id: `co${id}` }, genres: [{ id: 5, name: "Shooter" }], total_rating: 91.5, total_rating_count: 400, ...more });
const GAMES = [
  game(1, "Night Harbor", 2005), game(2, "Night Harbor", 2023, { game_type: 8, total_rating_count: 900 }), game(3, "Night Harbor: Season Pass", 2023, { game_type: 1 }), game(4, "Night Harbor After Dark", 2020, { themes: [{ id: 42, name: "Erotic" }] }),
  game(5, "Harbor Lights", 2026, { total_rating: undefined, total_rating_count: undefined, hypes: 700 }),
];
const BIG = { ...GAMES[1], slug: "night-harbor--1", url: "https://www.igdb.com/games/night-harbor--1", summary: "A town by the sea.", aggregated_rating: 88.4, aggregated_rating_count: 40, rating: 90, rating_count: 860,
  artworks: [{ id: 1, image_id: "ar1", width: 2560, height: 1440, artwork_type: { id: 3, name: "Key art with logo" } }, { id: 2, image_id: "ar2", width: 2000, height: 1000, artwork_type: { id: 4, name: "Key art without logo" } }, { id: 3, image_id: "ar3", width: 9000, height: 3000, alpha_channel: true }], screenshots: [{ id: 1, image_id: "sc1", width: 1920, height: 1080 }], videos: [{ id: 1, name: "Launch Trailer", video_id: "dQw4w9WgXcQ" }, { id: 2, name: "x", video_id: "\"><script>" }],
  themes: [{ id: 19, name: "Horror" }], game_modes: [{ id: 1, name: "Single player" }], player_perspectives: [{ id: 2, name: "Third person" }], platforms: [{ id: 167, name: "PlayStation 5", abbreviation: "PS5" }, { id: 6, name: "PC (Microsoft Windows)", abbreviation: "PC" }],
  involved_companies: [{ id: 1, developer: true, publisher: false, company: { id: 1, name: "Quay" } }, { id: 2, developer: false, publisher: true, company: { id: 2, name: "Pier" } }], external_games: [{ id: 1, uid: "777", external_game_source: 1 }],
  collections: [{ id: 1, games: [GAMES[1], GAMES[0], GAMES[3], { ...GAMES[0], id: 11, total_rating_count: 2 }, game(12, "Night Harbor: Gold Edition", 2006, { version_parent: 1 }), game(13, "Night Harbor: The Pier", 2024, { game_type: 2 }), game(14, "Night Harbor Demo", 2004, { cover: undefined })] }], franchises: [{ id: 1, games: [game(15, "Donkey Harbor", 1981)] }], similar_games: [GAMES[4], GAMES[0]] };

let tokens = 0, open = 0, most = 0;
const times = [], said = [];
const igdb = await serve(async (r) => {
  const at = new URL(r.url).pathname, body = await r.text();
  if (at === "/token") {
    const f = new URLSearchParams(body);
    return f.get("client_id") === "ID" && f.get("client_secret") === "SECRET" && f.get("grant_type") === "client_credentials" ? Response.json({ access_token: `T${++tokens}`, expires_in: 5000000 }) : new Response("{}", { status: 403 });
  }
  if (at === "/seen") return Response.json({ tokens, most, times, said });
  if (r.headers.get("client-id") !== "ID" || r.headers.get("authorization") !== `Bearer T${tokens}` || tokens === 1) return new Response("{}", { status: 401 });       // the first permission is one that ran out
  times.push(Date.now());
  said.push(`${at} ${body}`);
  if (times.length === 2) return new Response("{}", { status: 429 });
  open++; most = Math.max(most, open);
  await new Promise((go) => setTimeout(go, 40));
  open--;
  if (body.includes("breaks")) return new Response("[]", { status: 500 });
  if (at === "/external_games") return Response.json(body.includes('uid = "777" & external_game_source = 1') ? [{ id: 9, game: 2 }] : []);
  if (at === "/game_time_to_beats") return Response.json(body.includes("game_id = 2;") ? [{ id: 1, hastily: 36000, normally: 57600, completely: 108000, count: 25 }] : []);
  const id = /where id = (\d+);/.exec(body);
  if (id) return Response.json(id[1] === "2" ? [BIG] : GAMES.filter((g) => String(g.id) === id[1]));
  const words = (/(?:search|~ \*)\s?"([^"]*)"/.exec(body) || ["", ""])[1].toLowerCase();
  return Response.json(GAMES.filter((g) => g.name.toLowerCase().includes(words)));
});

process.env.IGDB_SITE = `http://127.0.0.1:${igdb}`;
process.env.IGDB_CLIENT_ID = "ID";
process.env.IGDB_CLIENT_SECRET = "SECRET";
const S = await import(pathToFileURL(process.argv[2]));
const door = await serve((r) => {
  const at = new URL(r.url).pathname.split("/").pop();
  if (at === "off") { process.env.IGDB_CLIENT_SECRET = ""; return new Response("ok"); }
  if (at === "on") { process.env.IGDB_CLIENT_SECRET = "SECRET"; return new Response("ok"); }
  return ["search", "one"].includes(at) ? S[at](r) : new Response("no", { status: 404 });
});
console.log(door, igdb);
