// The sign-in service on this PC, with a stand-in for MyAnimeList behind it. Used by test_door.py; nothing goes online.
import { createServer } from "node:http";
import { pathToFileURL } from "node:url";

const [, , file] = process.argv;
const serve = (fn) => new Promise((done) => {
  const s = createServer(async (req, res) => {
    let body = "";
    for await (const x of req) body += x;
    const r = await fn(new Request(`http://${req.headers.host}${req.url}`, { method: req.method, headers: req.headers, body: ["GET", "HEAD"].includes(req.method) ? undefined : body }));
    res.writeHead(r.status, Object.fromEntries(r.headers));
    res.end(Buffer.from(await r.arrayBuffer()));
  }).listen(0, "127.0.0.1", () => done(s.address().port));
});

// MyAnimeList: says yes at once, and gives a permission only for the code it handed out, with the same check as the real one
let given = null, renewed = 0;
const mal = await serve(async (r) => {
  const u = new URL(r.url);
  if (u.pathname === "/authorize") {
    const q = u.searchParams, to = new URL(q.get("redirect_uri"));
    if (q.get("client_id") !== "ID" || q.get("response_type") !== "code") return new Response("bad", { status: 400 });
    given = { verifier: q.get("code_challenge"), back: q.get("redirect_uri") };
    to.search = new URLSearchParams(r.headers.get("x-no") ? { error: "access_denied", state: q.get("state") } : { code: "CODE", state: q.get("state") });
    return new Response(null, { status: 302, headers: { Location: String(to) } });
  }
  const f = new URLSearchParams(await r.text());
  const good = f.get("client_id") === "ID" && f.get("client_secret") === "SECRET" && (f.get("grant_type") === "refresh_token" ? f.get("refresh_token") === "R1" : f.get("code") === "CODE" && f.get("code_verifier") === given?.verifier && f.get("redirect_uri") === given?.back);
  return Response.json(good ? { access_token: `A${++renewed}`, refresh_token: "R1", expires_in: 3600 } : { error: "invalid_grant" }, { status: good ? 200 : 400 });
});

process.env.MAL_SITE = `http://127.0.0.1:${mal}`;
process.env.MAL_CLIENT_ID = "ID";
process.env.MAL_CLIENT_SECRET = "SECRET";
process.env.BOX_KEY = "only for this test, long enough to be one";
const S = await import(pathToFileURL(file));
const door = await serve((r) => {
  const at = new URL(r.url).pathname.split("/").pop();
  return S[at] ? S[at](r) : new Response("no", { status: 404 });
});
console.log(door);
