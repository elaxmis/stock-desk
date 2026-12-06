// Run by tests/test_middleware.py (node >= 18). Loads functions/_middleware.js and checks Basic Auth with ASCII and non-ASCII passwords.
import { readFileSync } from "node:fs";
const src = readFileSync(new URL("../functions/_middleware.js", import.meta.url), "utf8");
const { onRequest } = await import("data:text/javascript," + encodeURIComponent(src));
const env = { DASHBOARD_PASSWORD: "pässwörd-€-ok", GUEST_PASSWORD: "plain-guest" };
const b64 = (s) => Buffer.from(s, "utf8").toString("base64");
async function call(path, user, pw) {
  const headers = user ? { Authorization: "Basic " + b64(`${user}:${pw}`) } : {};
  return onRequest({ request: new Request("https://x.test" + path, { headers }), env, next: async () => new Response("SITE", { status: 200 }) });
}
const checks = [
  ["owner non-ASCII ok", (await call("/", "laxmi", env.DASHBOARD_PASSWORD)).status === 200],
  ["owner wrong pw", (await call("/", "laxmi", "passwoerd-€-ok")).status === 401],
  ["owner latin1-mangled pw rejected", (await call("/", "laxmi", "pÃ¤sswÃ¶rd-â‚¬-ok")).status === 401],
  ["guest ascii /guest/", (await call("/guest/", "guest", env.GUEST_PASSWORD)).status === 200],
  ["guest blocked elsewhere", (await call("/results.json", "guest", env.GUEST_PASSWORD)).status === 404],
  ["no auth", (await call("/", null, null)).status === 401],
];
const bad = checks.filter(([, ok]) => !ok).map(([n]) => n);
if (bad.length) { console.error("FAIL " + bad.join(", ")); process.exit(1); }
console.log("OK " + checks.length);
