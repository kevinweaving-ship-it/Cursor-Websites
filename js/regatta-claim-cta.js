/* Additive claim prompt on public /regatta pages. Does not change table layout. */
(function () {
  "use strict";
  function track(entry, sasId) {
    try {
      fetch("/api/funnel-event", {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          funnel_name: "claim_profile",
          step_key: "claim_cta_impression",
          sas_id: /^\d+$/.test(String(sasId || "")) ? String(sasId) : "",
          stable_entity_id: String(sasId || ""),
          url_path: (location.pathname || ""),
          ok: true,
          meta: { entry: entry || "regatta_cta" }
        })
      }).catch(function () {});
    } catch (e) {}
  }

  function ensureStyle() {
    if (document.getElementById("ssa-regatta-claim-style")) return;
    var s = document.createElement("style");
    s.id = "ssa-regatta-claim-style";
    s.textContent =
      ".ssa-regatta-claim-cta{font-size:13px;line-height:1.35;margin:8px 0 12px;padding:8px 10px;}" +
      ".ssa-regatta-claim-cta a{font-weight:700;}" +
      "a.ssa-row-claim{display:inline;margin-left:6px;font-size:11px;font-weight:700;text-decoration:underline;white-space:nowrap;}";
    document.head.appendChild(s);
  }

  function claimHref(sasId, name) {
    var u = "/signup.html?signup=1&entry=regatta_cta";
    if (sasId) u += "&sas_id=" + encodeURIComponent(sasId);
    if (name) u += "&name=" + encodeURIComponent(name);
    u += "&returnTo=" + encodeURIComponent(location.pathname || "/");
    return u;
  }

  function collectLinks(root) {
    var out = [];
    var nodes = (root || document).querySelectorAll("a[data-sas-id], a[href^='/sailor/']");
    nodes.forEach(function (a) {
      var sid = (a.getAttribute("data-sas-id") || "").trim();
      if (!/^\d+$/.test(sid)) return;
      if (a.parentNode && a.parentNode.querySelector("a.ssa-row-claim")) return;
      out.push(a);
    });
    return out;
  }

  function addClaims(links, claimedMap) {
    links.forEach(function (a) {
      var sid = (a.getAttribute("data-sas-id") || "").trim();
      if (!sid || claimedMap[sid]) return;
      if (a.parentNode && a.parentNode.querySelector("a.ssa-row-claim[data-sas-id='" + sid + "']")) return;
      var name = (a.textContent || "").replace(/\s+/g, " ").trim();
      var c = document.createElement("a");
      c.className = "ssa-row-claim";
      c.setAttribute("data-sas-id", sid);
      c.href = claimHref(sid, name);
      c.textContent = "Is this you? Claim";
      c.addEventListener("click", function () {
        try {
          fetch("/api/funnel-event", {
            method: "POST",
            credentials: "include",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              funnel_name: "claim_profile",
              step_key: "claim_cta_click",
              sas_id: sid,
              stable_entity_id: sid,
              url_path: location.pathname || "",
              ok: true,
              meta: { entry: "regatta_cta" }
            })
          }).catch(function () {});
        } catch (e) {}
      });
      a.insertAdjacentElement("afterend", c);
    });
  }

  function run(root) {
    ensureStyle();
    var banner = document.getElementById("ssa-regatta-claim-cta");
    if (banner) {
      var a = banner.querySelector("a");
      if (a && !a.getAttribute("data-tracked")) {
        a.setAttribute("data-tracked", "1");
        track("regatta_cta", "");
        a.addEventListener("click", function () {
          try {
            fetch("/api/funnel-event", {
              method: "POST",
              credentials: "include",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                funnel_name: "claim_profile",
                step_key: "claim_cta_click",
                url_path: location.pathname || "",
                ok: true,
                meta: { entry: "regatta_cta" }
              })
            }).catch(function () {});
          } catch (e2) {}
        });
      }
    }
    var links = collectLinks(root);
    if (!links.length) return;
    var ids = [];
    links.forEach(function (a) {
      var sid = a.getAttribute("data-sas-id");
      if (ids.indexOf(sid) < 0) ids.push(sid);
    });
    fetch("/api/sailor/claim-status?sas_ids=" + encodeURIComponent(ids.join(",")))
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) {
        var claimed = {};
        var list = (data && data.claimed) || [];
        if (Array.isArray(list)) {
          list.forEach(function (row) {
            if (row && row.sas_id) claimed[String(row.sas_id)] = !!(row.claimed || row.is_mine);
          });
        }
        addClaims(links, claimed);
      })
      .catch(function () {});
  }

  function boot() {
    run(document);
    document.querySelectorAll("iframe").forEach(function (frame) {
      try {
        var doc = frame.contentDocument;
        if (!doc) {
          frame.addEventListener("load", function () {
            try { run(frame.contentDocument); } catch (e) {}
          });
          return;
        }
        run(doc);
      } catch (e) {}
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
