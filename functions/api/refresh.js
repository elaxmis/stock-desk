// /api/refresh: owner-only "Refresh now" for the dashboard. functions/_middleware.js runs first, so only the laxmi login
// reaches this (guest gets 404 on every path outside /guest/, no login gets 401).
//  GET  -> latest stock-desk run (or ?id=<run id>): status, conclusion, times. Never returns secrets.
//  POST -> workflow_dispatch of stock-desk.yml on main (alerts on), refused while a run is queued/running or one
//          started in the last 3 minutes. Needs Pages secret GH_DISPATCH_TOKEN (fine-grained PAT, Actions read+write
//          on elaxmis/stock-desk only); without it both answer 503 "not configured".
const API = "https://api.github.com/repos/elaxmis/stock-desk/actions";
const WF = "stock-desk.yml";
const COOLDOWN_MS = 3 * 60 * 1000;
const json = (o, status = 200) => new Response(JSON.stringify(o), { status, headers: { "Content-Type": "application/json", "Cache-Control": "no-store" } });

function gh(env, path, init = {}) {
  return fetch(API + path, { ...init, headers: { Authorization: "Bearer " + env.GH_DISPATCH_TOKEN, Accept: "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "stock-desk-refresh", ...(init.headers || {}) } });
}
const pick = (r) => r && { id: r.id, status: r.status, conclusion: r.conclusion, event: r.event, created_at: r.created_at,
  updated_at: r.updated_at, run_started_at: r.run_started_at, html_url: r.html_url };

async function latest(env) {
  const r = await gh(env, `/workflows/${WF}/runs?per_page=5`);
  if (!r.ok) throw new Error("GitHub " + r.status);
  return (await r.json()).workflow_runs || [];
}

export async function onRequest(ctx) {
  const { request: req, env } = ctx;
  if (!env.GH_DISPATCH_TOKEN) return json({ error: "not_configured", message: "Refresh button not configured yet (Pages secret GH_DISPATCH_TOKEN missing)." }, 503);
  try {
    if (req.method === "GET") {
      const id = new URL(req.url).searchParams.get("id");
      if (id) {
        if (!/^\d{1,20}$/.test(id)) return json({ error: "bad_id" }, 400);
        const r = await gh(env, `/runs/${id}`);
        if (!r.ok) return json({ error: "github", status: r.status }, 502);
        return json({ run: pick(await r.json()) });
      }
      return json({ run: pick((await latest(env))[0]) });
    }
    if (req.method !== "POST") return json({ error: "method" }, 405);
    // Same-origin only: a cross-site form must not be able to start runs with cached Basic credentials.
    const origin = req.headers.get("Origin"), site = req.headers.get("Sec-Fetch-Site");
    if ((origin && origin !== new URL(req.url).origin) || (site && site !== "same-origin") || req.headers.get("X-Refresh") !== "1")
      return json({ error: "forbidden" }, 403);
    const runs = await latest(env), now = Date.now();
    const busy = runs.find((r) => r.status !== "completed" || now - Date.parse(r.created_at) < COOLDOWN_MS);
    if (busy) return json({ error: "busy", message: busy.status !== "completed" ? "A run is already " + busy.status.replace("_", " ") + "." : "A run started less than 3 minutes ago.", run: pick(busy) }, 409);
    const send = (extra) => gh(env, `/workflows/${WF}/dispatches`, { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ref: "main", inputs: { alerts: "true" }, ...extra }) });
    let d = await send({ return_run_details: true });
    if (d.status === 422) d = await send({});   // older API without run details
    if (!d.ok && d.status !== 204) return json({ error: "github", status: d.status, message: "GitHub refused the run (" + d.status + ")." }, 502);
    let id = null;
    try { id = (await d.json()).workflow_run_id || null; } catch { /* 204: no body */ }
    return json({ started: true, id, at: new Date(now).toISOString() }, 202);
  } catch (e) {
    return json({ error: "github", message: String(e.message || e) }, 502);
  }
}
