// Signing in to MyAnimeList for Otium.
//
// MyAnimeList gives an app a secret that must not be shipped inside a program people install, so this small service keeps it. It does two
// things: it sends you to MyAnimeList's own page, and it swaps the answer for the permission your copy of Otium keeps on your PC.
// It has no database, writes no logs of its own, and never sees your lists or your password.
//
// begin -> MyAnimeList -> back -> your PC (a sealed box) -> token
// The box can only be opened here, and only together with a proof that never left your PC until then.
import { createCipheriv, createDecipheriv, createHash, randomBytes, timingSafeEqual } from "node:crypto";

const MAL = () => process.env.MAL_SITE || "https://myanimelist.net/v1/oauth2";
const PORTS = new Set(["8765", "8766", ...(process.env.TEST_PORT ? [process.env.TEST_PORT] : [])]);       // the app, and its copy from the Microsoft Store
const LIFE = 15 * 60 * 1000;

const key = () => {
  if ((process.env.BOX_KEY || "").length < 32) throw new Error("BOX_KEY is missing");
  return createHash("sha256").update(process.env.BOX_KEY).digest();
};
const hash = (text) => createHash("sha256").update(text).digest("base64url");

export function seal(kind, what) {
  const iv = randomBytes(12), c = createCipheriv("aes-256-gcm", key(), iv);
  c.setAAD(Buffer.from(kind));
  const body = Buffer.concat([c.update(JSON.stringify({ ...what, at: Date.now() }), "utf8"), c.final()]);
  return Buffer.concat([iv, c.getAuthTag(), body]).toString("base64url");
}
export function unseal(kind, box) {
  try {
    const all = Buffer.from(String(box || ""), "base64url"), d = createDecipheriv("aes-256-gcm", key(), all.subarray(0, 12), { authTagLength: 16 });
    d.setAAD(Buffer.from(kind));
    d.setAuthTag(all.subarray(12, 28));
    const what = JSON.parse(Buffer.concat([d.update(all.subarray(28)), d.final()]).toString("utf8"));
    return Date.now() - what.at < LIFE ? what : null;
  } catch {
    return null;
  }
}

const HEAD = { "Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff" };
const say = (status, what) => new Response(JSON.stringify(what), { status, headers: { ...HEAD, "Content-Type": "application/json" } });
const go = (url) => new Response(null, { status: 302, headers: { ...HEAD, Location: url } });
const sorry = (text) => new Response(`<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Otium</title><style>body{background:#0b0b0e;color:#fff;font:17px/1.6 "Segoe UI",system-ui,sans-serif;display:grid;place-items:center;min-height:100vh;margin:0;padding:24px;box-sizing:border-box}p{max-width:34em}</style><p>${text}</p>`, { status: 400, headers: { ...HEAD, "Content-Type": "text/html; charset=utf-8" } });
const here = (request) => `${process.env.SITE || new URL(request.url).origin}/api/mal/back`;

export function begin(request) {
  const q = new URL(request.url).searchParams, port = q.get("port"), state = q.get("state") || "", challenge = q.get("challenge") || "";
  if (!PORTS.has(port) || !/^[\w-]{20,80}$/.test(state) || !/^[\w-]{43}$/.test(challenge)) return sorry("This page only works from inside Otium. Open the app and press Connect next to MyAnimeList.");
  const verifier = randomBytes(64).toString("base64url");
  return go(`${MAL()}/authorize?` + new URLSearchParams({ response_type: "code", client_id: process.env.MAL_CLIENT_ID || "", redirect_uri: here(request), code_challenge: verifier, code_challenge_method: "plain", state: seal("begin", { port, state, challenge, verifier }) }));
}

export function back(request) {
  const q = new URL(request.url).searchParams, was = unseal("begin", q.get("state"));
  if (!was) return sorry("This sign-in took too long. Go back to Otium and press Connect again.");
  const code = q.get("code"), home = `http://127.0.0.1:${was.port}/signin/mal?`;
  return go(home + new URLSearchParams(code ? { state: was.state, box: seal("back", { code, verifier: was.verifier, challenge: was.challenge }) } : { state: was.state, error: "access_denied" }));
}

async function ask(form) {
  let r;
  try {
    r = await fetch(`${MAL()}/token`, { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" }, body: new URLSearchParams({ client_id: process.env.MAL_CLIENT_ID || "", client_secret: process.env.MAL_CLIENT_SECRET || "", ...form }), signal: AbortSignal.timeout(20000) });
  } catch {
    return say(502, { error: "MyAnimeList did not answer" });
  }
  const d = await r.json().catch(() => ({}));
  if (!r.ok || !d.access_token) return say(r.status >= 500 ? 502 : 400, { error: r.status >= 500 ? "MyAnimeList did not answer" : "MyAnimeList gave no permission" });
  return say(200, { access_token: d.access_token, refresh_token: d.refresh_token, expires_in: d.expires_in });
}
async function body(request) {
  const text = await request.text();
  try {
    return text.length < 8000 ? JSON.parse(text) || {} : {};
  } catch {
    return {};
  }
}

export async function token(request) {
  const b = await body(request), was = unseal("back", b.box), proof = String(b.proof || "");
  if (!was || !timingSafeEqual(Buffer.from(hash(proof)), Buffer.from(was.challenge))) return say(400, { error: "the sign-in did not match" });
  return ask({ grant_type: "authorization_code", code: was.code, code_verifier: was.verifier, redirect_uri: here(request) });
}

export async function renew(request) {
  const b = await body(request);
  return typeof b.refresh_token === "string" && b.refresh_token ? ask({ grant_type: "refresh_token", refresh_token: b.refresh_token }) : say(400, { error: "nothing to renew" });
}
