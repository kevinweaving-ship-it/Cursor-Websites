/**
 * Upcoming landing cards: show real class entry lists (including unraced boats).
 * Reuses All Regattas chip classes. Does not invent logos.
 */
(function (global) {
  "use strict";
  if (global.__ssaLandingEventEntries) return;
  global.__ssaLandingEventEntries = true;

  var LOGO = {
    "ilca 4": "/artwork/Class Logo/ILCA-4.7-Class-Logo.png",
    "ilca 4.7": "/artwork/Class Logo/ILCA-4.7-Class-Logo.png",
    "ilca 6": "/artwork/Class Logo/ILCA-6-Class-Logo.png",
    "ilca 7": "/artwork/Class Logo/ILCA-7-Class-Logo.png",
    "optimist a": "/artwork/Class Logo/Optimist-A-Class-Logo.png",
    "optimist b": "/artwork/Class Logo/Optimist-B-Class-Logo.png",
    "optimist c": "/artwork/Class Logo/Optimist-C-Class-Logo.png",
    "optimist": "/artwork/Class Logo/Optimist-Class-Logo.png",
    "dabchick": "/artwork/Class Logo/Dabchick-Class-Logo.png",
    "mirror": "/artwork/Class Logo/Mirror-Class-Logo.png",
    "420": "/artwork/Class Logo/420-Class-Logo.png",
    "sonnet": "/artwork/Class Logo/Sonnet-Class-Logo.png",
    "29er": "/artwork/Class Logo/29er-Class-Logo.png",
    "hobie 14": "/artwork/Class Logo/Hobie-14-Class-Logo.png",
    "hobie 16": "/artwork/Class Logo/Hobie-16-Class-Logo.png",
  };

  function qsa(root, sel) {
    return Array.prototype.slice.call((root || document).querySelectorAll(sel));
  }

  function classLogo(name) {
    var key = String(name || "")
      .trim()
      .toLowerCase()
      .replace(/\s+fleet$/i, "")
      .replace(/\s+class$/i, "")
      .trim();
    return LOGO[key] || "";
  }

  function cardRegattaId(card) {
    var links = qsa(card, 'a[href*="/regatta/"]');
    var i;
    for (i = 0; i < links.length; i++) {
      var href = links[i].getAttribute("href") || "";
      var m = href.match(/\/regatta\/([^/?#]+)/);
      if (m) {
        try {
          return decodeURIComponent(m[1]);
        } catch (_) {
          return m[1];
        }
      }
    }
    return "";
  }

  function parseClasses(data) {
    var out = [];
    if (!data || typeof data !== "object") return out;
    Object.keys(data).forEach(function (k) {
      var row = data[k];
      if (!row) return;
      var name = String(row.name || k || "").trim();
      var n = Number(row.entries);
      if (!name || !n) return;
      out.push({
        name: name,
        entries: n,
        logo: classLogo(name),
        windsail: String(row.windsail_url || "").trim(),
      });
    });
    out.sort(function (a, b) {
      return a.name.localeCompare(b.name);
    });
    return out;
  }

  function setEntriesPill(card, total) {
    var pills = qsa(card, ".sa-home-regatta-meta-pill");
    var i;
    var j;
    for (i = 0; i < pills.length; i++) {
      if (String(pills[i].className || "").indexOf("sa-home-regatta-days-pill") !== -1) continue;
      var text = String(pills[i].textContent || "").replace(/\s+/g, " ").trim();
      if (!/entries/i.test(text)) continue;
      var nodes = pills[i].childNodes;
      var label = Number(total).toLocaleString() + " Entries";
      var wrote = false;
      for (j = nodes.length - 1; j >= 0; j--) {
        if (nodes[j].nodeType === 3) {
          nodes[j].textContent = label;
          wrote = true;
          break;
        }
      }
      if (!wrote) pills[i].appendChild(document.createTextNode(label));
      return;
    }
  }

  function paintChips(card, rid, classes) {
    if (!classes.length) return;
    var wrap = card.querySelector(".sa-home-regatta-children");
    if (!wrap) {
      wrap = document.createElement("div");
      wrap.className = "sa-home-regatta-children";
      card.appendChild(wrap);
    }
    wrap.setAttribute("data-ssa-entry-chips", "1");
    wrap.innerHTML = "";
    var head = document.createElement("div");
    head.className = "sa-home-regatta-children-head";
    var chips = document.createElement("div");
    chips.className = "sa-home-regatta-children-chips";
    classes.forEach(function (c) {
      var a = document.createElement("a");
      a.className = "sa-home-regatta-children-chip" + (c.logo ? " has-logo" : " no-logo");
      a.href = "/regatta/" + encodeURIComponent(rid);
      a.title = c.name + " (" + c.entries + ")" + (c.windsail ? " · Windsail" : "");
      a.setAttribute("aria-label", c.name + " (" + c.entries + " entries)");
      if (c.windsail) a.setAttribute("data-windsail-url", c.windsail);
      if (c.logo) {
        var img = document.createElement("img");
        img.className = "sa-home-regatta-chip-logo";
        img.src = c.logo;
        img.alt = c.name;
        img.loading = "lazy";
        img.decoding = "async";
        a.appendChild(img);
      } else {
        var t = document.createElement("span");
        t.className = "sa-home-regatta-chip-text";
        t.textContent = c.name;
        a.appendChild(t);
      }
      var n = document.createElement("span");
      n.className = "sa-home-regatta-chip-n";
      n.textContent = "(" + Number(c.entries).toLocaleString() + ")";
      a.appendChild(n);
      chips.appendChild(a);
    });
    head.appendChild(chips);
    wrap.appendChild(head);
  }

  function hydrateCard(card) {
    var rid = cardRegattaId(card);
    if (!rid) return;
    fetch("/api/regatta/" + encodeURIComponent(rid) + "/class-entries", {
      credentials: "same-origin",
      cache: "no-store",
      headers: { Accept: "application/json" },
    })
      .then(function (r) {
        return r.ok ? r.json() : {};
      })
      .then(function (data) {
        var classes = parseClasses(data);
        if (!classes.length) return;
        var total = classes.reduce(function (s, c) {
          return s + c.entries;
        }, 0);
        setEntriesPill(card, total);
        paintChips(card, rid, classes);
      })
      .catch(function () {});
  }

  function rehomeStrayCards() {
    var hero = document.getElementById("temp-landing-hero-image");
    if (!hero) return;
    qsa(document, "article.landing-event-card, .landing-event-card[data-event-id]").forEach(function (card) {
      if (hero.contains(card)) return;
      hero.appendChild(card);
    });
  }

  function hydrate(root) {
    rehomeStrayCards();
    qsa(root || document, "article.landing-event-card, .landing-event-card").forEach(hydrateCard);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", function () {
      hydrate(document);
    });
  } else {
    hydrate(document);
  }

  global.ssaHydrateLandingEventEntries = hydrate;
})(typeof window !== "undefined" ? window : this);
