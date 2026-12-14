/* Results tables stay clean. Do not inject claim copy onto sailor names. */
(function () {
  "use strict";

  function stripRowClaims(root) {
    var doc = root || document;
    try {
      var nodes = doc.querySelectorAll("a.ssa-row-claim");
      nodes.forEach(function (el) {
        if (el && el.parentNode) el.parentNode.removeChild(el);
      });
    } catch (e) {}
  }

  function ensureStyle() {
    if (document.getElementById("ssa-regatta-claim-style")) return;
    var s = document.createElement("style");
    s.id = "ssa-regatta-claim-style";
    s.textContent =
      ".ssa-regatta-claim-cta{font-size:13px;line-height:1.35;margin:8px 0 12px;padding:8px 10px;}" +
      ".ssa-regatta-claim-cta a{font-weight:700;}" +
      "a.ssa-row-claim{display:none!important;}";
    document.head.appendChild(s);
  }

  function trackBanner() {
    var banner = document.getElementById("ssa-regatta-claim-cta");
    if (!banner) return;
    var a = banner.querySelector("a");
    if (!a || a.getAttribute("data-tracked")) return;
    a.setAttribute("data-tracked", "1");
    try {
      fetch("/api/funnel-event", {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          funnel_name: "claim_profile",
          step_key: "claim_cta_impression",
          url_path: location.pathname || "",
          ok: true,
          meta: { entry: "regatta_cta" }
        })
      }).catch(function () {});
    } catch (e) {}
  }

  function boot() {
    ensureStyle();
    stripRowClaims(document);
    document.querySelectorAll("iframe").forEach(function (frame) {
      try {
        var doc = frame.contentDocument;
        if (doc) stripRowClaims(doc);
      } catch (e) {}
    });
    trackBanner();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
