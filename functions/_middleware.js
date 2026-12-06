// HTTP Basic Auth for every route of every deployment (production and preview).
//  - laxmi (Pages secret DASHBOARD_PASSWORD): full site.
//  - guest (Pages secret GUEST_PASSWORD): only /guest/ (no holdings); everything else is 404.
// Fails closed (500) if either secret is missing.
//  - /logout: always 401 with a static "logged out" page, before any credential check. It never calls ctx.next(),
//    reads no secret and serves no site content, so it cannot bypass auth or leak anything. The 401 for the same realm
//    makes the browser drop the cached Basic credentials (cancel the prompt, if one appears, to see the page).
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
const LOGGED_OUT = `<!doctype html><html lang=en><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Logged out</title>
<style>body{font:16px -apple-system,system-ui,sans-serif;max-width:480px;margin:40px auto;padding:0 16px;color:#222}a{display:inline-block;margin-top:12px;padding:8px 14px;border:1px solid #ccc;border-radius:8px;text-decoration:none;color:#222;font-weight:600}</style></head>
<body><h1 style="font-size:20px">You are logged out of the stock desk</h1><p>Your saved login for this site was cleared. If your browser still logs you straight back in, close the tab or the browser and open it again.</p><a href="/" id=li>Log in again</a>
<script>document.getElementById('li').href='/?login='+Date.now()</script></body></html>`;
function loggedOut() {
  return new Response(LOGGED_OUT, { status: 401, headers: { ...SEC, "Content-Type": "text/html; charset=utf-8", "WWW-Authenticate": REALM, "Clear-Site-Data": '"cache"' } });
}
function secure(res) {
  const out = new Response(res.body, res);
  for (const [k, v] of Object.entries(SEC)) out.headers.set(k, v);
  return out;
}

export async function onRequest(ctx) {
  const p = new URL(ctx.request.url).pathname;
  if (p === "/logout" || p === "/logout/") return loggedOut();
  const full = ctx.env.DASHBOARD_PASSWORD, guestPw = ctx.env.GUEST_PASSWORD;
  if (!full || !guestPw) return deny(500, "Locked: server not configured.");
  const auth = ctx.request.headers.get("Authorization") || "";
  if (!auth.startsWith("Basic ")) return deny(401, "Authentication required.");
  let given = "";
  // Basic credentials are base64 of UTF-8 bytes: decode the bytes as UTF-8 so non-ASCII passwords compare correctly.
  try { given = new TextDecoder().decode(Uint8Array.from(atob(auth.slice(6).trim()), (c) => c.charCodeAt(0))); }
  catch { return deny(401, "Authentication required."); }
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
