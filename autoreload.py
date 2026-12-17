"""Auto-reload for an open dashboard tab (owner and guest page).

Each s3_dashboard.py run stamps the page with a build id and writes the same id to version.json beside it
(dashboard/version.json for the owner page, dashboard/guest/version.json for the guest page). The script below checks
that file every few minutes and whenever the tab becomes visible again, and reloads the page once a newer deploy is live.
Before this, a tab left open (e.g. on the phone) kept showing the old run until it was reloaded by hand, so a scheduled
refresh that did deploy looked like it "did not happen". It also re-checks the "Run missed" banner while the tab stays open.
"""
import json
from datetime import datetime, timezone

CHECK_MS = 5 * 60 * 1000   # poll interval while the tab is visible
MIN_GAP_MS = 60 * 1000     # focus/visibility checks at most once a minute

def build_id(now=None):
    return (now or datetime.now(timezone.utc)).strftime('%Y-%m-%dT%H:%M:%SZ')

def version_json(build):
    return json.dumps({'built': build})

def script(build, url):
    """<script> that reloads the page when url (version.json) reports a build other than this page's.
    Skips while the tab is hidden or the Refresh button is busy (that flow reloads by itself)."""
    js = ("<script>(function(){var B=%s,U=%s,busy=false,last=0;"
          "function chk(force){var now=Date.now();if(busy||document.hidden||(!force&&now-last<%d))return;"
          "var rf=document.getElementById('rf');if(rf&&rf.disabled)return;busy=true;last=now;"
          "fetch(U+'?t='+now,{cache:'no-store',credentials:'same-origin'})"
          ".then(function(r){return r.ok?r.json():null})"
          ".then(function(j){busy=false;if(j&&j.built&&j.built!==B)location.reload()})"
          "['catch'](function(){busy=false})}"
          "setInterval(function(){chk(true)},%d);"
          "document.addEventListener('visibilitychange',function(){if(!document.hidden)chk(false)});"
          "window.addEventListener('focus',function(){chk(false)})})();</script>")
    return js % (json.dumps(build), json.dumps(url), MIN_GAP_MS, CHECK_MS)
