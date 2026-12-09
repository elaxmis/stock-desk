// Run by tests/test_refresh.py. Checks functions/api/refresh.js (with the auth middleware in front) using a fake GitHub.
import { readFileSync } from "node:fs";
const load = async (f) => import("data:text/javascript," + encodeURIComponent(readFileSync(new URL("../functions/" + f, import.meta.url), "utf8")));
const mw = (await load("_middleware.js")).onRequest, api = (await load("api/refresh.js")).onRequest;
const b64 = (s) => Buffer.from(s, "utf8").toString("base64");
let runs = [], dispatched = 0;
globalThis.fetch = async (url, init = {}) => {
  if (url.endsWith("/dispatches")) { dispatched++; return new Response(JSON.stringify({ workflow_run_id: 42 }), { status: 200 }); }
  if (url.includes("/runs/42")) return new Response(JSON.stringify({ id: 42, status: "queued", created_at: new Date().toISOString() }));
  return new Response(JSON.stringify({ workflow_runs: runs }));
};
async function call(env, method, user, pw, headers = {}, path = "/api/refresh") {
  const h = { ...headers, ...(user ? { Authorization: "Basic " + b64(`${user}:${pw}`) } : {}) };
  const request = new Request("https://x.test" + path, { method, headers: h });
  return mw({ request, env, next: () => api({ request, env }) });
}
const base = { DASHBOARD_PASSWORD: "o" }, env = { ...base, GH_DISPATCH_TOKEN: "t" };
const own = { "X-Refresh": "1", Origin: "https://x.test", "Sec-Fetch-Site": "same-origin" };
const old = new Date(Date.now() - 3600e3).toISOString();
const checks = [];
checks.push(["old guest login 401", (await call(env, "POST", "guest", "g", own)).status === 401 && dispatched === 0]);
checks.push(["no login 401", (await call(env, "POST", null, null, own)).status === 401 && dispatched === 0]);
checks.push(["no login GET 401", (await call(env, "GET", null, null)).status === 401]);
checks.push(["not configured 503", (await call(base, "GET", "laxmi", "o")).status === 503]);
checks.push(["cross-site 403", (await call(env, "POST", "laxmi", "o", { ...own, Origin: "https://evil.test" })).status === 403]);
checks.push(["no header 403", (await call(env, "POST", "laxmi", "o", { Origin: "https://x.test" })).status === 403]);
runs = [{ id: 1, status: "in_progress", created_at: old }];
checks.push(["busy 409", (await call(env, "POST", "laxmi", "o", own)).status === 409 && dispatched === 0]);
runs = [{ id: 2, status: "completed", conclusion: "success", created_at: new Date(Date.now() - 60e3).toISOString() }];
checks.push(["cooldown 409", (await call(env, "POST", "laxmi", "o", own)).status === 409 && dispatched === 0]);
runs = [{ id: 3, status: "completed", conclusion: "success", created_at: old }];
const r = await call(env, "POST", "laxmi", "o", own), j = await r.json();
checks.push(["dispatch 202", r.status === 202 && j.id === 42 && dispatched === 1]);
const g = await (await call(env, "GET", "laxmi", "o", {}, "/api/refresh?id=42")).json();
checks.push(["status by id", g.run.id === 42 && !JSON.stringify(g).includes('"t"')]);
checks.push(["bad id 400", (await call(env, "GET", "laxmi", "o", {}, "/api/refresh?id=1;x")).status === 400]);
const bad = checks.filter(([, ok]) => !ok).map(([n]) => n);
if (bad.length) { console.error("FAIL " + bad.join(", ")); process.exit(1); }
console.log("OK " + checks.length);
