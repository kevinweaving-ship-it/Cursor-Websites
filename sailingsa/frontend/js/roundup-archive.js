/**
 * Weekly Roundup archive — /sailing-roundup/
 * Source of truth: /sailing-roundup/feed.json (same as the landing card).
 * Real edition photos only. No placeholder copy, no broken img tags.
 */
(function (root) {
  "use strict";

  var PLACEHOLDER_HEAD = /^\s*the leader\b/i;
  var PLACEHOLDER_BODY = /\b1 entries\b|\bthe leader wins\b/i;

  function trim(s) {
    return String(s == null ? "" : s).replace(/\s+/g, " ").trim();
  }

  function isPlaceholderItem(item) {
    if (!item) return true;
    var headline = trim(item.headline || item.title || "");
    var excerpt = trim(item.excerpt || "");
    if (!headline) return true;
    if (PLACEHOLDER_HEAD.test(headline)) return true;
    if (PLACEHOLDER_BODY.test(headline + " " + excerpt)) return true;
    return false;
  }

  function realImageUrl(item) {
    var raw = trim(item && item.image);
    if (!raw) return "";
    if (/^data:/i.test(raw)) return "";
    if (/(placeholder|spacer|blank\.|1x1|pixel\.gif)/i.test(raw)) return "";
    return raw;
  }

  function issuePath(item) {
    var url = trim(item && item.url);
    if (url) {
      try {
        var u = new URL(url, "https://sailingsa.co.za");
        var p = u.pathname || "";
        if (p.indexOf("/sailing-roundup/issues/") === 0) {
          if (p.charAt(p.length - 1) !== "/") p += "/";
          return p;
        }
      } catch (_) {}
    }
    var day = trim(item && item.published_at).slice(0, 10);
    if (/^\d{4}-\d{2}-\d{2}$/.test(day)) return "/sailing-roundup/issues/" + day + "/";
    return "";
  }

  function editionNumber(total, index) {
    var n = Number(total) - Number(index);
    return n > 0 ? n : "";
  }

  function formatDateLabel(iso) {
    var s = trim(iso).slice(0, 10);
    if (!/^\d{4}-\d{2}-\d{2}$/.test(s)) return s;
    var months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
    var y = parseInt(s.slice(0, 4), 10);
    var m = parseInt(s.slice(5, 7), 10) - 1;
    var d = parseInt(s.slice(8, 10), 10);
    if (m < 0 || m > 11 || !d) return s;
    return d + " " + months[m] + " " + y;
  }

  function visibleItems(feed) {
    var list = Array.isArray(feed) ? feed : [];
    var out = [];
    var i;
    for (i = 0; i < list.length; i++) {
      if (isPlaceholderItem(list[i])) continue;
      out.push(list[i]);
    }
    return out;
  }

  function matchesQuery(item, q) {
    if (!q) return true;
    var blob = (
      trim(item.headline) +
      " " +
      trim(item.title) +
      " " +
      trim(item.excerpt) +
      " " +
      trim(item.published_at) +
      " " +
      trim(item.image_caption)
    ).toLowerCase();
    return blob.indexOf(q) !== -1;
  }

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function cardHtml(item, index, total) {
    var href = issuePath(item);
    if (!href) return "";
    var img = realImageUrl(item);
    var ed = editionNumber(total, index);
    var date = formatDateLabel(item.published_at);
    var headline = trim(item.headline || item.title);
    var excerpt = trim(item.excerpt);
    var caption = trim(item.image_caption);
    var media = "";
    if (img) {
      media =
        '<div class="roundup-archive-hero">' +
        '<img src="' +
        esc(img) +
        '" alt="' +
        esc(caption || headline) +
        '" width="1170" height="658" loading="' +
        (index === 0 ? "eager" : "lazy") +
        '" decoding="async">' +
        "</div>";
    }
    var cap = img && caption ? '<p class="roundup-archive-caption">' + esc(caption) + "</p>" : "";
    var dek = excerpt ? '<p class="roundup-archive-excerpt">' + esc(excerpt) + "</p>" : "";
    return (
      '<a class="card roundup-archive-card" href="' +
      esc(href) +
      '">' +
      '<p class="roundup-archive-kicker">Weekly Roundup' +
      (ed ? '<span class="roundup-archive-ed">Edition ' + esc(ed) + "</span>" : "") +
      (date ? '<span class="roundup-archive-date">' + esc(date) + "</span>" : "") +
      "</p>" +
      "<h2>" +
      esc(headline) +
      "</h2>" +
      media +
      cap +
      dek +
      '<span class="roundup-archive-more">Read the full roundup</span>' +
      "</a>"
    );
  }

  function render(root, feed, query) {
    var items = visibleItems(feed);
    var q = trim(query).toLowerCase();
    var html = [];
    var i;
    var shown = 0;
    for (i = 0; i < items.length; i++) {
      if (!matchesQuery(items[i], q)) continue;
      html.push(cardHtml(items[i], i, items.length));
      shown += 1;
    }
    if (!html.length) {
      root.innerHTML = '<p class="roundup-archive-empty">No editions match that search.</p>';
      return shown;
    }
    root.innerHTML = html.join("");
    root.querySelectorAll("img").forEach(function (img) {
      img.addEventListener("error", function () {
        var hero = img.closest(".roundup-archive-hero");
        if (hero) hero.remove();
      });
    });
    return shown;
  }

  function boot(doc) {
    doc = doc || (typeof document !== "undefined" ? document : null);
    if (!doc) return;
    var list = doc.getElementById("roundup-archive-list");
    var search = doc.getElementById("roundup-archive-search");
    var status = doc.getElementById("roundup-archive-status");
    if (!list) return;
    list.innerHTML = '<p class="roundup-archive-empty">Loading editions…</p>';
    fetch("/sailing-roundup/feed.json", { credentials: "same-origin", cache: "no-store", headers: { Accept: "application/json" } })
      .then(function (res) {
        if (!res.ok) throw new Error("feed " + res.status);
        return res.json();
      })
      .then(function (data) {
        var feed = Array.isArray(data) ? data : [];
        function paint() {
          var n = render(list, feed, search ? search.value : "");
          if (status) status.textContent = n + " edition" + (n === 1 ? "" : "s");
        }
        paint();
        if (search) search.addEventListener("input", paint);
      })
      .catch(function () {
        list.innerHTML = '<p class="roundup-archive-empty">Could not load Weekly Roundup editions.</p>';
      });
  }

  var api = {
    isPlaceholderItem: isPlaceholderItem,
    realImageUrl: realImageUrl,
    issuePath: issuePath,
    visibleItems: visibleItems,
    render: render,
    boot: boot,
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  } else {
    root.RoundupArchive = api;
    if (typeof document !== "undefined") {
      if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", function () { boot(document); });
      else boot(document);
    }
  }
})(typeof window !== "undefined" ? window : this);
