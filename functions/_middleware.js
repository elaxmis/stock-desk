// HTTP Basic Auth for every route of every deployment (production and preview).
//  - laxmi (Pages secret DASHBOARD_PASSWORD): full site.
//  - guest (Pages secret GUEST_PASSWORD): only /guest/ (no holdings); everything else is 404.
// Fails closed (500) if either secret is missing.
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
function deny(status, msg, extra = {}) {
  const h = { ...SEC, "Content-Type": "text/plain; charset=utf-8", ...extra };
  if (status === 401) h["WWW-Authenticate"] = REALM;
  return new Response(msg, { status, headers: h });
}
function secure(res) {
  const out = new Response(res.body, res);
  for (const [k, v] of Object.entries(SEC)) out.headers.set(k, v);
  return out;
}

export async function onRequest(ctx) {
  const full = ctx.env.DASHBOARD_PASSWORD, guestPw = ctx.env.GUEST_PASSWORD;
  if (!full || !guestPw) return deny(500, "Locked: server not configured.");
  const auth = ctx.request.headers.get("Authorization") || "";
  if (!auth.startsWith("Basic ")) return deny(401, "Authentication required.");
  let given = "";
  try { given = atob(auth.slice(6).trim()); } catch { return deny(401, "Authentication required."); }
  // Always run both comparisons so timing does not reveal which account matched.
  const [isOwner, isGuest] = await Promise.all([safeEqual(given, `laxmi:${full}`), safeEqual(given, `guest:${guestPw}`)]);
  if (isOwner) return secure(await ctx.next());
  if (!isGuest) return deny(401, "Authentication required.");

  const url = new URL(ctx.request.url);
  let path = url.pathname;
  try { path = decodeURIComponent(path); } catch { return deny(404, "Not found."); }
  if (path.includes("..") || path.includes("\\")) return deny(404, "Not found.");
  if (path === "/" || path === "/index.html" || path === "/index") return deny(302, "", { Location: "/guest/" });
  if (path === "/guest" || path.startsWith("/guest/")) return secure(await ctx.next());
  return deny(404, "Not found.");
}
