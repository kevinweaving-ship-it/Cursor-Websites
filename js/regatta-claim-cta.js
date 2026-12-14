/* Compact claim hover on sailor names. Does not inject copy into results tables. */
(function () {
  "use strict";

  var SHOW_MS = 2800;
  var HIDE_MS = 600;
  var POP_ID = "ssa-claim-hover";
  var showTimer = 0;
  var hideTimer = 0;
  var activeLink = null;
  var pendingLink = null;
  var claimedMap = {};
  var asked = {};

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
      ".ssa-regatta-claim-cta{font-size:12px;line-height:1.3;margin:8px 0 10px;padding:6px 8px;}" +
      ".ssa-regatta-claim-cta a{font-weight:700;}" +
      "a.ssa-row-claim{display:none!important;}" +
      "#" + POP_ID + "{position:fixed;z-index:80;display:none;max-width:196px;padding:8px 10px;border:1px solid #001f3f;border-radius:8px;background:#fff;box-shadow:0 6px 16px rgba(0,31,63,.16);font:12px/1.3 -apple-system,Arial,sans-serif;color:#001f3f;pointer-events:auto;}" +
      "#" + POP_ID + ".is-open{display:block;}" +
      "#" + POP_ID + " .ssa-claim-hover-ask{margin:0 0 4px;font-weight:700;font-size:12px;}" +
      "#" + POP_ID + " .ssa-claim-hover-go{display:inline-block;font-weight:700;font-size:12px;color:#0a6cff;text-decoration:underline;min-height:32px;padding:4px 0;}";
    document.head.appendChild(s);
  }

  function claimHref(sasId, name) {
    var u = "/signup.html?signup=1&entry=regatta_cta";
    if (sasId) u += "&sas_id=" + encodeURIComponent(sasId);
    if (name) u += "&name=" + encodeURIComponent(name);
    u += "&returnTo=" + encodeURIComponent(location.pathname || "/");
    return u;
  }

  function isSailorName(el) {
    if (!el || el.nodeType !== 1 || !el.closest) return null;
    if (el.closest("#" + POP_ID)) return null;
    var a = el.closest('a[href*="/sailor/"], a[data-sas-id]');
    if (!a) return null;
    var href = String(a.getAttribute("href") || "");
    if (href.indexOf("/sailor/") === -1 && !/^\d+$/.test(String(a.getAttribute("data-sas-id") || "").trim())) return null;
    return a;
  }

  function linkMeta(a) {
    var sid = String((a && a.getAttribute("data-sas-id")) || "").trim();
    var name = String((a && a.textContent) || "").replace(/\s+/g, " ").trim();
    return { sid: /^\d+$/.test(sid) ? sid : "", name: name, el: a };
  }

  function popup() {
    var el = document.getElementById(POP_ID);
    if (el) return el;
    el = document.createElement("div");
    el.id = POP_ID;
    el.setAttribute("role", "dialog");
    el.setAttribute("aria-label", "Claim your profile");
    el.innerHTML =
      '<p class="ssa-claim-hover-ask">Is This You?</p>' +
      '<a class="ssa-claim-hover-go" href="#">Claim Your Profile</a>';
    document.body.appendChild(el);
    el.addEventListener("mouseenter", function () {
      clearTimeout(hideTimer);
    });
    el.addEventListener("mouseleave", scheduleHide);
    return el;
  }

  function placeNear(link) {
    var box = popup();
    var go = box.querySelector(".ssa-claim-hover-go");
    var meta = linkMeta(link);
    go.href = claimHref(meta.sid, meta.name);
    var r = link.getBoundingClientRect();
    var w = 196;
    var left = r.left;
    if (left + w > window.innerWidth - 8) left = Math.max(8, window.innerWidth - w - 8);
    if (left < 8) left = 8;
    var top = r.bottom + 6;
    box.style.left = left + "px";
    box.style.top = top + "px";
    box.classList.add("is-open");
    var br = box.getBoundingClientRect();
    if (br.bottom > window.innerHeight - 8) {
      box.style.top = Math.max(8, r.top - br.height - 6) + "px";
    }
  }

  function hidePopup() {
    var box = document.getElementById(POP_ID);
    if (box) box.classList.remove("is-open");
    activeLink = null;
    pendingLink = null;
  }

  function sameIdentity(a, b) {
    if (!a || !b) return false;
    var ma = linkMeta(a);
    var mb = linkMeta(b);
    if (ma.sid && mb.sid && ma.sid === mb.sid) return true;
    var ha = String(a.getAttribute("href") || "");
    var hb = String(b.getAttribute("href") || "");
    return !!(ha && hb && ha === hb);
  }

  function sailorAtPoint(x, y) {
    try {
      return isSailorName(document.elementFromPoint(x, y));
    } catch (e) {
      return null;
    }
  }

  function scheduleHide() {
    clearTimeout(hideTimer);
    hideTimer = window.setTimeout(hidePopup, HIDE_MS);
  }

  function lookupClaimed(sid, done) {
    if (!sid) {
      done(false);
      return;
    }
    if (Object.prototype.hasOwnProperty.call(claimedMap, sid)) {
      done(!!claimedMap[sid]);
      return;
    }
    if (asked[sid]) {
      done(false);
      return;
    }
    asked[sid] = 1;
    fetch("/api/sailor/claim-status?sas_ids=" + encodeURIComponent(sid), { credentials: "same-origin", cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) {
        var list = (data && data.claimed) || [];
        var i;
        for (i = 0; i < list.length; i++) {
          if (list[i] && list[i].sas_id) claimedMap[String(list[i].sas_id)] = !!(list[i].claimed || list[i].is_mine);
        }
        if (data && data.claimed === true) claimedMap[sid] = true;
        done(!!claimedMap[sid]);
      })
      .catch(function () { done(false); });
  }

  function armShow(link) {
    if (pendingLink && showTimer && sameIdentity(pendingLink, link)) {
      pendingLink = link;
      return;
    }
    clearTimeout(showTimer);
    clearTimeout(hideTimer);
    pendingLink = link;
    showTimer = window.setTimeout(function () {
      var linkNow = pendingLink || link;
      var meta = linkMeta(linkNow);
      lookupClaimed(meta.sid, function (claimed) {
        if (claimed) return;
        if (!pendingLink || !sameIdentity(pendingLink, linkNow)) return;
        activeLink = pendingLink;
        placeNear(pendingLink);
        try {
          fetch("/api/funnel-event", {
            method: "POST",
            credentials: "include",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              funnel_name: "claim_profile",
              step_key: "claim_cta_impression",
              sas_id: meta.sid,
              url_path: location.pathname || "",
              ok: true,
              meta: { entry: "regatta_hover" }
            })
          }).catch(function () {});
        } catch (e) {}
      });
    }, SHOW_MS);
  }

  function onOver(ev) {
    var a = isSailorName(ev.target);
    if (!a) return;
    var from = ev.relatedTarget;
    if (from && a.contains(from)) return;
    if (activeLink && sameIdentity(activeLink, a)) {
      activeLink = a;
      pendingLink = a;
      clearTimeout(hideTimer);
      placeNear(a);
      return;
    }
    armShow(a);
  }

  function onOut(ev) {
    var a = isSailorName(ev.target);
    if (!a) return;
    var next = ev.relatedTarget;
    if (next && a.contains(next)) return;
    if (next && next.closest && next.closest("#" + POP_ID)) {
      return;
    }
    if (!next || (next.nodeType === 1 && !document.contains(next))) {
      var still = sailorAtPoint(ev.clientX, ev.clientY);
      if (still && sameIdentity(still, a)) {
        pendingLink = still;
        if (activeLink) {
          activeLink = still;
          placeNear(still);
        }
        return;
      }
    }
    clearTimeout(showTimer);
    showTimer = 0;
    scheduleHide();
  }

  function onPointerDown(ev) {
    var a = isSailorName(ev.target);
    if (!a) return;
    if (ev.pointerType === "touch" || ev.pointerType === "pen") armShow(a);
  }

  function onPointerUp() {
    clearTimeout(showTimer);
  }

  function bindDoc(doc) {
    if (!doc || doc.__ssaClaimHoverBound) return;
    doc.__ssaClaimHoverBound = true;
    doc.addEventListener("mouseover", onOver, true);
    doc.addEventListener("mouseout", onOut, true);
    doc.addEventListener("pointerdown", onPointerDown, true);
    doc.addEventListener("pointerup", onPointerUp, true);
    doc.addEventListener("pointercancel", onPointerUp, true);
    stripRowClaims(doc);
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
    popup();
    bindDoc(document);
    document.querySelectorAll("iframe").forEach(function (frame) {
      try {
        bindDoc(frame.contentDocument);
        frame.addEventListener("load", function () {
          try { bindDoc(frame.contentDocument); } catch (e2) {}
        });
      } catch (e) {}
    });
    trackBanner();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
