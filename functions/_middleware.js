// HTTP Basic Auth for every route of every deployment (production and preview).
// Password comes from the Pages secret DASHBOARD_PASSWORD; fails closed if it is missing.
const USER = "laxmi";
const REALM = 'Basic realm="Stock desk", charset="UTF-8"';
const SEC = { "Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer" };

async function digest(s) {
  return new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s)));
}
async function safeEqual(a, b) {
  const [x, y] = await Promise.all([digest(a), digest(b)]); // equal-length digests
  if (crypto.subtle.timingSafeEqual) return crypto.subtle.timingSafeEqual(x, y);
  let d = 0; for (let i = 0; i < x.length; i++) d |= x[i] ^ y[i]; return d === 0;
}
function deny(status, msg) {
  const h = { ...SEC, "Content-Type": "text/plain; charset=utf-8" };
  if (status === 401) h["WWW-Authenticate"] = REALM;
  return new Response(msg, { status, headers: h });
}

export async function onRequest(ctx) {
  const pw = ctx.env.DASHBOARD_PASSWORD;
  if (!pw) return deny(500, "Locked: server not configured.");
  const auth = ctx.request.headers.get("Authorization") || "";
  if (!auth.startsWith("Basic ")) return deny(401, "Authentication required.");
  let given = "";
  try { given = atob(auth.slice(6).trim()); } catch { return deny(401, "Authentication required."); }
  const ok = await safeEqual(given, `${USER}:${pw}`);
  if (!ok) return deny(401, "Authentication required.");
  const res = await ctx.next();
  const out = new Response(res.body, res);
  for (const [k, v] of Object.entries(SEC)) out.headers.set(k, v);
  return out;
}
