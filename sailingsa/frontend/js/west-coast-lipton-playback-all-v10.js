/**
 * Tracking-dev2 — Sailfish-shaped replay shell; Lipton R1–R10 fallback JSON.
 * Bootstrap: GET /api/tracking-dev2/bootstrap?race=N
 * Replay/trail chunks: /js/lipton-dev-replay[-rN].json (packed sample data)
 */
(function () {
  var CACHE = "dev2v51";
  var LIVE_RACE_LOCK = 8;
  var params = new URLSearchParams(location.search);
  if (params.get("live") === "gps") {
    params.delete("live");
    if (!params.get("race")) params.set("race", "1");
    history.replaceState({}, "", location.pathname + "?" + params.toString());
  }
  if (!params.has("race")) {
    params.set("race", "1");
    history.replaceState({}, "", location.pathname + "?race=1");
  }
  var RACE_Q = Number(params.get("race") || 1) || 1;
  var LIVE_Q = false;
  var liveTablePhase = "armed10";
  var liveHeldN = 0;
  var raceMeta = { races: [] };
  function heldRaceFromMeta(meta) {
    var races = ((meta && meta.races) || []);
    var i;
    for (i = races.length - 1; i >= 0; i--) {
      if (races[i].held_live && !races[i].packed) return Number(races[i].n) || 0;
    }
    return 0;
  }
  function jsonUrl(kind, race) {
    if (!race || race === 4) return "/js/lipton-dev-" + kind + ".json?v=" + CACHE;
    return "/js/lipton-dev-" + kind + "-r" + race + ".json?v=" + CACHE;
  }
  function fetchPriorFinishes(raceNo) {
    raceNo = Number(raceNo) || 1;
    if (raceNo <= 1) return Promise.resolve({});
    var out = {};
    var jobs = [];
    var r;
    for (r = 1; r < raceNo; r++) {
      (function (rn) {
        jobs.push(
          fetch(jsonUrl("replay", rn), { cache: "no-store" })
            .then(function (res) { return res.ok ? res.json() : null; })
            .then(function (data) {
              out[rn] = data && data.finish
                ? data.finish.map(function (f) { return f.boat; })
                : [];
            })
            .catch(function () { out[rn] = []; })
        );
      })(r);
    }
    return Promise.all(jobs).then(function () { return out; });
  }
  function fetchSeriesScores() {
    return fetch("/js/lipton-dev-series-scores.json?v=" + CACHE, { cache: "no-store" })
      .then(function (res) { return res.ok ? res.json() : null; })
      .catch(function () { return null; });
  }
  function canonicalSeriesMatrix(scores) {
    if (!scores || !scores.boats) return "";
    var lines = [];
    Object.keys(scores.boats).sort().forEach(function (boat) {
      var row = scores.boats[boat];
      var pts = [];
      var codes = [];
      var i;
      for (i = 1; i <= 10; i++) {
        pts.push(String(row.points[String(i)]));
        codes.push((row.codes && row.codes[String(i)]) || "");
      }
      lines.push(boat + "|" + pts.join(",") + "|" + codes.join(","));
    });
    return lines.join("\n");
  }
  function sha256Hex(text) {
    if (!text || !window.crypto || !window.crypto.subtle) {
      return Promise.resolve(null);
    }
    var enc = new TextEncoder().encode(text);
    return window.crypto.subtle.digest("SHA-256", enc).then(function (buf) {
      return Array.from(new Uint8Array(buf)).map(function (b) {
        return b.toString(16).padStart(2, "0");
      }).join("");
    });
  }
  function verifySeriesChecksum(scores) {
    if (!scores || !scores.checksum || !scores.checksum.matrix_sha256) {
      return Promise.resolve({ ok: false, reason: "no checksum in series file" });
    }
    return sha256Hex(canonicalSeriesMatrix(scores)).then(function (hash) {
      if (!hash) return { ok: null, reason: "sha256 unavailable" };
      var ok = hash === scores.checksum.matrix_sha256;
      return { ok: ok, hash: hash, expected: scores.checksum.matrix_sha256 };
    });
  }
  var westFleet = (function () {
    var f = String(params.get("fleet") || "all").toLowerCase();
    return (f === "ab" || f === "c" || f === "all") ? f : "all";
  })();
  var DATA_URL = "/data/west-coast-" + westFleet + "-replay.json";
  var TRAIL_URL = "/data/west-coast-" + westFleet + "-trail.json";
  window.__westCoastSetFleet = function (next) {
    var f = String(next || "all").toLowerCase();
    if (f !== "ab" && f !== "c" && f !== "all") f = "all";
    var url = new URL(location.href);
    url.searchParams.set("fleet", f);
    location.replace(url.pathname + "?" + url.searchParams.toString());
  };
  function startLineGeom(pin, rc) {
    if (!pin || !rc) return null;
    var R = 6371000;
    var lat0 = (pin.lat + rc.lat) / 2;
    var lon0 = (pin.lon + rc.lon) / 2;
    var cos = Math.cos(lat0 * Math.PI / 180);
    function toxy(lat, lon) {
      return {
        x: (lon - lon0) * Math.PI / 180 * cos * R,
        y: (lat - lat0) * Math.PI / 180 * R
      };
    }
    function fromxy(x, y) {
      return {
        lat: lat0 + (y / R) * 180 / Math.PI,
        lon: lon0 + (x / (R * cos)) * 180 / Math.PI
      };
    }
    var a = toxy(pin.lat, pin.lon);
    var b = toxy(rc.lat, rc.lon);
    var lx = b.x - a.x;
    var ly = b.y - a.y;
    var len = Math.hypot(lx, ly) || 1;
    return {
      a: a,
      ux: lx / len,
      uy: ly / len,
      nx: -ly / len,
      ny: lx / len,
      len: len,
      fromxy: fromxy,
      toxy: toxy
    };
  }
  function startCourseNormal(g, m1, boatPts) {
    if (!g) return g;
    var nx = g.nx;
    var ny = g.ny;
    var mid = { x: g.a.x + g.ux * g.len / 2, y: g.a.y + g.uy * g.len / 2 };
    if (m1 && m1.lat != null) {
      var m = g.toxy(m1.lat, m1.lon);
      if ((m.x - mid.x) * nx + (m.y - mid.y) * ny < 0) {
        nx = -nx;
        ny = -ny;
      }
    } else if (boatPts && boatPts.length) {
      var scores = [];
      boatPts.forEach(function (p) {
        if (!p) return;
        var q = g.toxy(p.lat, p.lon);
        scores.push((q.x - g.a.x) * nx + (q.y - g.a.y) * ny);
      });
      scores.sort(function (u, v) { return u - v; });
      if (scores.length && scores[Math.floor(scores.length / 2)] > 0) {
        nx = -nx;
        ny = -ny;
      }
    }
    g.nx = nx;
    g.ny = ny;
    return g;
  }
  function drawStartDirArrows(ctx, xyFn, pin, rc, m1, boatPts) {
    if (!ctx || !xyFn || !pin || !rc) return;
    var g = startCourseNormal(startLineGeom(pin, rc), m1, boatPts);
    if (!g) return;
    var phase = Date.now() / 280;
    var slots = [0.22, 0.5, 0.78];
    slots.forEach(function (f, i) {
      var alpha = 0.12 + 0.78 * (0.5 + 0.5 * Math.sin(phase - i * 0.95));
      var along = f * g.len;
      var base = g.fromxy(g.a.x + g.ux * along, g.a.y + g.uy * along);
      var ahead = g.fromxy(g.a.x + g.ux * along + g.nx * 28, g.a.y + g.uy * along + g.ny * 28);
      var p0 = xyFn(base.lat, base.lon);
      var p1 = xyFn(ahead.lat, ahead.lon);
      var dx = p1.x - p0.x;
      var dy = p1.y - p0.y;
      var L = Math.hypot(dx, dy) || 1;
      dx /= L;
      dy /= L;
      var px = p0.x + dx * 10;
      var py = p0.y + dy * 10;
      var s = 12;
      var px2 = -dy;
      var py2 = dx;
      ctx.beginPath();
      ctx.moveTo(px + dx * s, py + dy * s);
      ctx.lineTo(px - dx * s * 0.45 + px2 * s * 0.72, py - dy * s * 0.45 + py2 * s * 0.72);
      ctx.lineTo(px - dx * s * 0.15, py - dy * s * 0.15);
      ctx.lineTo(px - dx * s * 0.45 - px2 * s * 0.72, py - dy * s * 0.45 - py2 * s * 0.72);
      ctx.closePath();
      ctx.fillStyle = "rgba(56,189,248," + alpha.toFixed(3) + ")";
      ctx.fill();
      ctx.strokeStyle = "rgba(255,255,255," + (0.18 + 0.45 * alpha).toFixed(3) + ")";
      ctx.lineWidth = 1;
      ctx.stroke();
    });
  }

  function sizeDev2Map() {
    var html = document.documentElement;
    var body = document.body;
    var track = document.querySelector(".tracking-dev2-map-first");
    var header = document.querySelector(".site-header");
    var bar = document.getElementById("tracking-dev2-sailfish-bar");
    var dock = document.getElementById("lipton-dev-subhead");
    if (!track) return;
    html.style.setProperty("overflow-x", "hidden", "important");
    html.style.setProperty("overflow-y", "visible", "important");
    html.style.setProperty("height", "100dvh", "important");
    body.style.setProperty("overflow-x", "hidden", "important");
    body.style.setProperty("overflow-y", "visible", "important");
    body.style.setProperty("height", "100dvh", "important");
    html.scrollTop = 0;
    body.scrollTop = 0;
    if (header) {
      header.style.setProperty("position", "fixed", "important");
      header.style.setProperty("top", "0", "important");
      header.style.setProperty("left", "0", "important");
      header.style.setProperty("right", "0", "important");
      header.style.setProperty("z-index", "300", "important");
      header.style.setProperty("display", "block", "important");
    }
    var headerH = header ? Math.round(header.offsetHeight || 0) : 0;
    if (bar) {
      bar.style.setProperty("position", "fixed", "important");
      bar.style.setProperty("top", headerH + "px", "important");
      bar.style.setProperty("left", "6px", "important");
      bar.style.setProperty("right", "6px", "important");
      bar.style.setProperty("z-index", "310", "important");
      bar.style.setProperty("margin", "0", "important");
      bar.style.setProperty("display", "flex", "important");
      bar.style.setProperty("visibility", "visible", "important");
    }
    if (dock) {
      dock.style.setProperty("position", "fixed", "important");
      dock.style.setProperty("left", "0", "important");
      dock.style.setProperty("right", "0", "important");
      dock.style.setProperty("bottom", "0", "important");
      dock.style.setProperty("top", "auto", "important");
      dock.style.setProperty("z-index", "200", "important");
      dock.style.setProperty("height", "auto", "important");
      dock.style.setProperty("min-height", "0", "important");
      dock.style.setProperty("max-height", "none", "important");
      dock.style.setProperty("pointer-events", "auto", "important");
    }
    track.style.setProperty("position", "fixed", "important");
    track.style.setProperty("top", "0", "important");
    track.style.setProperty("left", "0", "important");
    track.style.setProperty("right", "0", "important");
    track.style.setProperty("bottom", "0", "important");
    track.style.setProperty("width", "100vw", "important");
    track.style.setProperty("height", "100dvh", "important");
    track.style.setProperty("min-height", "100dvh", "important");
    track.style.setProperty("max-height", "none", "important");
    track.style.setProperty("z-index", "1", "important");
    var spin = document.getElementById("lipton-dev-map-spin");
    var chart = document.getElementById("lipton-dev-chart");
    var canvas = document.getElementById("lipton-dev-map");
    var vw = window.innerWidth || 0;
    var vh = window.innerHeight || 0;
    var side = Math.ceil(Math.sqrt(vw * vw + vh * vh)) || Math.max(vw, vh);
    var chartLeft = (vw - side) / 2;
    var chartTop = (vh - side) / 2;
    window.__dev2ChartLayout = { left: chartLeft, top: chartTop, side: side, vw: vw, vh: vh };
    if (spin) {
      spin.style.setProperty("position", "absolute", "important");
      spin.style.setProperty("inset", "0", "important");
      spin.style.setProperty("height", "100%", "important");
      spin.style.setProperty("width", "100%", "important");
      spin.style.setProperty("overflow", "visible", "important");
    }
    if (chart) {
      chart.style.setProperty("position", "absolute", "important");
      chart.style.setProperty("inset", "auto", "important");
      chart.style.setProperty("width", side + "px", "important");
      chart.style.setProperty("height", side + "px", "important");
      chart.style.setProperty("left", chartLeft + "px", "important");
      chart.style.setProperty("top", chartTop + "px", "important");
      chart.style.setProperty("transform", "none", "important");
    }
    if (canvas) {
      canvas.style.setProperty("position", "absolute", "important");
      canvas.style.setProperty("inset", "0", "important");
      canvas.style.setProperty("width", "100%", "important");
      canvas.style.setProperty("height", "100%", "important");
      canvas.style.setProperty("transform", "none", "important");
    }
    if (track) track.style.setProperty("overflow", "hidden", "important");
    var barH = bar ? Math.round(bar.getBoundingClientRect().height || bar.offsetHeight || 0) : 0;
    var chromeTop = headerH + barH + 8;
    var board = document.getElementById("tracking-dev2-ranking");
    var tools = document.getElementById("tracking-dev2-map-tools");
    if (board) {
      board.style.setProperty("top", chromeTop + "px", "important");
      board.style.setProperty("bottom", "72px", "important");
      board.style.setProperty("z-index", "96", "important");
    }
    if (tools) tools.style.setProperty("top", chromeTop + "px", "important");
    var liveMap = window.__dev2ChartMap;
    if (liveMap && typeof liveMap.invalidateSize === "function") {
      try { liveMap.invalidateSize({ animate: false }); } catch (err) {}
    }
  }
  window.__dev2MapSpin = 0;
  window.__dev2MapToScreen = function (x, y) {
    var layout = window.__dev2ChartLayout || {};
    var ux = (layout.left || 0) + x;
    var uy = (layout.top || 0) + y;
    var rad = (window.__dev2MapSpin || 0) * Math.PI / 180;
    if (!rad) return { x: ux, y: uy };
    var cx = (layout.vw || 0) / 2;
    var cy = (layout.vh || 0) / 2;
    var dx = ux - cx;
    var dy = uy - cy;
    var c = Math.cos(rad);
    var s = Math.sin(rad);
    return { x: cx + dx * c - dy * s, y: cy + dx * s + dy * c };
  };
  window.__dev2SizeMap = sizeDev2Map;
  sizeDev2Map();
  window.addEventListener("resize", function () {
    sizeDev2Map();
  });
  var resetPlaybackAudio = function () {};
  function goRace(n) {
    n = Number(n) || 1;
    if (n < 1 || n > 10) return;
    try { resetPlaybackAudio(); } catch (err) {}
    var u = new URL(location.href);
    u.searchParams.delete("live");
    u.searchParams.set("race", String(n));
    location.assign(u.pathname + "?" + u.searchParams.toString());
  }
  function hideRankingBoard() {
    if (typeof window.__sailfishSetBoard === "function") {
      window.__sailfishSetBoard(false);
      return;
    }
    var board = document.getElementById("tracking-dev2-ranking");
    var overlay = window.__sailfishOverlay || {};
    overlay.board = false;
    window.__sailfishOverlay = overlay;
    if (typeof window.__sailfishSyncBoard === "function") {
      window.__sailfishSyncBoard(overlay);
    } else if (board) {
      board.classList.add("is-hidden");
      board.hidden = true;
      board.setAttribute("aria-hidden", "true");
      board.style.display = "none";
    }
  }
  var lastPointerTap = {};
  function consumeTap(ev) {
    if (!ev) return;
    ev.preventDefault();
    ev.stopPropagation();
    if (ev.stopImmediatePropagation) ev.stopImmediatePropagation();
  }
  function isGhostClick(kind, ev) {
    if (!ev || ev.type !== "click") return false;
    return Date.now() - (lastPointerTap[kind] || 0) < 500;
  }
  function markPointerTap(kind, ev) {
    if (ev && ev.type === "pointerdown") lastPointerTap[kind] = Date.now();
  }
  function onChromeTap(ev) {
    if (!ev || !ev.target || !ev.target.closest) return;
    if (ev.type === "pointerdown" && ev.button != null && ev.button !== 0) return;
    var hideBtn = ev.target.closest("#tracking-dev2-ranking-hide");
    if (hideBtn) {
      if (isGhostClick("hide", ev)) {
        consumeTap(ev);
        return;
      }
      markPointerTap("hide", ev);
      consumeTap(ev);
      hideRankingBoard();
      return;
    }
    var flagBtn = ev.target.closest("#tracking-dev2-sailfish-flags [data-flag]");
    if (flagBtn) {
      var flag = flagBtn.getAttribute("data-flag");
      var flagKey = "flag:" + flag;
      if (isGhostClick(flagKey, ev)) {
        consumeTap(ev);
        return;
      }
      markPointerTap(flagKey, ev);
      consumeTap(ev);
      if (typeof window.__sailfishToggleFlag === "function") {
        window.__sailfishToggleFlag(flag);
      }
      return;
    }
    var raceBtn = ev.target.closest("#lipton-dev-race-boxes [data-race]");
    if (raceBtn) {
      var race = raceBtn.getAttribute("data-race");
      var raceKey = "race:" + race;
      if (isGhostClick(raceKey, ev)) {
        consumeTap(ev);
        return;
      }
      markPointerTap(raceKey, ev);
      consumeTap(ev);
      goRace(race);
    }
  }
  document.addEventListener("pointerdown", onChromeTap, true);
  document.addEventListener("click", onChromeTap, true);
  function goLive() {
    goRace(1);
  }
  function setRaceTableLabel(n, isLive, tag) {
    var el = document.getElementById("lipton-dev-race-label");
    if (!el) return;
    if (n && tag) el.textContent = "Race " + n + " — " + tag;
    else if (n) el.textContent = "Race " + n;
    else el.textContent = isLive ? "Live" : "";
  }
  setRaceTableLabel(LIVE_Q ? 0 : (RACE_Q || 0), LIVE_Q);
  function bindRaceButtons(active) {
    var packedHeld = ((raceMeta.races || []).some(function (r) {
      return r.packed && (r.n === liveHeldN || r.held_live);
    }));
    var want = LIVE_Q ? (packedHeld ? -1 : (liveHeldN || heldRaceFromMeta(raceMeta) || -1)) : Number(active || RACE_Q || 1);
    document.querySelectorAll("#lipton-dev-race-boxes [data-race]").forEach(function (btn) {
      var n = Number(btn.getAttribute("data-race"));
      btn.classList.toggle("is-active", n === want);
      btn.setAttribute("aria-pressed", n === want ? "true" : "false");
    });
    document.querySelectorAll("#lipton-dev-race-boxes [data-live]").forEach(function (btn) {
      btn.classList.toggle("is-active", LIVE_Q && want < 1);
      btn.setAttribute("aria-pressed", LIVE_Q && want < 1 ? "true" : "false");
    });
  }
  function renderRaceBoxes(meta) {
    var host = document.getElementById("lipton-dev-race-boxes");
    if (!host) return;
    if (meta) raceMeta = meta;
    var byN = {};
    ((raceMeta && raceMeta.races) || []).forEach(function (r) {
      byN[Number(r.n)] = r;
    });
    host.innerHTML = "";
    var heldN = LIVE_Q ? (liveHeldN || heldRaceFromMeta(raceMeta)) : 0;
    if (heldN && ((raceMeta.races || []).some(function (r) { return r.n === heldN && r.packed; }))) heldN = 0;
    var activeN = LIVE_Q ? -1 : Number(RACE_Q || 1);
    var races = [];
    var n;
    for (n = 1; n <= 10; n++) races.push(byN[n] || { n: n, packed: true });
    races.forEach(function (r) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "lipton-dev-race-box";
      b.setAttribute("data-race", String(r.n));
      b.textContent = "R" + r.n;
      var isHeld = LIVE_Q && heldN && r.n === heldN;
      if (r.n === activeN) b.classList.add("is-active");
      b.disabled = false;
      var gun = String(r.gun_sast || "").slice(11, 16);
      var ocs = (r.ocs || []).length ? " · OCS " + r.ocs.join(",") : "";
      var course = r.course ? " · " + r.course : "";
      b.title = "Race " + r.n + course + " · gun " + gun + (r.packed ? "" : (isHeld || r.held_live ? " · last race" : " · GPS not packed yet")) + ocs;
      b.addEventListener("click", function () {
        goRace(r.n);
      });
      host.appendChild(b);
    });
    if (!host.getAttribute("data-wired")) {
      host.setAttribute("data-wired", "1");
      host.addEventListener("click", function (ev) {
        var btn = ev.target && ev.target.closest ? ev.target.closest("[data-race]") : null;
        if (!btn) return;
        var n = Number(btn.getAttribute("data-race"));
        if (n >= 1 && n <= 10) goRace(n);
      });
    }
  }
  bindRaceButtons(RACE_Q || 1);
  (function wireSiteHeader() {
    ["menuBtn", "navMenuOverlay", "menuToggle"].forEach(function (id) {
      var el = document.getElementById(id);
      if (el && el.parentNode) el.parentNode.removeChild(el);
    });
    document.querySelectorAll(".site-header .menu-btn, .site-header .nav-menu-overlay, .site-header .menu-dropdown-toggle, .site-header .mobile-dropdown").forEach(function (el) {
      if (el && el.parentNode) el.parentNode.removeChild(el);
    });
    if (typeof window.updateHeaderAuthStatus === "function") {
      window.updateHeaderAuthStatus();
    }
  })();
  Promise.resolve({ok: true, json: function () { return {races: []}; }})
    .then(function (res) { return res.ok ? res.json() : null; })
    .then(function (meta) {
      renderRaceBoxes(meta);
      if (LIVE_Q && liveTablePhase === "hold9") {
        var h = liveHeldN || heldRaceFromMeta(meta);
        if (h) setRaceTableLabel(h, true);
      } else if (LIVE_Q && liveTablePhase === "armed10") {
        setRaceTableLabel(10, true, "ARMED");
      } else if (LIVE_Q && liveTablePhase === "live10") {
        setRaceTableLabel(10, true, "LIVE");
      }
    })
    .catch(function () { renderRaceBoxes({ races: [] }); });

  function pad(n) {
    return n < 10 ? "0" + n : String(n);
  }
  function fmtClock(ms) {
    if (ms < 0) {
      var a = Math.abs(ms);
      var s = Math.floor(a / 1000);
      return "−" + pad(Math.floor(s / 60)) + ":" + pad(s % 60);
    }
    var s2 = Math.floor(ms / 1000);
    return Math.floor(s2 / 60) + ":" + pad(s2 % 60);
  }
  function tailBudget(map) {
    var z = 15;
    var lat = -33.88;
    try {
      if (map && map.getZoom) z = map.getZoom();
      if (map && map.getCenter) lat = map.getCenter().lat;
    } catch (e) {}
    if (!(z > 0)) z = 15;
    if (z < 12) z = 12;
    if (z > 22) z = 22;
    var mPerPx = 156543.03392 * Math.cos(lat * Math.PI / 180) / Math.pow(2, z);
    var t = Math.min(1, Math.max(0, (Math.min(z, 19) - 12) / 7));
    return {
      m: Math.max(14, 168 * mPerPx),
      ms: 6000 + t * 56000,
      w: 1.5 + t * 2.4
    };
  }
  function fmtLiveClock(ms) {
    var a = Math.abs(Number(ms) || 0);
    var tenths = Math.floor(a / 100);
    var s = Math.floor(tenths / 10);
    var t = tenths % 10;
    return (ms < 0 ? "T−" : "T+") + Math.floor(s / 60) + ":" + pad(s % 60) + "." + t;
  }
  function esc(s) {
    return String(s || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/"/g, "&quot;");
  }
  function watchUrl(data, ts) {
    var q = [];
    if (Number(data.race_day) !== 1) q.push("race-day=" + Number(data.race_day));
    q.push("ts=" + Math.floor(ts));
    return data.watch_path + "?" + q.join("&");
  }
  function asBoats(list) {
    return (list || []).map(function (b) {
      return { boat: b.boat, ts: b.ts_ms != null ? Number(b.ts_ms) : Number(b.ts) };
    });
  }
  function loadPasses(data) {
    if (Array.isArray(data.passes) && data.passes.length) {
      return data.passes.filter(function (p) {
        return p && (p.id === "FIN" || (p.boats && p.boats.length));
      }).map(function (p, i) {
        return {
          id: p.id || ("P" + i),
          label: p.label || ("M" + (p.mark || i + 1)),
          lap: Number(p.lap || 1),
          mark: Number(p.mark || i + 1),
          boats: asBoats(p.boats)
        };
      });
    }
    // mark_labels may be a course-pin map {1:"1",C:"C"} — never treat as pass list.
    var labels = Array.isArray(data.mark_labels)
      ? data.mark_labels
      : Object.keys(data.marks || {}).filter(function (k) {
          return Array.isArray((data.marks || {})[k]);
        });
    return labels.map(function (lab, i) {
      var n = parseInt(String(lab).replace(/^M/i, ""), 10);
      if (isNaN(n)) n = i + 1;
      return {
        id: "L1-" + n,
        label: lab,
        lap: 1,
        mark: n,
        boats: asBoats((data.marks || {})[lab])
      };
    });
  }

  var LIVE_BOAT_COLORS = {
    HYC: "#2563eb", RCYC: "#e11d48", KYC: "#16a34a", RNYC: "#7c3aed",
    WBYC: "#ea580c", FBYC: "#0891b2", SBYC: "#ca8a04", PYC: "#db2777",
    LDYC: "#4f46e5", GLYC: "#65a30d", BYC: "#0d9488", TSC: "#9333ea",
    WYAC: "#f59e0b", RCYCA: "#64748b", "RCYC Academy": "#64748b",
    UCT: "#0284c7", UCTYC: "#0284c7", IZI: "#be123c", IZIVUNGUVUNGU: "#be123c",
    LYCN: "#15803d", LYC: "#15803d"
  };

  function fallbackBootstrap(race) {
    return {
      status: "99",
      matchName: "2026 West Coast Offshore (RCYC)",
      raceName: "Race " + race,
      raceCd: "R" + race,
      teamList: [],
      viewConfig: {
        leaderline: true,
        layline: false,
        windCompass: true,
        camera: true,
        replaySpeed: 5
      }
    };
  }

  function showReplayStatus(msg) {
    var tb = document.getElementById("lipton-dev-tbody");
    var sum = document.getElementById("lipton-dev-checksum");
    if (tb) tb.innerHTML = "<tr><td colspan=\"5\">" + String(msg || "") + "</td></tr>";
    if (sum) sum.textContent = String(msg || "");
  }
  function loadJson(url) {
    var bust = url + (url.indexOf("?") >= 0 ? "&" : "?") + "_=" + Date.now();
    return fetch(bust, { cache: "no-store" }).then(function (res) {
      if (!res.ok) throw new Error(url + " " + res.status);
      return res.json();
    });
  }

  if (LIVE_Q) {
    startLive();
  } else {
  var bootNow = fallbackBootstrap(RACE_Q);
  window.__trackingDev2Bootstrap = bootNow;
  try {
    window.__sailfishDev2 = typeof window.applySailfishDev2 === "function"
      ? window.applySailfishDev2(bootNow)
      : {};
  } catch (sfErr) {
    console.warn("[dev2] sailfish", sfErr);
    window.__sailfishDev2 = {};
  }
  showReplayStatus("Loading Race " + RACE_Q + " GPS…");
  Promise.all([
    loadJson(DATA_URL),
    loadJson(TRAIL_URL),
    Promise.resolve(null)
  ])
    .then(function (pack) {
      showReplayStatus("Starting Race " + RACE_Q + "…");
      window.setTimeout(function () {
        try {
          start(pack[0], pack[1], bootNow, {}, pack[2]);
          sizeDev2Map();
        } catch (startErr) {
          console.error("[dev2] start", startErr);
          showReplayStatus("Race " + RACE_Q + " start failed: " + (startErr && startErr.message ? startErr.message : startErr));
        }
      }, 0);
    })
    .catch(function (err) {
      console.error(err);
      showReplayStatus("Race " + RACE_Q + " failed: " + (err && err.message ? err.message : err));
    });
  }

  function startLive() {
    bindRaceButtons(liveHeldN || heldRaceFromMeta(raceMeta) || -1);
    var gunTs = null;
    var snap = null;
    var liveRaceN = 10;
    var R9_FINISH_ORDER = ["KYC", "RCYC", "PYC", "SBYC", "UCTYC", "RCYC Academy", "WBYC", "FBYC", "HYC", "GLYC", "RNYC", "BYC", "LDYC", "LYC", "IZIVUNGUVUNGU", "TSC", "WYAC"];
    var FLEET_17 = ["RCYC Academy", "GLYC", "KYC", "RCYC", "RNYC", "UCTYC", "HYC", "PYC", "WYAC", "BYC", "LDYC", "FBYC", "SBYC", "LYC", "WBYC", "TSC", "IZIVUNGUVUNGU"];
    var devHoldR9 = false;
    var devArmed = true;
    var devLiveR10 = false;
    liveTablePhase = "armed10";
    setRaceTableLabel(10, true, "ARMED");
    var chartMap = null;
    var mapEl = document.getElementById("lipton-dev-map");
    var mapCtx = null;
    var followFleet = true;
    var chartSyncing = false;
    var drawingMap = false;
    var identity = {};
    var hud = document.getElementById("lipton-dev-map-hud");
    var nameEl = document.getElementById("lipton-dev-map-hud-name");
    var clockHud = document.getElementById("lipton-dev-map-hud-clock");
    var playBtn = document.getElementById("lipton-dev-play");
    var LIVE_CLOCK_LAG_MS = 2000;
    var atLive = true;
    var livePlaying = false;
    var livePlayWall = Date.now();
    var LIVE_REPLAY_RATE = 10;
    var scrubbing = false;
    var playTs = Date.now() - LIVE_CLOCK_LAG_MS;
    var hist = { boats: {}, marks: {}, pin: [], rc: [] };
    var didFit = false;
    var loadedHistory = false;
    var slowerBtn = document.getElementById("lipton-dev-slower");
    var fasterBtn = document.getElementById("lipton-dev-faster");
    var scrubEl = document.getElementById("lipton-dev-scrub");
    if (slowerBtn) slowerBtn.disabled = true;
    if (fasterBtn) fasterBtn.disabled = true;
    if (playBtn) {
      playBtn.disabled = false;
      playBtn.title = "Play";
      playBtn.setAttribute("aria-label", "Play");
      playBtn.addEventListener("pointerdown", unlockLiveHorn);
      playBtn.addEventListener("click", function () {
        unlockLiveHorn();
        if (liveHeldN) {
          if (livePlaying) {
            livePlaying = false;
          } else {
            atLive = false;
            if (playTs >= liveNow() - 2000) playTs = playStart();
            livePlaying = true;
            livePlayWall = Date.now();
          }
        } else {
          livePlaying = false;
          atLive = true;
          playTs = liveNow();
        }
        paintClock();
        syncScrub();
        drawLiveMap();
      });
    }
    if (scrubEl) {
      scrubEl.disabled = false;
      scrubEl.addEventListener("pointerdown", function () { scrubbing = true; atLive = false; });
      scrubEl.addEventListener("input", function () {
        atLive = false;
        var span = Math.max(1, liveNow() - playStart());
        playTs = playStart() + (Number(scrubEl.value) / 1000) * span;
        if (Number(scrubEl.value) >= 990) {
          atLive = true;
          playTs = liveNow();
        }
        paintClock();
        drawLiveMap();
      });
      window.addEventListener("pointerup", function () { scrubbing = false; });
    }
    var GUN_HORN_SRC = "/js/lipton-dev-start-airhorn.mp3?v=20260828t";
    var RECALL_HORN_SRC = "/js/lipton-dev-recall-horn.wav?v=20260828t";
    var GUN_HORN_ONSET = 0.05;
    var liveGunHorn = null;
    var liveRecallHorn = null;
    var liveHornCtx = null;
    var liveGunBuf = null;
    var liveRecallBuf = null;
    var liveGunFired = false;
    var liveSoundOn = false;
    var liveOcs = [];
    var liveRecallTimer = null;
    var livePrevTs = 0;
    fetch(GUN_HORN_SRC).then(function (res) { return res.ok ? res.arrayBuffer() : null; }).then(function (buf) {
      if (!buf || !liveHornCtx) { liveGunBuf = buf; return; }
      liveHornCtx.decodeAudioData(buf.slice(0), function (b) { liveGunBuf = b; }, function () {});
    }).catch(function () {});
    fetch(RECALL_HORN_SRC).then(function (res) { return res.ok ? res.arrayBuffer() : null; }).then(function (buf) {
      if (!buf || !liveHornCtx) { liveRecallBuf = buf; return; }
      liveHornCtx.decodeAudioData(buf.slice(0), function (b) { liveRecallBuf = b; }, function () {});
    }).catch(function () {});
    function prepLiveHorn(el) {
      el.preload = "auto";
      el.playsInline = true;
      el.setAttribute("playsinline", "");
      el.volume = 1;
      try { el.load(); } catch (err) {}
      return el;
    }
    function unlockLiveHorn() {
      liveSoundOn = true;
      var AC = window.AudioContext || window.webkitAudioContext;
      if (AC && !liveHornCtx) liveHornCtx = new AC();
      if (liveHornCtx && liveHornCtx.state === "suspended") liveHornCtx.resume();
      if (!liveGunHorn) liveGunHorn = prepLiveHorn(new Audio(GUN_HORN_SRC));
      if (!liveRecallHorn) liveRecallHorn = prepLiveHorn(new Audio(RECALL_HORN_SRC));
      [liveGunHorn, liveRecallHorn].forEach(function (el) {
        el.muted = true;
        var p = el.play();
        if (p && p.then) p.then(function () { el.pause(); el.muted = false; try { el.currentTime = 0; } catch (err) {} }).catch(function () { el.muted = false; });
      });
    }
    function playLiveBuf(buf, onset) {
      if (!liveSoundOn || !liveHornCtx || !buf) return false;
      if (liveHornCtx.state === "suspended") { liveHornCtx.resume(); return false; }
      try {
        var src = liveHornCtx.createBufferSource();
        src.buffer = buf;
        src.connect(liveHornCtx.destination);
        src.start(0, Math.min(onset || 0, Math.max(0, buf.duration - 0.02)));
        return true;
      } catch (err) { return false; }
    }
    function fireLiveRecall() {
      if (!liveSoundOn || !liveOcs.length) return;
      if (playLiveBuf(liveRecallBuf, 0)) return;
      if (!liveRecallHorn) return;
      liveRecallHorn.muted = false;
      try { liveRecallHorn.currentTime = 0; } catch (err) {}
      var p = liveRecallHorn.play();
      if (p && p.catch) p.catch(function () {});
    }
    function fireLiveGun() {
      if (!liveSoundOn || liveGunFired || !gunTs) return;
      liveGunFired = true;
      if (!playLiveBuf(liveGunBuf, GUN_HORN_ONSET) && liveGunHorn) {
        liveGunHorn.muted = false;
        try { liveGunHorn.currentTime = GUN_HORN_ONSET; } catch (err) {}
        var p = liveGunHorn.play();
        if (p && p.catch) p.catch(function () {});
      }
      if (liveOcs.length) {
        if (liveRecallTimer) clearTimeout(liveRecallTimer);
        liveRecallTimer = setTimeout(function () { liveRecallTimer = null; fireLiveRecall(); }, 1550);
      }
    }
    function tickLiveHorns() {
      if (!gunTs) return;
      var prev = livePrevTs;
      livePrevTs = playTs;
      if (!prev) return;
      if (!liveGunFired && prev < gunTs - 100 && playTs >= gunTs - 100) fireLiveGun();
    }
    document.addEventListener("pointerdown", unlockLiveHorn, { once: true });
    resetPlaybackAudio = function () {
      liveSoundOn = false;
      liveGunFired = false;
      if (liveRecallTimer) { clearTimeout(liveRecallTimer); liveRecallTimer = null; }
      [liveGunHorn, liveRecallHorn].forEach(function (el) {
        if (!el) return;
        try { el.pause(); } catch (err) {}
      });
    };
    function liveFill(sail) {
      return (LIVE_BOAT_COLORS && LIVE_BOAT_COLORS[sail]) || "#94a3b8";
    }
    function rgbaHex(hex, a) {
      var n = parseInt(String(hex).replace("#", ""), 16);
      if (!(n >= 0)) return "rgba(148,163,184," + a + ")";
      return "rgba(" + ((n >> 16) & 255) + "," + ((n >> 8) & 255) + "," + (n & 255) + "," + a + ")";
    }
    function liveNow() {
      return Date.now() - LIVE_CLOCK_LAG_MS;
    }
    function playStart() {
      if (gunTs) return gunTs - 5 * 60 * 1000;
      return liveNow() - 8 * 60 * 1000;
    }
    var liveCam = null;
    var lastChartSyncAt = 0;
    var chartSyncKey = "";
    var lastHdg = {};
    var lastHdgAt = {};
    var chartPointerDown = false;
    function blendHdg(sail, target) {
      if (target == null || isNaN(target)) return lastHdg[sail] || 0;
      var prev = lastHdg[sail];
      var now = Date.now();
      if (prev == null) {
        lastHdg[sail] = target;
        lastHdgAt[sail] = now;
        return target;
      }
      var dt = Math.min(0.05, (now - (lastHdgAt[sail] || now)) / 1000);
      lastHdgAt[sail] = now;
      var d = target - prev;
      while (d > 180) d -= 360;
      while (d < -180) d += 360;
      var out = prev + d * (1 - Math.exp(-dt * 9));
      lastHdg[sail] = out;
      return out;
    }
    function atTs(arr, ts) {
      if (!arr || !arr.length) return null;
      var n = arr.length;
      if (ts <= arr[0].ts_ms) {
        var f = arr[0];
        return { lat: f.lat, lon: f.lon, hdg: f.hdg, ts_ms: ts };
      }
      if (ts >= arr[n - 1].ts_ms) {
        var last = arr[n - 1];
        var holdHdg = last.hdg;
        if (n > 1) holdHdg = Math.atan2(last.lon - arr[n - 2].lon, last.lat - arr[n - 2].lat) * 180 / Math.PI;
        return { lat: last.lat, lon: last.lon, hdg: holdHdg, ts_ms: ts };
      }
      var lo = 0;
      var hi = n - 1;
      while (hi - lo > 1) {
        var mid = (lo + hi) >> 1;
        if (arr[mid].ts_ms <= ts) lo = mid;
        else hi = mid;
      }
      var prev = arr[lo];
      var next = arr[hi];
      if (!next || next.ts_ms === prev.ts_ms) {
        return { lat: prev.lat, lon: prev.lon, hdg: prev.hdg, ts_ms: ts };
      }
      var span = next.ts_ms - prev.ts_ms;
      var u = span ? (ts - prev.ts_ms) / span : 0;
      if (u < 0) u = 0;
      if (u > 1) u = 1;
      return {
        lat: prev.lat + (next.lat - prev.lat) * u,
        lon: prev.lon + (next.lon - prev.lon) * u,
        hdg: Math.atan2(next.lon - prev.lon, next.lat - prev.lat) * 180 / Math.PI,
        ts_ms: ts
      };
    }
    function posLive(sail, ts) {
      var pos = atTs(hist.boats[sail], ts);
      if (!pos) return null;
      pos.hdg = blendHdg(sail, pos.hdg);
      return pos;
    }
    function tailUntil(arr, ts) {
      if (!arr || !arr.length) return [];
      var bud = tailBudget(chartMap);
      var hits = [];
      var acc = 0;
      var last = null;
      for (var i = arr.length - 1; i >= 0; i--) {
        var p = arr[i];
        if (p.ts_ms > ts) continue;
        if (last) {
          acc += distM(last, p);
          if (acc >= bud.m) break;
          if (ts - p.ts_ms >= bud.ms) break;
        }
        hits.push(p);
        last = p;
      }
      hits.reverse();
      return hits;
    }
    function mergeTrail(dest, pts) {
      if (!pts || !pts.length) return dest || [];
      dest = dest || [];
      var by = {};
      dest.forEach(function (p) {
        if (p && p.ts_ms != null) by[p.ts_ms] = p;
      });
      pts.forEach(function (p) {
        if (p && p.ts_ms != null) by[p.ts_ms] = p;
      });
      return Object.keys(by).map(Number).sort(function (a, b) { return a - b; }).map(function (k) { return by[k]; });
    }
    function syncScrub() {
      if (!scrubEl || scrubbing) return;
      var span = Math.max(1, liveNow() - playStart());
      var v = atLive ? 1000 : Math.round(1000 * (playTs - playStart()) / span);
      if (v < 0) v = 0;
      if (v > 1000) v = 1000;
      scrubEl.value = String(v);
    }
    function gunClockDelta() {
      var g = (snap && snap.gun_ts_ms != null) ? Number(snap.gun_ts_ms) : gunTs;
      if (!(g > 0)) return null;
      return Date.now() - g;
    }
    function paintClock() {
      if (!clockHud || !hud) return;
      if (atLive) playTs = liveNow();
      var delta = gunClockDelta();
      if (delta == null) {
        return;
      }
      clockHud.textContent = fmtLiveClock(delta);
      hud.classList.toggle("is-after", delta >= 0);
      if (playBtn) {
        var showPause = liveHeldN ? livePlaying : atLive;
        playBtn.classList.toggle("is-playing", showPause);
        var lab = showPause ? "Pause" : "Play";
        playBtn.title = lab;
        playBtn.setAttribute("aria-label", lab);
      }
    }
    function initChart() {
      var el = document.getElementById("lipton-dev-chart");
      if (!el || !window.L || chartMap) return;
      chartMap = L.map(el, {
        zoomControl: true,
        attributionControl: true,
        dragging: true,
        scrollWheelZoom: true,
        doubleClickZoom: true,
        boxZoom: true,
        keyboard: true,
        touchZoom: true,
        zoomSnap: 0,
        minZoom: 3,
        maxZoom: 22,
        zoomAnimation: false,
        fadeAnimation: false,
        markerZoomAnimation: false,
        inertia: true
      }).setView([-33.886, 18.43], 15);
      window.__dev2ChartMap = chartMap;
      var tileOpts = {
        minZoom: 3, maxZoom: 22, maxNativeZoom: 19, keepBuffer: 8,
        updateWhenIdle: false, updateWhenZooming: false, updateInterval: 400, crossOrigin: true
      };
      L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", Object.assign({
        maxZoom: 22, maxNativeZoom: 19, attribution: "Tiles © Esri"
      }, tileOpts)).addTo(chartMap);
      L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}", Object.assign({
        maxZoom: 22, maxNativeZoom: 18, opacity: 0.85, attribution: "Labels © Esri"
      }, tileOpts)).addTo(chartMap);
      chartMap.on("dragstart zoomstart boxzoomstart", function () {
        followFleet = false;
        didFit = true;
      });
      chartMap.on("move zoom zoomend", function () {
        if (!chartSyncing) drawLiveMap();
      });
      var track = document.querySelector(".tracking-dev2-map-first") || el.parentNode;
      var ctrls = el.querySelector(".leaflet-control-container");
      if (track && ctrls) track.appendChild(ctrls);
    }
    function sizeCanvas() {
      if (!mapEl) return;
      initChart();
      var w = mapEl.clientWidth || 0;
      var h = mapEl.clientHeight || 0;
      if (w < 32 || h < 32) return;
      var dpr = window.devicePixelRatio || 1;
      var needW = Math.round(w * dpr);
      var needH = Math.round(h * dpr);
      if (mapCtx && Math.abs(mapEl.width - needW) < 3 && Math.abs(mapEl.height - needH) < 3) {
        return;
      }
      mapEl.width = needW;
      mapEl.height = needH;
      mapCtx = mapEl.getContext("2d");
      mapCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
      mapCtx.imageSmoothingEnabled = true;
    }
    function xy(lat, lon) {
      if (!chartMap) return { x: 0, y: 0 };
      var pt = chartMap.latLngToContainerPoint([lat, lon]);
      return window.__dev2MapToScreen(pt.x, pt.y);
    }
    function drawBoatIcon(p, hdg, fill) {
      var r = 7;
      mapCtx.beginPath();
      mapCtx.arc(p.x, p.y, r, 0, Math.PI * 2);
      mapCtx.fillStyle = fill;
      mapCtx.fill();
      mapCtx.strokeStyle = "rgba(15,23,42,0.75)";
      mapCtx.lineWidth = 1.4;
      mapCtx.stroke();
      mapCtx.save();
      mapCtx.translate(p.x, p.y);
      mapCtx.rotate(((hdg || 0) + (window.__dev2MapSpin || 0)) * Math.PI / 180);
      mapCtx.beginPath();
      mapCtx.moveTo(0, -r - 3.6);
      mapCtx.lineTo(3.1, -r + 1.2);
      mapCtx.lineTo(-3.1, -r + 1.2);
      mapCtx.closePath();
      mapCtx.fillStyle = "#ffffff";
      mapCtx.fill();
      mapCtx.restore();
    }
    function meterOffset(lat, lon, northM, eastM) {
      return {
        lat: lat + northM / 111000,
        lon: lon + eastM / (111000 * Math.max(0.2, Math.cos(lat * Math.PI / 180)))
      };
    }
    function startGrid(pin, rc, boatPts) {
      if (!pin || !rc) return null;
      var R = 6371000;
      var lat0 = (pin.lat + rc.lat) / 2;
      var lon0 = (pin.lon + rc.lon) / 2;
      var cos = Math.cos(lat0 * Math.PI / 180);
      function toxy(lat, lon) {
        return {
          x: (lon - lon0) * Math.PI / 180 * cos * R,
          y: (lat - lat0) * Math.PI / 180 * R
        };
      }
      function fromxy(x, y) {
        return {
          lat: lat0 + (y / R) * 180 / Math.PI,
          lon: lon0 + (x / (R * cos)) * 180 / Math.PI
        };
      }
      var a = toxy(pin.lat, pin.lon);
      var b = toxy(rc.lat, rc.lon);
      var lx = b.x - a.x;
      var ly = b.y - a.y;
      var len = Math.hypot(lx, ly) || 1;
      var ux = lx / len;
      var uy = ly / len;
      var nx = -uy;
      var ny = ux;
      var scores = [];
      (boatPts || []).forEach(function (p) {
        var q = toxy(p.lat, p.lon);
        scores.push((q.x - a.x) * nx + (q.y - a.y) * ny);
      });
      scores.sort(function (u, v) { return u - v; });
      if (scores.length && scores[Math.floor(scores.length / 2)] < 0) {
        nx = -nx;
        ny = -ny;
      }
      return { a: a, ux: ux, uy: uy, nx: nx, ny: ny, len: len, fromxy: fromxy, toxy: toxy };
    }
    function drawStartGrid(pin, rc) {
      var boats = [];
      Object.keys(hist.boats).forEach(function (sail) {
        var b = atTs(hist.boats[sail], playTs);
        if (b) boats.push(b);
      });
      var g = startGrid(pin, rc, boats);
      if (!g || !mapCtx) return;
      function lineAt(d, width, color) {
        var p1 = g.fromxy(g.a.x + g.nx * d, g.a.y + g.ny * d);
        var p2 = g.fromxy(g.a.x + g.ux * g.len + g.nx * d, g.a.y + g.uy * g.len + g.ny * d);
        var a = xy(p1.lat, p1.lon);
        var b = xy(p2.lat, p2.lon);
        mapCtx.beginPath();
        mapCtx.moveTo(a.x, a.y);
        mapCtx.lineTo(b.x, b.y);
        mapCtx.strokeStyle = color;
        mapCtx.lineWidth = width;
        mapCtx.setLineDash([]);
        mapCtx.stroke();
        return { a: a, b: b };
      }
      var over = lineAt(-2, 3.2, "rgba(239,68,68,0.85)");
      var base = lineAt(0, 3.4, "#38bdf8");
      var m1p = hist.marks["1"] ? atTs(hist.marks["1"], playTs) : null;
      if (!gunTs || playTs < gunTs + 5 * 60 * 1000) {
        drawStartDirArrows(mapCtx, xy, pin, rc, m1p, boats);
      }
      return { g: g, over: over, base: base };
    }
    function fitLive() {
      if (!chartMap || !followFleet || didFit) return;
      var ts = playTs;
      var pts = [];
      Object.keys(hist.boats).forEach(function (sail) {
        var b = atTs(hist.boats[sail], ts);
        if (b) pts.push([b.lat, b.lon]);
      });
      var pin = atTs(hist.pin, ts);
      var rc = atTs(hist.rc, ts);
      if (pin) pts.push([pin.lat, pin.lon]);
      if (rc) pts.push([rc.lat, rc.lon]);
      Object.keys(hist.marks).forEach(function (k) {
        var m = atTs(hist.marks[k], ts);
        if (m) pts.push([m.lat, m.lon]);
      });
      if (!pts.length) return;
      chartSyncing = true;
      chartMap.fitBounds(pts, { padding: [28, 28], maxZoom: 21, animate: false });
      chartSyncing = false;
    }
    function drawLiveMap() {
      if (drawingMap) return;
      drawingMap = true;
      sizeCanvas();
      if (!mapCtx || !mapEl) {
        drawingMap = false;
        return;
      }
      var ts = playTs;
      var w = mapEl.clientWidth || 0;
      var h = mapEl.clientHeight || 0;
      mapCtx.clearRect(0, 0, w, h);
      var pin = atTs(hist.pin, ts);
      var rc = atTs(hist.rc, ts);
      var startMid = (pin && rc)
        ? { lat: (pin.lat + rc.lat) / 2, lon: (pin.lon + rc.lon) / 2 }
        : (pin || rc);
      Object.keys(hist.marks).forEach(function (k) {
        if (k !== "1") return;
        var arr = hist.marks[k];
        if (!markValid(arr, ts)) return;
        var pos = atTs(arr, ts);
        if (!pos) return;
        var p = xy(pos.lat, pos.lon);
        mapCtx.beginPath();
        mapCtx.arc(p.x, p.y, 11, 0, Math.PI * 2);
        mapCtx.strokeStyle = "rgba(251,191,36,0.85)";
        mapCtx.lineWidth = 2.2;
        mapCtx.stroke();
        mapCtx.beginPath();
        mapCtx.arc(p.x, p.y, 4.2, 0, Math.PI * 2);
        mapCtx.fillStyle = "#fbbf24";
        mapCtx.fill();
        var m1Spec = roundArr.M1 || defaultPortSpec(pos, startMid);
        if (m1Spec) drawRoundArrow(pos, m1Spec, "#fbbf24");
        var m1Lab = markLabelBack(pos, startMid);
        mapCtx.fillStyle = "#ffffff";
        mapCtx.font = "bold 13px sans-serif";
        mapCtx.textAlign = "center";
        mapCtx.textBaseline = "middle";
        mapCtx.fillText("M1", m1Lab.x, m1Lab.y);
        mapCtx.textAlign = "start";
        mapCtx.textBaseline = "alphabetic";
      });
      if (pin && rc) {
        drawStartGrid(pin, rc);
        var a = xy(pin.lat, pin.lon);
        var b = xy(rc.lat, rc.lon);
        mapCtx.beginPath();
        mapCtx.arc(a.x, a.y, 4, 0, Math.PI * 2);
        mapCtx.fillStyle = "#38bdf8";
        mapCtx.fill();
        mapCtx.fillStyle = "#e2e8f0";
        mapCtx.font = "bold 9px sans-serif";
        mapCtx.fillRect(b.x - 7, b.y - 5, 14, 10);
        mapCtx.strokeStyle = "#38bdf8";
        mapCtx.lineWidth = 1;
        mapCtx.strokeRect(b.x - 7, b.y - 5, 14, 10);
        mapCtx.fillStyle = "#0b1b33";
        mapCtx.textAlign = "start";
        mapCtx.textBaseline = "alphabetic";
        mapCtx.fillText("RC", b.x - 6, b.y + 3);
        var pinFrom = atTs(hist.marks["1"], ts) || startMid;
        var pinLab = markLabelBack(pin, pinFrom);
        mapCtx.fillStyle = "#ffffff";
        mapCtx.font = "bold 10px sans-serif";
        mapCtx.textAlign = "center";
        mapCtx.textBaseline = "middle";
        mapCtx.fillText("Pin", pinLab.x, pinLab.y);
        mapCtx.textAlign = "start";
        mapCtx.textBaseline = "alphabetic";
        var pinLeeward = gunTs && (ts >= gunTs + 5 * 60 * 1000 || Object.keys(passTs.M1 || {}).length);
        if (pinLeeward) {
          var pinSpec = roundArr.PIN || defaultPortSpec(pin, pinFrom);
          if (pinSpec) drawRoundArrow(pin, pinSpec, "#38bdf8");
        }
        if (gunTs && ts < gunTs + 5 * 60 * 1000) {
          mapCtx.fillStyle = "#ffffff";
          mapCtx.font = "bold 10px sans-serif";
          mapCtx.fillText("START", (a.x + b.x) / 2 + 6, (a.y + b.y) / 2 - 14);
        }
      }
      var liveTailW = tailBudget(chartMap).w;
      Object.keys(hist.boats).forEach(function (sail) {
        var trail = tailUntil(hist.boats[sail], ts);
        if (trail.length < 2) return;
        var fill = liveFill(sail);
        var n = trail.length - 1;
        for (var s = 0; s < n; s++) {
          var ta = xy(trail[s].lat, trail[s].lon);
          var tc = xy(trail[s + 1].lat, trail[s + 1].lon);
          var u = (s + 1) / n;
          mapCtx.beginPath();
          mapCtx.moveTo(ta.x, ta.y);
          mapCtx.lineTo(tc.x, tc.y);
          mapCtx.strokeStyle = rgbaHex(fill, 0.25 + 0.7 * u * u);
          mapCtx.lineWidth = liveTailW + 1.6 * u;
          mapCtx.lineCap = "round";
          mapCtx.lineJoin = "round";
          mapCtx.stroke();
        }
      });
      Object.keys(hist.boats).forEach(function (sail) {
        var pos = posLive(sail, ts);
        if (!pos) return;
        var p = xy(pos.lat, pos.lon);
        var info = liveMapBadge(sail);
        var ocs = info.pending;
        var fill = liveFill(sail);
        drawBoatIcon(p, pos.hdg, fill);
        if (info.place != null) {
          mapCtx.fillStyle = "#ffffff";
          mapCtx.font = "bold 9px sans-serif";
          mapCtx.textAlign = "center";
          mapCtx.textBaseline = "middle";
          mapCtx.fillText(String(info.place), p.x, p.y + 0.4);
        }
        function drawDelta(x, y, delta, align) {
          if (delta == null) return 0;
          var txt = delta > 0 ? "▲" + delta : delta < 0 ? "▼" + (-delta) : "■0";
          mapCtx.font = "bold 8px sans-serif";
          mapCtx.textAlign = align || "left";
          mapCtx.textBaseline = "middle";
          mapCtx.fillStyle = delta > 0 ? "#4ade80" : delta < 0 ? "#f87171" : "#cbd5e1";
          mapCtx.fillText(txt, x, y);
          return mapCtx.measureText(txt).width;
        }
        if (info.onMark) drawDelta(p.x - 12, p.y - 1, info.leg, "right");
        var club = (identity[sail] && (identity[sail].mapClub || identity[sail].club)) || sail;
        var lx = p.x + 12;
        var ly = p.y - 1;
        mapCtx.font = "bold 10px sans-serif";
        mapCtx.textAlign = "left";
        mapCtx.textBaseline = "middle";
        mapCtx.shadowColor = "rgba(0,0,0,0.9)";
        mapCtx.shadowBlur = 3;
        mapCtx.fillStyle = fill;
        mapCtx.fillText(club, lx, ly);
        mapCtx.shadowBlur = 0;
        if (info.onMark) {
          var cw = mapCtx.measureText(club).width;
          drawDelta(lx + cw + 3, ly, info.total, "left");
        }
      });
      drawingMap = false;
    }
    function distM(a, b) {
      if (!a || !b) return 1e9;
      var R = 6371000;
      var p1 = a.lat * Math.PI / 180;
      var p2 = b.lat * Math.PI / 180;
      var dphi = (b.lat - a.lat) * Math.PI / 180;
      var dl = (b.lon - a.lon) * Math.PI / 180;
      var x = Math.sin(dphi / 2) * Math.sin(dphi / 2) + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) * Math.sin(dl / 2);
      return 2 * R * Math.asin(Math.sqrt(x));
    }
    function lastPt(arr) {
      return arr && arr.length ? arr[arr.length - 1] : null;
    }
    function lineGeom(pin, rc, m1) {
      if (!pin || !rc) return null;
      var R = 6371000;
      var lat0 = (pin.lat + rc.lat) / 2;
      var lon0 = (pin.lon + rc.lon) / 2;
      var cos = Math.cos(lat0 * Math.PI / 180);
      function toxy(lat, lon) {
        return { x: (lon - lon0) * Math.PI / 180 * cos * R, y: (lat - lat0) * Math.PI / 180 * R };
      }
      var a = toxy(pin.lat, pin.lon);
      var b = toxy(rc.lat, rc.lon);
      var lx = b.x - a.x, ly = b.y - a.y;
      var len = Math.hypot(lx, ly) || 1;
      var ux = lx / len, uy = ly / len;
      var nx = -uy, ny = ux;
      if (m1) {
        var q = toxy(m1.lat, m1.lon);
        if ((q.x - a.x) * nx + (q.y - a.y) * ny > 0) { nx = -nx; ny = -ny; }
      }
      return {
        len: len,
        signed: function (lat, lon) {
          var q = toxy(lat, lon);
          return { d: (q.x - a.x) * nx + (q.y - a.y) * ny, along: (q.x - a.x) * ux + (q.y - a.y) * uy };
        }
      };
    }
    var PASS_ORDER = ["ST", "M1", "PIN", "M1b", "PINb", "M1c", "FIN"];
    var PASS_LAB = { ST: "ST", M1: "M1", PIN: "Pin", M1b: "M1", PINb: "Pin", M1c: "M1", FIN: "Fin" };
    var passTs = { ST: {}, M1: {}, PIN: {}, M1b: {}, PINb: {}, M1c: {}, FIN: {} };
    var roundArr = { M1: null, PIN: null };
    function enuOf(mark, pos) {
      var lat0 = mark.lat * Math.PI / 180;
      return {
        e: (pos.lon - mark.lon) * Math.PI / 180 * Math.cos(lat0) * 6371000,
        n: (pos.lat - mark.lat) * Math.PI / 180 * 6371000
      };
    }
    function defaultPortSpec(mark, fromPt) {
      if (!mark || !fromPt) return null;
      var e = enuOf(mark, fromPt);
      var mag = Math.hypot(e.e, e.n) || 1;
      return { ie: e.e / mag, inn: e.n / mag, sweep: 1.85 };
    }
    function markLabelBack(mark, fromPt) {
      if (!mark) return { x: 0, y: 0 };
      var e = fromPt ? enuOf(mark, fromPt) : { e: 1, n: 0 };
      var mag = Math.hypot(e.e, e.n) || 1;
      var ll = meterOffset(mark.lat, mark.lon, (e.e / mag) * 22, (-e.n / mag) * 22);
      return xy(ll.lat, ll.lon);
    }
    function ccwDelta(a, b) {
      var d = b - a;
      while (d < 0) d += Math.PI * 2;
      while (d >= Math.PI * 2) d -= Math.PI * 2;
      return d;
    }
    function voteRound(markTrail, times, dt) {
      var rows = [];
      Object.keys(times || {}).forEach(function (sail) {
        var t = times[sail];
        if (t == null) return;
        var pts = hist.boats[sail];
        var mk = atTs(markTrail, t);
        var inn = atTs(pts, t - dt);
        var mid = atTs(pts, t);
        var out = atTs(pts, t + dt);
        if (!mk || !inn || !mid || !out) return;
        var a = enuOf(mk, inn);
        var c = enuOf(mk, mid);
        var b = enuOf(mk, out);
        var ia = Math.hypot(a.e, a.n);
        var ic = Math.hypot(c.e, c.n);
        var ib = Math.hypot(b.e, b.n);
        if (ia < 8 || ib < 8 || ic < 0.4) return;
        var a0 = Math.atan2(a.n, a.e);
        var am = Math.atan2(c.n, c.e);
        var a1 = Math.atan2(b.n, b.e);
        var onCcw = ccwDelta(a0, am) <= ccwDelta(a0, a1) + 1e-6;
        var sweep = onCcw ? ccwDelta(a0, a1) : ccwDelta(a0, a1) - Math.PI * 2;
        if (Math.abs(sweep) < 0.35) return;
        rows.push({ ie: a.e / ia, inn: a.n / ia, sweep: sweep });
      });
      if (rows.length < 2) return null;
      rows.sort(function (u, v) { return u.sweep - v.sweep; });
      var mid = rows[Math.floor(rows.length / 2)];
      return { ie: mid.ie, inn: mid.inn, sweep: mid.sweep };
    }
    function drawRoundArrow(mark, spec, color) {
      if (!mark || !spec || !mapCtx || spec.sweep == null) return;
      var inn = meterOffset(mark.lat, mark.lon, spec.inn * 24, spec.ie * 24);
      var p = xy(mark.lat, mark.lon);
      var i = xy(inn.lat, inn.lon);
      var a0 = Math.atan2(i.y - p.y, i.x - p.x);
      var a1 = a0 - spec.sweep;
      var ccw = spec.sweep > 0;
      var r = 16;
      mapCtx.save();
      mapCtx.strokeStyle = color;
      mapCtx.fillStyle = color;
      mapCtx.lineWidth = 2.4;
      mapCtx.lineCap = "round";
      mapCtx.beginPath();
      mapCtx.arc(p.x, p.y, r, a0, a1, ccw);
      mapCtx.stroke();
      var ax = p.x + r * Math.cos(a1);
      var ay = p.y + r * Math.sin(a1);
      var cw = spec.sweep < 0;
      var tx = cw ? -Math.sin(a1) : Math.sin(a1);
      var ty = cw ? Math.cos(a1) : -Math.cos(a1);
      mapCtx.beginPath();
      mapCtx.moveTo(ax + tx * 5, ay + ty * 5);
      mapCtx.lineTo(ax - tx * 4 - ty * 4.2, ay - ty * 4 + tx * 4.2);
      mapCtx.lineTo(ax - tx * 4 + ty * 4.2, ay - ty * 4 - tx * 4.2);
      mapCtx.closePath();
      mapCtx.fill();
      mapCtx.restore();
    }
    function markValid(arr, ts) {
      if (!arr || arr.length < 2) return false;
      var b = atTs(arr, ts) || lastPt(arr);
      if (!b) return false;
      var a = atTs(arr, b.ts_ms - 20000) || atTs(arr, b.ts_ms - 8000);
      if (!a) return false;
      return distM(a, b) <= 8;
    }
    function stillEnough(arr, ts) {
      var b = atTs(arr, ts) || lastPt(arr);
      if (!b) return false;
      var a = atTs(arr, b.ts_ms - 20000) || atTs(arr, b.ts_ms - 8000);
      if (!a) return true;
      return distM(a, b) <= 20;
    }
    function markTravelM(arr) {
      if (!arr || arr.length < 2) return 0;
      return distM(arr[0], arr[arr.length - 1]);
    }
    function markClustered(k, ts) {
      var pos = atTs(hist.marks[k], ts);
      if (!pos) return true;
      var travel = markTravelM(hist.marks[k]);
      var keys = Object.keys(hist.marks);
      for (var i = 0; i < keys.length; i++) {
        var o = keys[i];
        if (o === k) continue;
        if (!markValid(hist.marks[o], ts)) continue;
        var op = atTs(hist.marks[o], ts);
        if (op && distM(pos, op) < 80 && markTravelM(hist.marks[o]) < travel - 40) return true;
      }
      return false;
    }
    function trailMoving(arr, ts) {
      return !stillEnough(arr, ts);
    }
    function angDiffDeg(a, b) {
      var d = (b - a) % 360;
      if (d > 180) d -= 360;
      if (d < -180) d += 360;
      return d;
    }
    function bearingDeg(lat1, lon1, lat2, lon2) {
      var p1 = lat1 * Math.PI / 180;
      var p2 = lat2 * Math.PI / 180;
      var dl = (lon2 - lon1) * Math.PI / 180;
      var x = Math.sin(dl) * Math.cos(p2);
      var y = Math.cos(p1) * Math.sin(p2) - Math.sin(p1) * Math.cos(p2) * Math.cos(dl);
      return (Math.atan2(x, y) * 180 / Math.PI + 360) % 360;
    }
    function roundingCandidates(pts, markTrail, afterTs, enterM) {
      enterM = enterM || 80;
      var leaveExtra = 8;
      var gapInbound = 15000;
      if (!pts || !markTrail || !markTrail.length) return [];
      var series = [];
      var prevTs = null;
      var i;
      for (i = 0; i < pts.length; i++) {
        var p = pts[i];
        if (afterTs != null && p.ts_ms < afterTs) continue;
        var mk = atTs(markTrail, p.ts_ms);
        if (!mk) continue;
        series.push({ p: p, d: distM(p, mk), gap: prevTs == null ? null : p.ts_ms - prevTs });
        prevTs = p.ts_ms;
      }
      var out = [];
      i = 0;
      var n = series.length;
      while (i < n) {
        var d = series[i].d;
        p = series[i].p;
        var gap = series[i].gap;
        if (d > enterM) { i += 1; continue; }
        var inbound = gap == null || gap >= gapInbound;
        if (!inbound) {
          var k = i - 1;
          while (k >= 0 && (p.ts_ms - series[k].p.ts_ms) <= 180000) {
            if (series[k].d >= enterM) { inbound = true; break; }
            k -= 1;
          }
        }
        if (p.hdg != null && !inbound) {
          mk = atTs(markTrail, p.ts_ms);
          if (mk) {
            var brg = bearingDeg(p.lat, p.lon, mk.lat, mk.lon);
            if (Math.abs(angDiffDeg(p.hdg, brg)) <= 95) inbound = true;
          }
        }
        var bestD = d;
        var bestP = p;
        var j = i;
        var left = false;
        while (j < n && (series[j].p.ts_ms - p.ts_ms) < 180000) {
          var dj = series[j].d;
          if (dj < bestD) { bestD = dj; bestP = series[j].p; }
          if (dj >= bestD + leaveExtra) { left = true; break; }
          j += 1;
        }
        if (!left && inbound && bestD <= 40 && j >= n) left = true;
        if (inbound && left && bestD <= enterM) {
          out.push(bestP.ts_ms);
          var skipUntil = bestP.ts_ms + 120000;
          while (i < n && series[i].p.ts_ms < skipUntil) i += 1;
          continue;
        }
        i += 1;
      }
      return out;
    }
    function boatHdg(pts) {
      var pos = lastPt(pts);
      if (!pos) return null;
      if (pos.hdg != null && pos.hdg !== "") return Number(pos.hdg);
      if (pts && pts.length >= 2) {
        var prev = pts[pts.length - 2];
        if (prev && prev.lat != null) return bearingDeg(prev.lat, prev.lon, pos.lat, pos.lon);
      }
      return null;
    }
    function onExitSide(pos, mark, next) {
      if (!pos || !mark || !next) return false;
      var a = enuOf(mark, next);
      var b = enuOf(mark, pos);
      return a.e * b.e + a.n * b.n > 0;
    }
    function leavingMark(pts, mark, next) {
      var pos = lastPt(pts);
      if (!pos || !mark || !next) return false;
      var d = distM(pos, mark);
      if (d < 45) return false;
      if (!onExitSide(pos, mark, next)) return false;
      var hdg = boatHdg(pts);
      if (hdg != null && !isNaN(hdg)) {
        var toNext = bearingDeg(pos.lat, pos.lon, next.lat, next.lon);
        var toMark = bearingDeg(pos.lat, pos.lon, mark.lat, mark.lon);
        if (Math.abs(angDiffDeg(hdg, toNext)) <= 90) return true;
        if (Math.abs(angDiffDeg(hdg, toMark)) >= 95) return true;
        return false;
      }
      if (pts.length >= 2) {
        return d > distM(pts[pts.length - 2], mark) + 6;
      }
      return false;
    }
    function closestAfter(pts, markTrail, afterTs) {
      var bestTs = null;
      var bestD = 1e9;
      var i;
      if (!pts || !markTrail) return { ts: null, d: bestD };
      for (i = 0; i < pts.length; i++) {
        var p = pts[i];
        if (afterTs != null && p.ts_ms < afterTs) continue;
        var mk = atTs(markTrail, p.ts_ms);
        if (!mk) continue;
        var d = distM(p, mk);
        if (d < bestD) {
          bestD = d;
          bestTs = p.ts_ms;
        }
      }
      return { ts: bestTs, d: bestD };
    }
    function trailForPass(id) {
      return id.indexOf("PIN") === 0 ? hist.pin : hist.marks["1"];
    }
    function m1Separated(ts) {
      var m1 = atTs(hist.marks["1"], ts) || lastPt(hist.marks["1"]);
      var pin = atTs(hist.pin, ts) || lastPt(hist.pin);
      if (!m1 || !pin) return false;
      return distM(m1, pin) >= 250;
    }
    function firstRounding(pts, markTrail, afterTs, needM1Sep) {
      if (afterTs == null || !pts || !markTrail || !markTrail.length) return null;
      var vs = roundingCandidates(pts, markTrail, afterTs, 80);
      var i;
      for (i = 0; i < vs.length; i++) {
        var t = vs[i];
        if (!stillEnough(markTrail, t)) continue;
        if (needM1Sep && !m1Separated(t)) continue;
        return t;
      }
      return null;
    }
    function collectLineHits(pts, geom, fromTs, toTs) {
      var hits = [];
      var prev = null;
      var i;
      for (i = 0; i < pts.length; i++) {
        var p = pts[i];
        if (fromTs != null && p.ts_ms < fromTs) continue;
        if (toTs != null && p.ts_ms > toTs) break;
        var sg = geom.signed(p.lat, p.lon);
        if (prev) {
          var on = (sg.along >= -80 && sg.along <= geom.len + 80) || (prev.along >= -80 && prev.along <= geom.len + 80);
          if (on) {
            if (prev.d > 0 && sg.d <= 0) {
              var frac = prev.d === sg.d ? 1 : prev.d / (prev.d - sg.d);
              hits.push({ t: Math.round(prev.ts + (p.ts_ms - prev.ts) * frac), kind: "enter" });
            } else if (prev.d <= 0 && sg.d > 0) {
              var frac = sg.d === prev.d ? 1 : (-prev.d) / (sg.d - prev.d);
              hits.push({ t: Math.round(prev.ts + (p.ts_ms - prev.ts) * frac), kind: "exit" });
            }
          }
        }
        prev = { d: sg.d, ts: p.ts_ms, along: sg.along };
      }
      return hits;
    }
    function courseEnters(pts, geom, fromTs, toTs) {
      var hits = [];
      var prev = null;
      var i;
      if (!pts || !geom) return hits;
      for (i = 0; i < pts.length; i++) {
        var p = pts[i];
        if (fromTs != null && p.ts_ms < fromTs) continue;
        if (toTs != null && p.ts_ms > toTs) break;
        var sg = geom.signed(p.lat, p.lon);
        if (prev && prev.d > 0 && sg.d <= 0) {
          var frac = prev.d === sg.d ? 1 : prev.d / (prev.d - sg.d);
          var t = Math.round(prev.ts + (p.ts_ms - prev.ts) * frac);
          var along = prev.along + (sg.along - prev.along) * frac;
          if (along >= -80 && along <= geom.len + 80) hits.push(t);
        }
        prev = { d: sg.d, along: sg.along, ts: p.ts_ms };
      }
      return hits;
    }
    function liveStartGeom() {
      var pin = gunTs ? atTs(hist.pin, gunTs) : lastPt(hist.pin);
      var rc = gunTs ? atTs(hist.rc, gunTs) : lastPt(hist.rc);
      if (!pin || !rc) return null;
      var base = lineGeom(pin, rc, null);
      if (!base) return null;
      var ds = [];
      Object.keys(hist.boats).forEach(function (sail) {
        var pts = hist.boats[sail] || [];
        var p = gunTs ? atTs(pts, gunTs) : lastPt(pts);
        if (!p) return;
        ds.push(base.signed(p.lat, p.lon).d);
      });
      ds.sort(function (a, b) { return a - b; });
      var flip = ds.length ? ds[Math.floor(ds.length / 2)] < 0 : false;
      return {
        len: base.len,
        signed: function (lat, lon) {
          var s = base.signed(lat, lon);
          if (flip) s.d = -s.d;
          return s;
        }
      };
    }
    function packedStartOf(sail) {
      if (!sail || !packedStarts) return null;
      if (packedStarts[sail]) return packedStarts[sail];
      function n(s) { return String(s || "").toUpperCase().replace(/\s+/g, ""); }
      var want = n(sail);
      var keys = Object.keys(packedStarts);
      var i, kn;
      for (i = 0; i < keys.length; i++) {
        kn = n(keys[i]);
        if (kn === want) return packedStarts[keys[i]];
      }
      var id = identity[sail] || {};
      var alts = [id.mapClub, id.clubRaw, id.club].map(n).filter(Boolean);
      for (i = 0; i < keys.length; i++) {
        kn = n(keys[i]);
        if (alts.indexOf(kn) >= 0) return packedStarts[keys[i]];
      }
      var academy = want.indexOf("ACADEMY") >= 0 || want === "RCYCA" || alts.indexOf("RCYCA") >= 0 || alts.some(function (t) { return t.indexOf("ACADEMY") >= 0; });
      if (academy) {
        for (i = 0; i < keys.length; i++) {
          kn = n(keys[i]);
          if (kn.indexOf("ACADEMY") >= 0 || kn === "RCYCA") return packedStarts[keys[i]];
        }
      }
      return null;
    }
    function startTsForSail(sail, pts, geom) {
      if (!geom || !gunTs || !pts || pts.length < 2) return null;
      var packed = packedStartOf(sail);
      if (packed && packed.st_ms != null) return Number(packed.st_ms);
      var ocs = liveOcsOn(sail);
      var hits = courseEnters(pts, geom, ocs ? gunTs - 90000 : gunTs - 5000, gunTs + 180000);
      if (ocs) return hits.length >= 2 ? hits[1] : null;
      var i;
      for (i = 0; i < hits.length; i++) {
        if (hits[i] >= gunTs - 500) return hits[i];
      }
      return null;
    }
    var packedStarts = {};
    var lockedSt = {};
    var lockedPass = {};
    function persistSt() {
      if (!gunTs) return;
      try { sessionStorage.setItem("lipton-live-st-v3-" + gunTs, JSON.stringify(lockedSt)); } catch (e2) {}
    }
    function loadSt() {
      if (!gunTs) return;
      try {
        var raw = sessionStorage.getItem("lipton-live-st-v3-" + gunTs);
        if (raw) {
          var parsed = JSON.parse(raw);
          if (parsed && typeof parsed === "object") lockedSt = parsed;
        }
      } catch (e3) {}
    }
    function detectLivePasses() {
      passTs = { ST: {}, M1: {}, PIN: {}, M1b: {}, PINb: {}, M1c: {}, FIN: {} };
      var pinNow = lastPt(hist.pin);
      var rcNow = lastPt(hist.rc);
      var pinGun = gunTs ? atTs(hist.pin, gunTs) : null;
      var rcGun = gunTs ? atTs(hist.rc, gunTs) : null;
      var pin = pinGun || pinNow;
      var rc = rcGun || rcNow;
      var m1now = lastPt(hist.marks["1"]);
      var geom = liveStartGeom() || lineGeom(pin, rc, stillEnough(hist.marks["1"], playTs) ? m1now : null);
      Object.keys(hist.boats).forEach(function (sail) {
        var pts = hist.boats[sail] || [];
        var st = startTsForSail(sail, pts, geom);
        if (st != null) {
          lockedSt[sail] = st;
        } else if (lockedSt[sail] != null && gunTs && lockedSt[sail] <= gunTs + 4 * 60 * 1000) {
          st = lockedSt[sail];
        } else {
          delete lockedSt[sail];
        }
        if (st != null) passTs.ST[sail] = st;
        if (!lockedPass[sail]) lockedPass[sail] = {};
        var lock = lockedPass[sail];
        var afterSt = st != null ? st + 6000 : (gunTs ? gunTs + 6000 : 0);
        var m1t = firstRounding(pts, hist.marks["1"], afterSt, true);
        if (m1t != null && lock.M1 == null) lock.M1 = m1t;
        if (lock.M1 && !m1Separated(lock.M1)) delete lock.M1;
        var pinT = lock.M1 ? firstRounding(pts, hist.pin, lock.M1 + 45000, false) : null;
        if (pinT != null && lock.PIN == null) lock.PIN = pinT;
        if (lock.PIN && !lock.M1) delete lock.PIN;
        var m1bT = lock.PIN ? firstRounding(pts, hist.marks["1"], lock.PIN + 45000, true) : null;
        if (m1bT != null && lock.M1b == null) lock.M1b = m1bT;
        if (lock.M1b && lock.PIN && lock.M1b < lock.PIN + 40000) delete lock.M1b;
        var pinbT = lock.M1b ? firstRounding(pts, hist.pin, lock.M1b + 45000, false) : null;
        if (pinbT != null && lock.PINb == null) lock.PINb = pinbT;
        if (lock.PINb && !lock.M1b) delete lock.PINb;
        if (lock.PINb && pinNow && lastPt(pts) && distM(lastPt(pts), pinNow) > 150 && lock.M1b && lock.PINb < lock.M1b) delete lock.PINb;
        var m1cT = lock.PINb ? firstRounding(pts, hist.marks["1"], lock.PINb + 45000, true) : null;
        if (m1cT != null && lock.M1c == null) lock.M1c = m1cT;
        if (lock.M1c && geom) {
          var finHits = courseEnters(pts, geom, lock.M1c + 40000, null);
          var pinAt = pinNow;
          var fi;
          for (fi = 0; fi < finHits.length; fi++) {
            var ft = finHits[fi];
            var fp = atTs(pts, ft) || lastPt(pts);
            if (!fp) continue;
            var alongOk = true;
            var sg = geom.signed(fp.lat, fp.lon);
            if (sg && (sg.along < 20 || sg.along > geom.len - 20)) alongOk = false;
            if (pinAt && distM(fp, pinAt) < 28) alongOk = false;
            if (alongOk) {
              if (lock.FIN == null) lock.FIN = ft;
              break;
            }
          }
        }
        delete lock.PINc;
        delete lock.M1d;
        delete lock.PINd;
        Object.keys(lock).forEach(function (id) {
          if (passTs[id]) passTs[id][sail] = lock[id];
        });
      });
      persistSt();
      var startMid = (pin && rc)
        ? { lat: (pin.lat + rc.lat) / 2, lon: (pin.lon + rc.lon) / 2 }
        : pin;
      roundArr.M1 = voteRound(hist.marks["1"], passTs.M1, 25000) || defaultPortSpec(m1now, startMid);
      roundArr.PIN = voteRound(hist.pin, passTs.PIN, 28000) || defaultPortSpec(pinNow, m1now || startMid);
    }
    function rankMap(id) {
      return Object.keys(passTs[id] || {}).sort(function (a, b) {
        return passTs[id][a] - passTs[id][b];
      }).reduce(function (m, s, i) { m[s] = i + 1; return m; }, {});
    }
    function livePassAt(sail, id) {
      var t = passTs[id] && passTs[id][sail];
      if (t == null) return null;
      var cut = atLive ? Date.now() + 4000 : playTs;
      return t <= cut ? t : null;
    }
    function liveMapBadge(sail) {
      var last = -1;
      for (var i = 0; i < PASS_ORDER.length; i++) {
        if (livePassAt(sail, PASS_ORDER[i]) != null) last = i;
      }
      var stR = rankMap("ST");
      var lastId = last >= 0 ? PASS_ORDER[last] : null;
      var place = lastId ? rankMap(lastId)[sail] : null;
      if (place == null) place = stR[sail] || null;
      var leg = null;
      var total = null;
      if (last > 0 && place != null) {
        var prevId = PASS_ORDER[last - 1];
        var prevR = rankMap(prevId)[sail];
        if (prevR != null) leg = prevR - place;
        if (stR[sail] != null) total = stR[sail] - place;
      }
      return {
        place: place,
        pending: liveOcsPending(sail),
        onMark: last > 0,
        leg: leg,
        total: total
      };
    }
    var wrapEl = document.getElementById("lipton-dev-table-wrap");
    var tbody = document.getElementById("lipton-dev-tbody");
    var headRow = document.getElementById("lipton-dev-thead-row");
    var lastLiveTableKey = "";
    if (wrapEl) wrapEl.hidden = false;
    function liveIdent(sail) {
      if (identity[sail]) return identity[sail];
      var keys = Object.keys(identity);
      var i;
      for (i = 0; i < keys.length; i++) {
        var id = identity[keys[i]] || {};
        if (id.mapClub === sail || id.club === sail || id.clubRaw === sail) return id;
      }
      return {};
    }
    function liveOcsOn(sail) {
      var packed = packedStartOf(sail);
      if (packed && typeof packed.ocs === "boolean") return packed.ocs === true;
      var id = liveIdent(sail);
      var self = [sail, id.mapClub, id.clubRaw].map(function (x) {
        return String(x || "").toUpperCase().replace(/\s+/g, "");
      }).filter(Boolean);
      var academy = self.indexOf("RCYCA") >= 0 || self.some(function (t) { return t.indexOf("ACADEMY") >= 0; });
      var i;
      for (i = 0; i < liveOcs.length; i++) {
        var o = String(liveOcs[i] || "").toUpperCase().replace(/\s+/g, "");
        if (!o) continue;
        if (academy && o === "RCYC") continue;
        if (self.indexOf(o) >= 0) return true;
      }
      return false;
    }
    function liveOcsPending(sail) {
      if (!liveOcsOn(sail)) return false;
      if (livePassAt(sail, "ST") != null) return false;
      var marks = ["M1", "PIN", "M1b", "PINb", "M1c", "FIN"];
      var i;
      for (i = 0; i < marks.length; i++) {
        if (livePassAt(sail, marks[i]) != null) return false;
      }
      return true;
    }
    function fmtBehindFirst(t, first) {
      if (t == null || first == null) return "";
      var sec = (t - first) / 1000;
      if (sec <= -0.05) return sec.toFixed(1);
      if (sec < 0.05) return "0.0";
      return "+" + sec.toFixed(1);
    }
    function liveBoatIcon(sail, rank) {
      var fill = LIVE_BOAT_COLORS[sail] || "#94a3b8";
      var label = rank != null ? String(rank) : "";
      return "<svg class=\"lipton-boat-dot\" viewBox=\"0 0 24 24\" aria-hidden=\"true\"><circle cx=\"12\" cy=\"13.2\" r=\"8.1\" fill=\"" + fill + "\" stroke=\"#fff\" stroke-width=\"1.5\"/><polygon points=\"12,3 15.8,8.4 8.2,8.4\" fill=\"" + fill + "\" stroke=\"#fff\" stroke-width=\"1.1\"/><text x=\"12\" y=\"16\" text-anchor=\"middle\" fill=\"#fff\" font-size=\"8\" font-weight=\"800\">" + esc(label) + "</text></svg>";
    }
    function deltaSpan(gained) {
      if (gained == null) return "";
      var n, cls, label, tri;
      if (gained > 0) { n = String(gained); cls = "place-delta--up"; label = "Gained " + gained; tri = "up"; }
      else if (gained < 0) { n = String(-gained); cls = "place-delta--down"; label = "Lost " + n; tri = "down"; }
      else { n = "0"; cls = "place-delta--same"; label = "No change"; tri = "same"; }
      return "<span class=\"place-delta " + cls + "\" title=\"" + label + "\" aria-label=\"" + label + "\"><i class=\"ld-tri ld-tri--" + tri + "\" aria-hidden=\"true\"></i>" + n + "</span>";
    }
    function usedPassIds() {
      var out = [];
      PASS_ORDER.forEach(function (id) {
        var any = Object.keys(passTs[id] || {}).some(function (s) { return livePassAt(s, id) != null; });
        if (any) out.push(id);
      });
      return out;
    }
    function fillHoldHead() {
      if (!headRow) return;
      headRow.innerHTML = "<th class=\"rank-col\">Rank</th><th class=\"wc-meta-col\">Bow</th><th class=\"boat-name-col\">Boat</th><th class=\"club-col\">Club</th><th class=\"timer-col\" title=\"Start\"><span class=\"ld-mark-lab\">ST</span></th>";
    }
    function renderHoldOrArmedTable() {
      if (!tbody) return;
      if (wrapEl) wrapEl.hidden = false;
      fillHoldHead();
      var sails;
      if (devHoldR9) {
        sails = R9_FINISH_ORDER.slice();
        Object.keys(identity).forEach(function (s) {
          if (sails.indexOf(s) < 0) sails.push(s);
        });
        sails = sails.slice(0, 17);
      } else {
        sails = Object.keys(identity);
        if (!sails.length) sails = R9_FINISH_ORDER.slice();
        sails.sort(function (a, b) {
          var ba = liveIdent(a).bow;
          var bb = liveIdent(b).bow;
          if (ba != null && bb != null && Number(ba) !== Number(bb)) return Number(ba) - Number(bb);
          return String(a).localeCompare(String(b));
        });
      }
      var key = (devHoldR9 ? "hold9" : "armed10") + "|" + sails.join(",");
      if (key === lastLiveTableKey) return;
      lastLiveTableKey = key;
      var html = "";
      sails.forEach(function (sail, i) {
        var id = liveIdent(sail);
        var rank = devHoldR9 ? (i + 1) : "";
        var medal = "";
        if (devHoldR9) {
          if (rank === 1) medal = " medal-gold";
          else if (rank === 2) medal = " medal-silver";
          else if (rank === 3) medal = " medal-bronze";
        }
        html += "<tr class=\"" + medal + "\" data-boat=\"" + esc(sail) + "\">";
        html += "<td class=\"rank-col\">" + liveBoatIcon(sail, rank || null) + "</td>";
        html += "<td class=\"wc-meta-col\">" + (id.bow != null ? esc(id.bow) : "") + "</td>";
        html += "<td class=\"boat-name-col\">" + (id.nameInner || esc(id.title || sail)) + "</td>";
        html += "<td class=\"club-col\">" + esc(id.mapClub || id.club || "") + "</td>";
        html += "<td class=\"timer-col\"></td>";
        html += "</tr>";
      });
      tbody.innerHTML = html;
    }
    function syncDevRacePhase(data) {
      data = data || snap || {};
      var n = Number(data.race_number || liveRaceN || 0) || 0;
      var d = (data.delta_ms != null && data.delta_ms !== "") ? Number(data.delta_ms) : null;
      if (d == null && data.gun_ts_ms != null) d = Date.now() - Number(data.gun_ts_ms);
      var isArmed = n === 10 && (!!data.armed || (d != null && d < 0) || data.sign === "T-");
      var isLive10 = n === 10 && !isArmed && (d != null && d >= 0);
      devArmed = isArmed;
      devLiveR10 = isLive10;
      devHoldR9 = !isArmed && !isLive10;
      if (devHoldR9) setRaceTableLabel(9, true);
      else if (devArmed) setRaceTableLabel(10, true, "ARMED");
      else setRaceTableLabel(10, true, "LIVE");
    }
    function fillLiveHead(used) {
      if (!headRow) return;
      var html = "<th class=\"rank-col\">Rank</th><th class=\"wc-meta-col\">Bow</th><th class=\"boat-name-col\">Boat</th><th class=\"club-col\">Club</th>";
      used.forEach(function (id, i) {
        var lab = PASS_LAB[id] || id;
        var prevLab = i > 0 ? (PASS_LAB[used[i - 1]] || used[i - 1]) : "Start";
        if (i > 0) html += "<th class=\"place-delta-col\" title=\"Places gained or lost " + prevLab + " → " + lab + "\">±</th>";
        html += "<th class=\"timer-col\" title=\"" + (id === "ST" ? "Start" : prevLab + " → " + lab) + "\"><span class=\"ld-mark-lab\">" + lab + "</span></th>";
      });
      if (used.length > 1) {
        html += "<th class=\"place-delta-col ld-overall-head\" title=\"Overall places vs start\"><span class=\"ld-fin-legend\" aria-hidden=\"true\"><i class=\"ld-tri ld-tri--up\"></i><i class=\"ld-tri ld-tri--down\"></i></span></th>";
      }
      headRow.innerHTML = html;
    }
    function renderLiveTable() {
      if (!tbody) return;
      if (wrapEl) wrapEl.hidden = false;
      if (devHoldR9 || devArmed) {
        renderHoldOrArmedTable();
        return;
      }
      var raceOver = !!(snap && (snap.holding_last || /finish/i.test(String(snap.stage || ""))));
      var used = usedPassIds();
      var ranks = {};
      PASS_ORDER.forEach(function (id) { ranks[id] = rankMap(id); });
      var firstSt = null;
      Object.keys(passTs.ST).forEach(function (s) {
        if (liveOcsOn(s)) return;
        var t = livePassAt(s, "ST");
        if (t == null) return;
        if (firstSt == null || t < firstSt) firstSt = t;
      });
      var rowSails = Object.keys(hist.boats);
      if (!rowSails.length) rowSails = Object.keys(identity);
      var rows = rowSails.map(function (sail) {
        var times = {};
        var far = 0;
        var farTs = null;
        PASS_ORDER.forEach(function (id, i) {
          var t = livePassAt(sail, id);
          times[id] = t;
          if (t != null) { far = i + 1; farTs = t; }
        });
        var pts = hist.boats[sail] || [];
        var m1 = lastPt(hist.marks["1"]);
        var pinPt = lastPt(hist.pin);
        if (!raceOver && far === 3 && leavingMark(pts, m1, pinPt)) {
          far = 4;
          farTs = null;
        }
        if (times.FIN != null) {
          far = 8;
          farTs = times.FIN;
        } else if (!raceOver && times.M1c != null) {
          var here = lastPt(pts);
          if (here && m1 && distM(here, m1) > 55) {
            far = 7;
            farTs = null;
          }
        }
        return { sail: sail, times: times, far: far, farTs: farTs };
      });
      function distToFinishLine(pos) {
        var pin = lastPt(hist.pin);
        var rc = lastPt(hist.rc);
        if (!pos || !pin || !rc) return 9e9;
        var R = 6371000;
        var cos = Math.cos(((pin.lat + rc.lat) / 2) * Math.PI / 180);
        function xyOf(p) {
          return {
            x: (p.lon - pin.lon) * Math.PI / 180 * cos * R,
            y: (p.lat - pin.lat) * Math.PI / 180 * R
          };
        }
        var a = xyOf(pin);
        var b = xyOf(rc);
        var p = xyOf(pos);
        var vx = b.x - a.x;
        var vy = b.y - a.y;
        var len2 = vx * vx + vy * vy || 1;
        var t = ((p.x - a.x) * vx + (p.y - a.y) * vy) / len2;
        if (t < 0) t = 0;
        if (t > 1) t = 1;
        return Math.hypot(p.x - a.x - t * vx, p.y - a.y - t * vy);
      }
      function distNext(sail, far) {
        var pos = lastPt(hist.boats[sail]);
        if (!pos) return 9e9;
        if (far >= 7) return distToFinishLine(pos);
        var mk = (far <= 1 || far === 3 || far === 5) ? lastPt(hist.marks["1"]) : lastPt(hist.pin);
        if (!mk) return 9e9;
        return distM(pos, mk);
      }
      rows.sort(function (a, b) {
        if (b.far !== a.far) return b.far - a.far;
        if (a.farTs != null && b.farTs != null && a.farTs !== b.farTs) return a.farTs - b.farTs;
        if (a.farTs != null && b.farTs == null) return -1;
        if (b.farTs != null && a.farTs == null) return 1;
        if (raceOver) return String(a.sail).localeCompare(String(b.sail));
        return distNext(a.sail, a.far) - distNext(b.sail, b.far);
      });
      rows.forEach(function (r, i) { r.rank = i + 1; });
      var key = used.join(",") + "|" + rows.map(function (r) {
        var distBit = raceOver ? "x" : String(Math.round(distNext(r.sail, r.far) / 8));
        return r.sail + ":" + r.rank + ":" + r.far + ":" + distBit + ":" + PASS_ORDER.map(function (id) { return r.times[id] || ""; }).join(":");
      }).join("|");
      if (key === lastLiveTableKey) return;
      lastLiveTableKey = key;
      fillLiveHead(used);
      var showOverall = used.length > 1;
      var html = "";
      rows.forEach(function (r) {
        var id = liveIdent(r.sail);
        var ocs = liveOcsPending(r.sail);
        var medal = "";
        if (r.rank === 1) medal = " medal-gold";
        else if (r.rank === 2) medal = " medal-silver";
        else if (r.rank === 3) medal = " medal-bronze";
        html += "<tr class=\"" + medal + (ocs ? " ocs-pending" : "") + "\" data-boat=\"" + esc(r.sail) + "\">";
        html += "<td class=\"rank-col\">" + liveBoatIcon(r.sail, r.rank) + "</td>";
        html += "<td class=\"wc-meta-col\">" + (id.bow != null ? esc(id.bow) : "") + "</td>";
        html += "<td class=\"boat-name-col\">" + (id.nameInner || esc(id.title || r.sail)) + "</td>";
        html += "<td class=\"club-col\">" + esc(id.mapClub || id.club || "") + "</td>";
        used.forEach(function (pid, i) {
          if (i > 0) {
            var prev = used[i - 1];
            var d = (r.times[prev] && r.times[pid] && ranks[prev][r.sail] && ranks[pid][r.sail]) ? (ranks[prev][r.sail] - ranks[pid][r.sail]) : null;
            html += "<td class=\"place-delta-col\">" + deltaSpan(d) + "</td>";
          }
          var cell = "";
          if (pid === "ST") {
            if (r.times.ST == null) cell = liveOcsOn(r.sail) ? "OCS" : "";
            else {
              var gap = fmtBehindFirst(r.times.ST, firstSt);
              cell = liveOcsOn(r.sail) ? ("OCS " + gap) : gap;
            }
          }
          else if (r.times[pid]) {
            var prevT = null;
            for (var k = i - 1; k >= 0; k--) {
              if (r.times[used[k]]) { prevT = r.times[used[k]]; break; }
            }
            if (prevT) cell = fmtClock(r.times[pid] - prevT);
            else if (r.times.ST) cell = fmtClock(r.times[pid] - r.times.ST);
            else if (gunTs) cell = fmtClock(r.times[pid] - gunTs);
          }
          html += "<td class=\"timer-col\">" + cell + "</td>";
        });
        if (showOverall) {
          var lastId = null;
          for (var p = used.length - 1; p >= 0; p--) {
            if (used[p] !== "ST" && r.times[used[p]] != null) { lastId = used[p]; break; }
          }
          var overall = (lastId && ranks.ST[r.sail] && ranks[lastId][r.sail]) ? (ranks.ST[r.sail] - ranks[lastId][r.sail]) : null;
          html += "<td class=\"place-delta-col\">" + deltaSpan(overall) + "</td>";
        }
        html += "</tr>";
      });
      tbody.innerHTML = html;
    }
    function applySnap(data) {
      if (!data) return;
      var incomingN = Number(data.race_number || 0) || 0;
      var incomingGun = data.gun_ts_ms != null ? Number(data.gun_ts_ms) : null;
      var newRaceGun = incomingGun && gunTs && incomingGun !== gunTs;
      if (gunTs && liveRaceN && incomingN !== 10 && (data.waiting || !incomingGun) && !newRaceGun) {
        data = Object.assign({}, data, {
          waiting: false,
          gun_ts_ms: gunTs,
          race_number: liveRaceN
        });
      }
      if (!data.ok && !(data.boats && Object.keys(data.boats).length)) return;
      var n = incomingN || liveRaceN;
      if (n && liveRaceN && n !== liveRaceN && !newRaceGun && incomingN !== 10) n = liveRaceN;
      if (n && liveRaceN && n !== liveRaceN && newRaceGun) {
        hist = { boats: {}, marks: {}, pin: [], rc: [] };
        loadedHistory = false;
        catchupOk = false;
        lockedSt = {};
        lockedPass = {};
        gunTs = null;
        didFit = false;
      }
      liveRaceN = n || liveRaceN;
      syncDevRacePhase(data);
      if (data.holding_last || /finish/i.test(String(data.stage || ""))) {
        liveHeldN = Number(data.race_number || liveRaceN || 0) || liveHeldN;
      } else {
        liveHeldN = 0;
      }
      renderRaceBoxes(raceMeta);
      if (Array.isArray(data.ocs)) liveOcs = data.ocs.slice();
      if (data.clock_lag_ms != null && Number(data.clock_lag_ms) < 5000) {
        LIVE_CLOCK_LAG_MS = Number(data.clock_lag_ms);
      } else {
        LIVE_CLOCK_LAG_MS = 2000;
      }
      snap = data;
      if (data.waiting && !data.gun_ts_ms && !gunTs) gunTs = null;
      else if (data.gun_ts_ms) {
        var nextGun = Number(data.gun_ts_ms);
        if (nextGun !== gunTs) {
          gunTs = nextGun;
          lockedSt = {};
          loadSt();
        } else {
          gunTs = nextGun;
        }
      }
      Object.keys(data.boats || {}).forEach(function (sail) {
        var b = data.boats[sail];
        hist.boats[sail] = mergeTrail(hist.boats[sail] || [], b.trail && b.trail.length ? b.trail : [b]);
      });
      Object.keys(data.marks || {}).forEach(function (k) {
        var m = data.marks[k];
        hist.marks[k] = mergeTrail(hist.marks[k] || [], m.trail && m.trail.length ? m.trail : [m]);
      });
      if (data.pin) hist.pin = mergeTrail(hist.pin, data.pin.trail && data.pin.trail.length ? data.pin.trail : [data.pin]);
      if (data.committee) hist.rc = mergeTrail(hist.rc, data.committee.trail && data.committee.trail.length ? data.committee.trail : [data.committee]);
      paintClock();
      syncScrub();
      var label = "";
      if (data.race_number) label = "RACE " + data.race_number;
      if (nameEl) {
        nameEl.textContent = label;
        hud.classList.toggle("is-nameless", !label);
      }
      if (!didFit && pinReady()) {
        fitLive();
        didFit = true;
      }
      maybeDetect();
    }
    function pinReady() {
      return hist.pin.length && hist.rc.length && Object.keys(hist.boats).length;
    }
    var lastDetectAt = 0;
    function maybeDetect() {
      var now = Date.now();
      if (now - lastDetectAt < 100) return;
      lastDetectAt = now;
      detectLivePasses();
      renderLiveTable();
    }
    var pollInFlight = false;
    var catchupInFlight = false;
    var catchupOk = false;
    var lastCatchupAt = 0;
    var CATCHUP_LAG_MS = 2000;
    function boatsFromGun() {
      if (!gunTs) return 0;
      var n = 0;
      var sails = Object.keys(hist.boats);
      var i;
      for (i = 0; i < sails.length; i++) {
        var t = hist.boats[sails[i]];
        if (t && t.length && t[0].ts_ms <= gunTs + 15000) n += 1;
      }
      return n;
    }
    function stCount() {
      var n = 0;
      Object.keys(hist.boats).forEach(function (s) {
        if ((passTs.ST && passTs.ST[s] != null) || lockedSt[s] != null) n += 1;
      });
      return n;
    }
    function needCatchup() {
      if (catchupOk) return false;
      if (!gunTs || (snap && snap.waiting && !snap.gun_ts_ms)) return false;
      var now = Date.now();
      if (now < gunTs + CATCHUP_LAG_MS) return false;
      if (now - lastCatchupAt < CATCHUP_LAG_MS) return false;
      return true;
    }
    function poll() {
      if (pollInFlight) return;
      pollInFlight = true;
      fetch("/api/lipton-dev/live", { cache: "no-store" })
        .then(function (res) { return res.json(); })
        .then(applySnap)
        .catch(function () {})
        .then(function () { pollInFlight = false; });
    }
    function pollCatchup() {
      if (catchupInFlight || !needCatchup() || !liveRaceN) return;
      catchupInFlight = true;
      lastCatchupAt = Date.now();
      fetch("/js/lipton-dev-live-history.json?v=" + Date.now(), { cache: "no-store" })
        .then(function (res) { return res.ok ? res.json() : null; })
        .then(function (data) {
          if (!data || !data.boats) return;
          applySnap(data);
          if (boatsFromGun() >= 12) {
            catchupOk = true;
            loadedHistory = true;
          }
        })
        .catch(function () {})
        .then(function () { catchupInFlight = false; });
    }
    function pollStarts() {
      fetch("/js/lipton-dev-live-starts.json?v=" + Date.now(), { cache: "no-store" })
        .then(function (res) { return res.ok ? res.json() : null; })
        .then(function (data) {
          if (!data || !data.starts) return;
          if (!gunTs) return;
          if (data.gun_ts_ms && Number(data.gun_ts_ms) !== Number(gunTs)) return;
          packedStarts = data.starts;
          Object.keys(packedStarts).forEach(function (sail) {
            var st = packedStarts[sail] && packedStarts[sail].st_ms;
            if (st != null) lockedSt[sail] = Number(st);
          });
          maybeDetect();
        })
        .catch(function () {});
    }
    fetch("/js/lipton-dev-replay.json?v=" + CACHE, { cache: "no-store" })
      .then(function (res) { return res.ok ? res.json() : null; })
      .then(function (data) {
        identity = (data && data.boats) || {};
        renderLiveTable();
      })
      .catch(function () { renderLiveTable(); });
    paintClock();
    renderLiveTable();
    poll();
    pollCatchup();
    pollStarts();
    function liveTick() {
      if (livePlaying && !atLive && !scrubbing) {
        var now = Date.now();
        playTs += (now - livePlayWall) * LIVE_REPLAY_RATE;
        livePlayWall = now;
        if (playTs >= liveNow()) {
          playTs = liveNow();
          livePlaying = false;
          atLive = true;
        }
      } else {
        livePlayWall = Date.now();
      }
      paintClock();
      tickLiveHorns();
      drawLiveMap();
      window.requestAnimationFrame(liveTick);
    }
    window.requestAnimationFrame(liveTick);
    setInterval(poll, 400);
    setInterval(pollCatchup, 2000);
    setInterval(pollStarts, 5000);
    window.addEventListener("resize", function () { drawLiveMap(); });
  }

  function start(data, trail, bootstrap, seriesFinishes, seriesOfficial) {
    seriesFinishes = seriesFinishes || {};
    seriesOfficial = seriesOfficial || null;
    var sailfish = {};
    if (window.__sailfishDev2 && typeof window.__sailfishDev2 === "object") {
      sailfish = window.__sailfishDev2;
    } else if (bootstrap && typeof window.applySailfishDev2 === "function") {
      try {
        sailfish = window.applySailfishDev2(bootstrap) || {};
      } catch (sfErr2) {
        console.warn("[dev2] sailfish start", sfErr2);
        sailfish = {};
      }
    }
    var PASSES = loadPasses(data);
    var BOATS = data.boats || {};
    var RACE_NO = Number(data.race_number || RACE_Q || 1);
    var GUN_TS = Number(data.gun_ts_ms);
    var PLAY_START_TS = GUN_TS - 5000;
    var START_LABEL_MS = 5 * 60 * 1000;
    var PLAY_END_TS = Number(data.play_end_ts_ms || data.end_ts_ms);
    var GRID_ORIGIN = trail.grid_start_ts_ms != null ? Number(trail.grid_start_ts_ms) : Number(trail.gun_ts_ms);
    var FINISH = asBoats(data.finish).sort(function (a, b) {
      return (a.ts || 0) - (b.ts || 0);
    });
    var FINISH_PLACE = {};
    FINISH.forEach(function (b, i) {
      if (b && b.boat) FINISH_PLACE[b.boat] = i + 1;
    });
    var FLEET_SZ = Object.keys(trail.boats || {}).length || Object.keys(BOATS).length || 17;
    var DNF_POINTS = FLEET_SZ + 1;
    /* Club / inter-club series: sum every prior race — no Olympic-style discard */
    var CLUB_SERIES = true;
    var SERIES_OFFICIAL = seriesOfficial;
    var PROTEST_MODE = "official";
    var PROTEST_META = (SERIES_OFFICIAL && SERIES_OFFICIAL.race_6_protests) || data.protests || null;
    var OFFICIAL_POINTS = data.official_points_r6 || data.official_points || null;
    var OFFICIAL_RACE_RANK = {};
    var PROTEST_FLAG_TS = null;
    var SERIES_CHECKSUM = { ok: null, reason: "" };
    var RETIRED = {};
    var RET_DETECT = {};
    function officialCodeForRace(rn, sail) {
      if (!SERIES_OFFICIAL || !SERIES_OFFICIAL.boats || !SERIES_OFFICIAL.boats[sail]) return null;
      var codes = SERIES_OFFICIAL.boats[sail].codes || {};
      return codes[String(rn)] || null;
    }
    function loadOfficialPointsForRace(rn) {
      var out = {};
      if (!SERIES_OFFICIAL || !SERIES_OFFICIAL.boats) return out;
      Object.keys(SERIES_OFFICIAL.boats).forEach(function (sail) {
        var p = officialPointsForRace(rn, sail);
        if (p != null) out[sail] = p;
      });
      return out;
    }
    function detectRetirements(trailData, finishList, playEnd) {
      var out = {};
      var finished = {};
      (finishList || []).forEach(function (f) {
        if (f && f.boat) finished[f.boat] = true;
      });
      var lastFinTs = playEnd || 0;
      (finishList || []).forEach(function (f) {
        var t = Number(f && f.ts);
        if (t > lastFinTs) lastFinTs = t;
      });
      var grid = trailData.grid_start_ts_ms != null ? Number(trailData.grid_start_ts_ms) : GUN_TS;
      var step = Number(trailData.step_ms) || 1000;
      var n = Number(trailData.n) || 0;
      var pin = (trailData.finish_line && trailData.finish_line.left) ||
        (trailData.start_line && trailData.start_line.left) || null;
      Object.keys(trailData.boats || {}).forEach(function (sail) {
        if (finished[sail]) return;
        var b = trailData.boats[sail];
        if (!b || !b.lat) return;
        var lastI = n - 1;
        while (lastI >= 0 && b.lat[lastI] == null) lastI--;
        if (lastI < 60) return;
        var lastTs = grid + lastI * step;
        var lat = b.lat[lastI];
        var lon = b.lon[lastI];
        if (lat == null || lon == null) return;
        var gapMs = lastFinTs - lastTs;
        var far = 0;
        if (pin && pin.lat != null && pin.lon != null) {
          var R = 6371000;
          var p = Math.PI / 180;
          var dLat = (pin.lat - lat) * p;
          var dLon = (pin.lon - lon) * p;
          var x = Math.sin(dLat / 2) * Math.sin(dLat / 2) +
            Math.cos(lat * p) * Math.cos(pin.lat * p) * Math.sin(dLon / 2) * Math.sin(dLon / 2);
          far = 2 * R * Math.asin(Math.sqrt(x));
        }
        if (gapMs > 120000 || far > 350) {
          out[sail] = { ts: lastTs, gap_s: gapMs / 1000, far_m: far };
        }
      });
      return out;
    }
    function mergeRetirements() {
      var i;
      RETIRED = {};
      RET_DETECT = {};
      Object.keys(RET_DETECT).forEach(function (sail) {
        RETIRED[sail] = RET_DETECT[sail];
      });
      (data.retired || []).forEach(function (entry) {
        var sail = typeof entry === "string" ? entry : (entry && entry.boat);
        if (!sail) return;
        var rts = (typeof entry === "object" && entry && entry.ts != null)
          ? Number(entry.ts)
          : GUN_TS;
        if (!RETIRED[sail]) RETIRED[sail] = { ts: rts, source: "replay" };
      });
      if (SERIES_OFFICIAL && SERIES_OFFICIAL.ret_tracking) {
        var rt = SERIES_OFFICIAL.ret_tracking[String(RACE_NO)] || {};
        Object.keys(rt).forEach(function (sail) {
          if (!RETIRED[sail]) RETIRED[sail] = { ts: PLAY_END_TS, source: "official" };
        });
      }
    }
    function officialPointsForRace(rn, sail) {
      if (!SERIES_OFFICIAL || !SERIES_OFFICIAL.boats || !SERIES_OFFICIAL.boats[sail]) return null;
      var row = SERIES_OFFICIAL.boats[sail].points || {};
      var p = row[String(rn)];
      return p == null ? null : Number(p);
    }
    function buildOfficialRaceRanks(pointsMap) {
      var ranks = {};
      var dsq = {};
      if (!pointsMap) return ranks;
      var rows = Object.keys(pointsMap).map(function (sail) {
        return { sail: sail, pts: Number(pointsMap[sail]) };
      });
      rows.sort(function (a, b) {
        if (a.pts !== b.pts) return a.pts - b.pts;
        return String(a.sail).localeCompare(String(b.sail));
      });
      var place = 1;
      rows.forEach(function (r) {
        if (r.pts >= DNF_POINTS) {
          dsq[r.sail] = true;
          ranks[r.sail] = null;
        } else {
          ranks[r.sail] = place;
          place += 1;
        }
      });
      return ranks;
    }
    if (RACE_NO === 6 && !OFFICIAL_POINTS && SERIES_OFFICIAL && SERIES_OFFICIAL.boats) {
      OFFICIAL_POINTS = loadOfficialPointsForRace(6);
    }
    if (PROTEST_MODE === "official" && SERIES_OFFICIAL && SERIES_OFFICIAL.boats && !OFFICIAL_POINTS) {
      OFFICIAL_POINTS = loadOfficialPointsForRace(RACE_NO);
    }
    if (OFFICIAL_POINTS) OFFICIAL_RACE_RANK = buildOfficialRaceRanks(OFFICIAL_POINTS);
    if (PROTEST_META && PROTEST_META.tracking_pre_flag && GUN_TS) {
      PROTEST_FLAG_TS = GUN_TS + Number(PROTEST_META.tracking_pre_flag.ts_offset_s || 0) * 1000;
    }
    mergeRetirements();
    verifySeriesChecksum(SERIES_OFFICIAL).then(function (chk) {
      SERIES_CHECKSUM = chk;
      if (typeof fillChecksum === "function") fillChecksum();
    });
    function seriesNettBeforeCurrent(sail) {
      var scores = [];
      var r;
      for (r = 1; r < RACE_NO; r++) {
        if (PROTEST_MODE === "official") {
          var op = officialPointsForRace(r, sail);
          if (op != null) scores.push(op);
          else {
            var order = seriesFinishes[r] || [];
            var idx = order.indexOf(sail);
            scores.push(idx >= 0 ? idx + 1 : DNF_POINTS);
          }
        } else {
          var orderG = seriesFinishes[r] || [];
          var idxG = orderG.indexOf(sail);
          scores.push(idxG >= 0 ? idxG + 1 : DNF_POINTS);
        }
      }
      if (!CLUB_SERIES && scores.length >= 4) {
        var worst = Math.max.apply(null, scores);
        var wi = scores.indexOf(worst);
        scores = scores.slice(0, wi).concat(scores.slice(wi + 1));
      }
      var sum = 0;
      var si;
      for (si = 0; si < scores.length; si++) sum += scores[si];
      return sum;
    }
    if (FINISH.length) {
      PASSES.push({
        id: "FIN",
        label: "Fin",
        lap: 0,
        mark: 0,
        boats: FINISH
      });
    }
    if (!PLAY_END_TS || !isFinite(PLAY_END_TS)) {
      var lastFin = 0;
      FINISH.forEach(function (b) {
        var t = Number(b && b.ts);
        if (t > lastFin) lastFin = t;
      });
      PLAY_END_TS = lastFin || (GUN_TS + 2 * 60 * 60 * 1000);
    }
    var OCS = {};
    (data.ocs || []).forEach(function (name) { OCS[name] = true; });
    var EXONERATED = {};
    (data.exonerated || []).forEach(function (name) { EXONERATED[name] = true; });
    function startLineGeom() {
      var sl = trail.start_line;
      if (!sl || !sl.left || !sl.right) return null;
      var lat0 = (sl.left.lat + sl.right.lat) / 2;
      var lon0 = (sl.left.lon + sl.right.lon) / 2;
      var R = 6371000;
      function xy(lat, lon) {
        return {
          x: (lon - lon0) * Math.PI / 180 * Math.cos(lat0 * Math.PI / 180) * R,
          y: (lat - lat0) * Math.PI / 180 * R
        };
      }
      var a = xy(sl.left.lat, sl.left.lon);
      var b = xy(sl.right.lat, sl.right.lon);
      var abx = b.x - a.x;
      var aby = b.y - a.y;
      var abLen = Math.hypot(abx, aby) || 1;
      function signed(lat, lon) {
        var p = xy(lat, lon);
        var apx = p.x - a.x;
        var apy = p.y - a.y;
        return { d: (abx * apy - aby * apx) / abLen, along: (apx * abx + apy * aby) / abLen };
      }
      var ds = [];
      Object.keys(trail.boats || {}).forEach(function (sail) {
        var s = trail.boats[sail];
        if (!s || s.lat[0] == null) return;
        ds.push(signed(s.lat[0], s.lon[0]).d);
      });
      ds.sort(function (u, v) { return u - v; });
      var flip = ds.length ? ds[Math.floor(ds.length / 2)] < 0 : false;
      return { signed: signed, abLen: abLen, flip: flip };
    }
    function courseCrossings(sail, geom) {
      var s = trail.boats[sail];
      if (!s || !geom) return [];
      var hits = [];
      var prev = null;
      var n = Math.min(s.lat.length, 180);
      for (var i = 0; i < n; i++) {
        if (s.lat[i] == null) continue;
        var sg = geom.signed(s.lat[i], s.lon[i]);
        var dist = geom.flip ? -sg.d : sg.d;
        var ts = GRID_ORIGIN + i * trail.step_ms;
        if (prev && prev.d > 0 && dist <= 0) {
          var frac = prev.d === dist ? 1 : prev.d / (prev.d - dist);
          var t = Math.round(prev.ts + (ts - prev.ts) * frac);
          var along = prev.along + (sg.along - prev.along) * frac;
          if (along >= -25 && along <= geom.abLen + 25) hits.push(t);
        }
        prev = { d: dist, along: sg.along, ts: ts };
      }
      return hits;
    }
    var geom = startLineGeom();
    var LEGAL_TS = {};
    var OCS_TS = {};
    Object.keys(trail.boats || {}).forEach(function (sail) {
      var hits = courseCrossings(sail, geom);
      if (OCS[sail]) {
        if (hits[0] != null) OCS_TS[sail] = hits[0];
        if (hits[1] != null) LEGAL_TS[sail] = hits[1];
      } else if (hits[0] != null) {
        LEGAL_TS[sail] = hits[0];
      }
    });
    var packedOcsTs = data.ocs_ts || {};
    PASSES.forEach(function (p) {
      if (p.id !== "ST" && p.label !== "ST") return;
      p.boats.forEach(function (b) {
        if (OCS[b.boat]) {
          if (packedOcsTs[b.boat] != null) OCS_TS[b.boat] = Number(packedOcsTs[b.boat]);
          else if (b.ocs_ts_ms != null) OCS_TS[b.boat] = Number(b.ocs_ts_ms);
          LEGAL_TS[b.boat] = b.ts;
        } else if (LEGAL_TS[b.boat] == null) {
          LEGAL_TS[b.boat] = b.ts;
        }
      });
    });
    Object.keys(trail.boats).forEach(function (sail) {
      var index = trail.boats[sail].lat.findIndex(function (lat) { return lat != null; });
      if (index >= 0) LEGAL_TS[sail] = trail.grid_start_ts_ms + index * trail.step_ms;
    });
    var START_RANK = {};
    Object.keys(LEGAL_TS).sort(function (a, b) {
      return LEGAL_TS[a] - LEGAL_TS[b];
    }).forEach(function (sail, i) {
      START_RANK[sail] = i + 1;
    });
    function computeOverallAtGun() {
      var out = {};
      if (RACE_NO <= 1) {
        Object.keys(START_RANK).forEach(function (s) { out[s] = START_RANK[s]; });
        return out;
      }
      var rows = [];
      Object.keys(trail.boats || {}).forEach(function (sail) {
        rows.push({ sail: sail, nett: seriesNettBeforeCurrent(sail) });
      });
      rows.sort(function (a, b) {
        if (a.nett !== b.nett) return a.nett - b.nett;
        return String(a.sail).localeCompare(String(b.sail));
      });
      rows.forEach(function (r, i) { out[r.sail] = i + 1; });
      return out;
    }
    var OVERALL_AT_GUN = computeOverallAtGun();
    function refreshOverallAtGun() {
      OVERALL_AT_GUN = computeOverallAtGun();
    }
    function applyProtestMode(mode) {
      PROTEST_MODE = mode === "provisional" ? "provisional" : "official";
      liveRankCache = { ts: -1 };
      refreshOverallAtGun();
      if (RACE_NO === 6 && PROTEST_META) {
        setRaceTableLabel(RACE_NO, false, PROTEST_MODE === "official" ? "Official · 3 DSQ" : "Provisional");
      }
      var btn = document.getElementById("tracking-dev2-protest-toggle");
      if (btn) {
        btn.textContent = PROTEST_MODE === "official" ? "Scores: Official" : "Scores: Provisional";
        btn.setAttribute("aria-pressed", PROTEST_MODE === "official" ? "true" : "false");
      }
      if (typeof drawMap === "function") drawMap(viewTs || playTs);
      if (typeof render === "function") render(viewTs || playTs);
    }
    var ST_LEAD_TS = null;
    Object.keys(LEGAL_TS).forEach(function (sail) {
      if (OCS[sail] && START_RANK[sail] == null) return;
      if (ST_LEAD_TS == null || LEGAL_TS[sail] < ST_LEAD_TS) ST_LEAD_TS = LEGAL_TS[sail];
    });
    function liveStartRank(sail, ts) {
      if (LEGAL_TS[sail] == null || ts < LEGAL_TS[sail]) return null;
      var earlier = 0;
      Object.keys(LEGAL_TS).forEach(function (other) {
        if (LEGAL_TS[other] < LEGAL_TS[sail] || (LEGAL_TS[other] === LEGAL_TS[sail] && other < sail)) earlier += 1;
      });
      return earlier + 1;
    }
    bindRaceButtons(data.race_number || RACE_Q || 1);
    var GUN_CLOCK = String(data.gun_sast || "").slice(11, 19) || "13:55:01";
    var RACE_LAB = "Race " + RACE_NO;
    if (RACE_NO === 6 && PROTEST_META) {
      setRaceTableLabel(RACE_NO, false, PROTEST_MODE === "official" ? "Official · 3 DSQ" : "Provisional");
    } else {
      setRaceTableLabel(RACE_NO, false);
    }
    var protestToggle = document.getElementById("tracking-dev2-protest-toggle");
    if (protestToggle) {
      protestToggle.hidden = !(RACE_NO === 6 && PROTEST_META);
      protestToggle.textContent = PROTEST_MODE === "official" ? "Scores: Official" : "Scores: Provisional";
      protestToggle.setAttribute("aria-pressed", PROTEST_MODE === "official" ? "true" : "false");
      protestToggle.onclick = function () {
        applyProtestMode(PROTEST_MODE === "official" ? "provisional" : "official");
      };
    }
    var prevOverlay = window.__sailfishOverlay || {};
    var overlay = {
      board: true,
      marks: prevOverlay.marks !== false,
      dots: false,
      layline: sailfish.layline !== false,
      leaderline: sailfish.leaderline !== false,
      frontline: prevOverlay.frontline !== false,
      windCompass: sailfish.windCompass !== false,
      colSOG: sailfish.colSOG !== false,
      colCOG: sailfish.colCOG !== false,
      camera: sailfish.camera !== false,
      laylineAngle: sailfish.laylineAngle || 44.2
    };
    window.__sailfishOverlay = overlay;
    window.__sailfishRedraw = function () {
      if (window.__sailfishOverlay) {
        overlay.board = !!window.__sailfishOverlay.board;
        overlay.marks = window.__sailfishOverlay.marks !== false;
        overlay.dots = window.__sailfishOverlay.dots !== false;
        overlay.layline = !!window.__sailfishOverlay.layline;
        overlay.leaderline = !!window.__sailfishOverlay.leaderline;
        overlay.frontline = window.__sailfishOverlay.frontline !== false;
        overlay.windCompass = !!window.__sailfishOverlay.windCompass;
        overlay.colSOG = !!window.__sailfishOverlay.colSOG;
        overlay.colCOG = !!window.__sailfishOverlay.colCOG;
        overlay.camera = window.__sailfishOverlay.camera !== false;
        if (window.__sailfishOverlay.laylineAngle) {
          overlay.laylineAngle = Number(window.__sailfishOverlay.laylineAngle) || 44.2;
        }
      }
      var boardEl = document.getElementById("tracking-dev2-ranking");
      if (boardEl) {
        boardEl.classList.toggle("is-hidden", !overlay.board);
        boardEl.hidden = !overlay.board;
        boardEl.setAttribute("aria-hidden", overlay.board ? "false" : "true");
        boardEl.style.setProperty("display", overlay.board ? "flex" : "none", "important");
      }
      if (overlay.camera) {
        followFleet = true;
        chartSyncKey = "";
        cam = null;
      }
      if (typeof drawMap === "function") drawMap(playTs);
    };
    var camBtn = document.getElementById("tracking-dev2-cam-btn");
    if (camBtn) {
      camBtn.onclick = function () {
        followFleet = true;
        mapSpinManual = false;
        cam = null;
        overlay.camera = true;
        if (window.__sailfishOverlay) window.__sailfishOverlay.camera = true;
        drawMap(playTs);
      };
    }
    var liveRankCache = { ts: -1, bySail: {}, bySailCorr: {}, overallBySail: {}, leader: null, overallLeader: null, target: null, windFrom: 0 };
    var RATE = Math.max(1, Number(data.default_rate || 1) || 1);
    var RATES = [1, 2, 5, 10, 25, 50, 100, 500];
    if (sailfish.replaySpeed && sailfish.nearestRate) {
      RATE = sailfish.nearestRate(RATES, sailfish.replaySpeed);
    }
    var SETTLE_MS = 2500;
    var playing = false;
    var trackerReady = false;
    var playTs = GUN_TS;
    var GUN_HORN_SRC = "/js/lipton-dev-start-airhorn.mp3?v=20260828t";
    var RECALL_HORN_SRC = "/js/lipton-dev-recall-horn.wav?v=20260828t";
    var GUN_HORN_ONSET = 0.05;
    var GUN_HORN_LEAD_MS = 100;
    var GUN_HORN_EARLY_MS = 500;
    var gunHorn = null;
    var recallHorn = null;
    var gunCtx = null;
    var gunBuf = null;
    var gunBytes = null;
    var gunDecode = false;
    var recallBuf = null;
    var recallBytes = null;
    var recallDecode = false;
    var recallTimer = null;
    var hornSources = [];
    var gunFired = false;
    var soundOn = false;
    var soundBtn = document.getElementById("lipton-dev-sound");
    fetch(GUN_HORN_SRC).then(function (res) { return res.ok ? res.arrayBuffer() : null; }).then(function (buf) { gunBytes = buf; decodeHorns(); }).catch(function () {});
    fetch(RECALL_HORN_SRC).then(function (res) { return res.ok ? res.arrayBuffer() : null; }).then(function (buf) { recallBytes = buf; decodeHorns(); }).catch(function () {});
    function raceHasOcs() {
      return Object.keys(OCS).length > 0;
    }
    function prepHornEl(el) {
      el.preload = "auto";
      el.playsInline = true;
      el.setAttribute("playsinline", "");
      el.setAttribute("webkit-playsinline", "true");
      el.crossOrigin = "anonymous";
      el.volume = 1;
      try { el.load(); } catch (err) {}
      return el;
    }
    function gunHornEl() {
      if (!gunHorn) gunHorn = prepHornEl(new Audio(GUN_HORN_SRC));
      return gunHorn;
    }
    function recallHornEl() {
      if (!recallHorn) recallHorn = prepHornEl(new Audio(RECALL_HORN_SRC));
      return recallHorn;
    }
    function decodeOne(bytes, hasBuf, decoding, setBuf, setDecoding) {
      if (!gunCtx || !bytes || hasBuf || decoding) return;
      setDecoding(true);
      var copy = bytes.slice(0);
      var done = function (buf) { setBuf(buf); };
      var fail = function () { setDecoding(false); };
      var p = gunCtx.decodeAudioData(copy, done, fail);
      if (p && p.then) p.then(done).catch(fail);
    }
    function decodeHorns() {
      decodeOne(gunBytes, gunBuf, gunDecode, function (b) { gunBuf = b; }, function (v) { gunDecode = v; });
      decodeOne(recallBytes, recallBuf, recallDecode, function (b) { recallBuf = b; }, function (v) { recallDecode = v; });
    }
    function setSoundLabel() {
      if (!soundBtn) return;
      soundBtn.textContent = "♪";
      soundBtn.classList.toggle("is-active", soundOn);
      soundBtn.setAttribute("aria-pressed", soundOn ? "true" : "false");
      soundBtn.title = soundOn ? "Sound on" : "Enable start and recall horns";
    }
    function tickSilentBuffer() {
      if (!gunCtx) return;
      try {
        var n = Math.max(1, Math.floor((gunCtx.sampleRate || 22050) * 0.02));
        var buf = gunCtx.createBuffer(1, n, gunCtx.sampleRate || 22050);
        var src = gunCtx.createBufferSource();
        src.buffer = buf;
        src.connect(gunCtx.destination);
        src.start(0);
      } catch (err) {}
    }
    function unlockAudioEl(el) {
      if (!el) return;
      el.muted = true;
      el.volume = 1;
      var p = el.play();
      if (p && p.then) {
        p.then(function () {
          el.pause();
          try { el.currentTime = 0; } catch (err) {}
          el.muted = false;
        }).catch(function () { el.muted = false; });
      } else {
        try { el.pause(); } catch (err2) {}
        el.muted = false;
      }
    }
    function unlockGunHorn() {
      soundOn = true;
      setSoundLabel();
      var AC = window.AudioContext || window.webkitAudioContext;
      if (AC) {
        if (!gunCtx) gunCtx = new AC();
        var go = function () {
          decodeHorns();
          tickSilentBuffer();
        };
        if (gunCtx.state === "suspended") {
          var r = gunCtx.resume();
          if (r && r.then) r.then(go).catch(go);
          else go();
        } else {
          go();
        }
      }
      unlockAudioEl(gunHornEl());
      unlockAudioEl(recallHornEl());
    }
    function playBuf(buf, onset) {
      if (!soundOn || !playing || !gunCtx || !buf) return false;
      if (gunCtx.state === "suspended") {
        gunCtx.resume();
        return false;
      }
      var src = gunCtx.createBufferSource();
      src.buffer = buf;
      src.connect(gunCtx.destination);
      src.start(0, Math.min(onset || 0, Math.max(0, buf.duration - 0.02)));
      hornSources.push(src);
      src.onended = function () {
        var i = hornSources.indexOf(src);
        if (i >= 0) hornSources.splice(i, 1);
      };
      return true;
    }
    function stopHornEls() {
      [gunHorn, recallHorn].forEach(function (el) {
        if (!el) return;
        try { el.pause(); } catch (err) {}
        try { el.currentTime = 0; } catch (err2) {}
      });
    }
    function stopHornSources() {
      hornSources.forEach(function (src) {
        try { src.stop(); } catch (err) {}
        try { src.disconnect(); } catch (err2) {}
      });
      hornSources = [];
    }
    function cancelRecallHorn() {
      if (recallTimer) {
        clearTimeout(recallTimer);
        recallTimer = null;
      }
    }
    function resetHorns() {
      gunFired = false;
      cancelRecallHorn();
      stopHornSources();
      stopHornEls();
    }
    function fireRecallHorn() {
      if (!soundOn || !playing || !raceHasOcs()) return;
      try {
        if (playBuf(recallBuf, 0)) return;
        var el = recallHornEl();
        el.muted = false;
        el.volume = 1;
        try { el.currentTime = 0; } catch (err) {}
        var p = el.play();
        if (p && p.catch) p.catch(function () {});
      } catch (err2) {}
    }
    function scheduleRecallHorn() {
      cancelRecallHorn();
      if (!soundOn || !raceHasOcs()) return;
      var wait = gunBuf ? Math.max(400, Math.round((gunBuf.duration - GUN_HORN_ONSET) * 1000)) : 1550;
      recallTimer = setTimeout(function () {
        recallTimer = null;
        fireRecallHorn();
      }, wait);
    }
    function fireGunHorn() {
      if (!soundOn || !playing || gunFired) return;
      gunFired = true;
      try {
        if (!playBuf(gunBuf, GUN_HORN_ONSET)) {
          var el = gunHornEl();
          el.muted = false;
          el.volume = 1;
          try { el.currentTime = GUN_HORN_ONSET; } catch (err) {}
          var p = el.play();
          if (p && p.catch) p.catch(function () {});
        }
      } catch (err2) {}
      scheduleRecallHorn();
    }
    resetPlaybackAudio = function () {
      playing = false;
      resetHorns();
    };
    window.addEventListener("pagehide", resetPlaybackAudio);
    window.addEventListener("beforeunload", resetPlaybackAudio);
    var lastWall = Date.now();
    var lastKey = "";
    var seen = {};
    var posted = {};
    var postQueue = [];
    var lastPostWall = 0;
    var POST_GAP_MS = 1500;
    var VISIBLE_BEFORE_SCROLL = 5;
    var POST_HOLD_MS = 7000;
    var postHoldTimer = null;
    var scrolledHome = false;
    var deltaSeen = {};

    var tbody = document.getElementById("lipton-dev-tbody");
    var wrapEl = document.getElementById("lipton-dev-table-wrap");
    var clockEl = document.getElementById("lipton-dev-clock");
    var sailedEl = document.getElementById("lipton-dev-sailed");
    var checksumEl = document.getElementById("lipton-dev-checksum");
    var mapEl = document.getElementById("lipton-dev-map");
    var playBtn = document.getElementById("lipton-dev-play");
    var slowerBtn = document.getElementById("lipton-dev-slower");
    var fasterBtn = document.getElementById("lipton-dev-faster");
    var rateEl = document.getElementById("lipton-dev-rate");
    var scrubEl = document.getElementById("lipton-dev-scrub");
    var scrubbing = false;
    var headRow = document.getElementById("lipton-dev-thead-row");
    if (!tbody) return;
    if (wrapEl) wrapEl.hidden = true;
    tbody.innerHTML = "";
    var lastTableOn = false;
    function setTableVisible(on) {
      if (!wrapEl) return;
      wrapEl.hidden = !on;
      if (on === lastTableOn) return;
      lastTableOn = on;
      window.requestAnimationFrame(function () {
        if (chartMap) chartMap.invalidateSize({ animate: false });
      });
    }

    function ident(tracker) {
      return BOATS[tracker] || null;
    }
    function mapBoatName(sail) {
      var boat = ident(sail);
      return boat && boat.title ? boat.title : sail;
    }
    function clubCode(sail) {
      var id = ident(sail);
      if (!id) return sail;
      return id.mapClub || id.club || sail;
    }
    var EVENT_BOAT_COLORS = {
      HYC: "#2563eb",
      RCYC: "#e11d48",
      KYC: "#16a34a",
      RNYC: "#7c3aed",
      WBYC: "#ea580c",
      FBYC: "#0891b2",
      SBYC: "#ca8a04",
      PYC: "#db2777",
      LDYC: "#4f46e5",
      GLYC: "#65a30d",
      BYC: "#0d9488",
      TSC: "#9333ea",
      WYAC: "#f59e0b",
      RCYCA: "#64748b",
      "RCYC Academy": "#64748b",
      UCT: "#0284c7",
      UCTYC: "#0284c7",
      IZI: "#be123c",
      IZIVUNGUVUNGU: "#be123c",
      LYCN: "#15803d",
      LYC: "#15803d"
    };
    function hexRgb(hex) {
      var n = parseInt(String(hex).replace("#", ""), 16);
      if (!(n >= 0)) return [148, 163, 184];
      return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
    }
    function hexLuma(hex) {
      var c = hexRgb(hex);
      return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2];
    }
    function rgbaHex(hex, a) {
      var c = hexRgb(hex);
      return "rgba(" + c[0] + "," + c[1] + "," + c[2] + "," + a + ")";
    }
    function eventFill(sail) {
      var palette = ["#ff5757","#44cfff","#ffcf45","#b685ff","#50dc80","#ff903b",
        "#f974ca","#28dbcb","#e0ed56","#7495ff","#f3b5a4","#bddeff"];
      var ids = Object.keys(BOATS).sort();
      var index = ids.indexOf(sail);
      return index < 0 ? "#94a3b8" : palette[index % palette.length];
    }
    function boatPaint(sail, pending) {
      if (pending) {
        return { fill: "#dc2626", stroke: "#7f1d1d", ink: "#ffffff", nose: "#fecaca" };
      }
      var fill = eventFill(sail);
      var dark = hexLuma(fill) < 165;
      return {
        fill: fill,
        stroke: "rgba(15,23,42,0.75)",
        ink: dark ? "#ffffff" : "#0f172a",
        nose: dark ? "#ffffff" : "#0f172a"
      };
    }
    function boatNameCell(id) {
      if (!id) return "";
      return "<a href=\"" + esc(id.nameHref) + "\" class=\"rs-boat-name-sponsors rs-boat-name-sponsors--link\" title=\"" + esc(id.title) + "\">" + (id.nameInner || esc(id.title || "")) + "</a>";
    }
    function clubCell(id, pending) {
      if (!id) return "";
      var cls = "rs-club-with-logo" + (pending ? " ocs-club" : "");
      return "<span class=\"" + cls + "\"><a href=\"" + esc(id.clubHref) + "\">" + esc(id.club) + "</a><img class=\"rs-club-row-logo\" src=\"" + esc(id.clubLogo) + "\" alt=\"" + esc(id.club) + "\" title=\"" + esc(id.club) + "\"></span>";
    }
    function bowCell(id) {
      if (!id) return "";
      return "<span class=\"wc-boat-linked\"><a href=\"" + esc(id.boatHref) + "\">" + esc(id.bow) + "</a></span>";
    }
    var mapCtx = null;
    var mapBounds = null;
    var cam = null;
    var chartMap = null;
    var followFleet = true;
    var chartSyncing = false;
    var chartPointerDown = false;
    var drawingMap = false;
    var mapSpin = 0;
    var mapSpinManual = false;
    function applyMapSpin() {
      window.__dev2MapSpin = mapSpin;
      var host = document.getElementById("lipton-dev-map-spin") || document.querySelector(".tracking-dev2-map-first");
      if (host && host.style) host.style.setProperty("--dev2-map-spin", String(mapSpin) + "deg");
      if (typeof drawMap === "function") {
        try { drawMap(playTs); } catch (err) {}
      }
    }
    function bumpMapSpin(delta) {
      mapSpinManual = true;
      mapSpin = ((mapSpin + delta) % 360 + 360) % 360;
      applyMapSpin();
      if (chartMap) {
        try { chartMap.invalidateSize({ animate: false }); } catch (err) {}
      }
    }
    function wireMapTools() {
      var zin = document.getElementById("tracking-dev2-zoom-in");
      var zout = document.getElementById("tracking-dev2-zoom-out");
      var ccw = document.getElementById("tracking-dev2-rotate-ccw");
      var cw = document.getElementById("tracking-dev2-rotate-cw");
      var north = document.getElementById("tracking-dev2-north-up");
      if (zin) zin.onclick = function (ev) {
        if (ev) ev.stopPropagation();
        followFleet = false;
        if (chartMap) chartMap.zoomIn();
      };
      if (zout) zout.onclick = function (ev) {
        if (ev) ev.stopPropagation();
        followFleet = false;
        if (chartMap) chartMap.zoomOut();
      };
      if (ccw) ccw.onclick = function (ev) {
        if (ev) ev.stopPropagation();
        bumpMapSpin(-15);
      };
      if (cw) cw.onclick = function (ev) {
        if (ev) ev.stopPropagation();
        bumpMapSpin(15);
      };
      if (north) north.onclick = function (ev) {
        if (ev) ev.stopPropagation();
        mapSpinManual = true;
        mapSpin = 0;
        applyMapSpin();
      };
      applyMapSpin();
    }
    function userFreedMap() {
      if (chartSyncing || !followFleet) return;
      followFleet = false;
    }
    function initChart() {
      var el = document.getElementById("lipton-dev-chart");
      if (!el || !window.L || chartMap) return;
      chartMap = L.map(el, {
        zoomControl: true,
        attributionControl: true,
        dragging: true,
        scrollWheelZoom: true,
        doubleClickZoom: true,
        boxZoom: true,
        keyboard: true,
        touchZoom: true,
        zoomSnap: 0,
        minZoom: 3,
        maxZoom: 22,
        zoomAnimation: false,
        fadeAnimation: false,
        markerZoomAnimation: false,
        inertia: true
      }).setView([-33.901, 18.423], 15);
      window.__dev2ChartMap = chartMap;
      var tileOpts = {
        minZoom: 3,
        maxZoom: 22,
        maxNativeZoom: 19,
        keepBuffer: 12,
        updateWhenIdle: false,
        updateWhenZooming: false,
        updateInterval: 400,
        crossOrigin: true
      };
      L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", Object.assign({
        maxZoom: 22,
        maxNativeZoom: 19,
        attribution: "Tiles © Esri"
      }, tileOpts)).addTo(chartMap);
      L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}", Object.assign({
        maxZoom: 22,
        maxNativeZoom: 18,
        opacity: 0.85,
        attribution: "Labels © Esri"
      }, tileOpts)).addTo(chartMap);
      chartMap.on("dragstart zoomstart boxzoomstart", userFreedMap);
      chartMap.on("movestart", function () {
        if (!chartSyncing) userFreedMap();
      });
      chartMap.on("move zoom zoomend", function () {
        if (chartSyncing || drawingMap) return;
        drawMap(playTs);
      });
      el.addEventListener("pointerdown", function () {
        chartPointerDown = true;
      });
      window.addEventListener("pointerup", function () {
        chartPointerDown = false;
      });
      window.addEventListener("pointercancel", function () {
        chartPointerDown = false;
      });
      window.requestAnimationFrame(function () {
        if (chartMap) chartMap.invalidateSize({ animate: false });
      });
      var track = document.querySelector(".tracking-dev2-map-first") || el.parentNode;
      var ctrls = el.querySelector(".leaflet-control-container");
      if (track && ctrls) track.appendChild(ctrls);
      ["tracking-dev2-ranking", "lipton-dev-race-boxes", "lipton-dev-subhead", "tracking-dev2-sailfish-bar", "tracking-dev2-map-tools"].forEach(function (id) {
        var chrome = document.getElementById(id);
        if (chrome && L.DomEvent && L.DomEvent.disableClickPropagation) {
          L.DomEvent.disableClickPropagation(chrome);
          if (L.DomEvent.disableScrollPropagation) L.DomEvent.disableScrollPropagation(chrome);
        }
      });
    }
    var lastChartSyncAt = 0;
    var chartSyncKey = "";
    function syncChart() {
      if (!followFleet || !chartMap || !mapBounds || chartPointerDown) return;
      var points = Object.keys(trail.boats).map(function (sail) {
        return sampleAt(trail.boats[sail], viewTs == null ? playTs : viewTs);
      }).filter(Boolean);
      if (!points.length) return;
      var chartRect = chartMap.getContainer().getBoundingClientRect();
      var canvasRect = mapEl.getBoundingClientRect();
      var board = document.getElementById("tracking-dev2-ranking");
      var dock = document.getElementById("lipton-dev-subhead");
      var bar = document.getElementById("tracking-dev2-sailfish-bar");
      var visibleLeft = Math.max(0, canvasRect.left);
      var visibleRight = Math.min(window.innerWidth, canvasRect.right);
      var visibleTop = Math.max(0, canvasRect.top, bar ? bar.getBoundingClientRect().bottom : 0);
      var visibleBottom = Math.min(window.innerHeight, canvasRect.bottom, dock ? dock.getBoundingClientRect().top : window.innerHeight);
      if (board && !board.hidden) {
        var rect = board.getBoundingClientRect();
        var overlapX = Math.min(visibleRight, rect.right) - Math.max(visibleLeft, rect.left);
        var overlapY = Math.min(visibleBottom, rect.bottom) - Math.max(visibleTop, rect.top);
        if (overlapX > 0 && overlapY > 0) {
          if (visibleRight - rect.right >= 130) visibleLeft = rect.right;
          else if (visibleBottom - rect.bottom >= 100) visibleTop = rect.bottom;
        }
      }
      var left = Math.max(0, visibleLeft - chartRect.left) + 20;
      var top = Math.max(0, visibleTop - chartRect.top) + 26;
      var right = Math.max(0, chartRect.right - visibleRight) + Math.min(100, (visibleRight - visibleLeft) * 0.19);
      var bottom = Math.max(0, chartRect.bottom - visibleBottom) + 25;
      var key = [left, top, right, bottom, chartRect.width, chartRect.height].join(",") +
        points.map(function (pt) { return [pt.lat, pt.lon].join(","); }).join(";");
      if (chartSyncKey === key) return;
      chartSyncKey = key;
      chartSyncing = true;
      chartMap.fitBounds(points.map(function (pt) { return [pt.lat, pt.lon]; }), {
        paddingTopLeft: L.point(left, top),
        paddingBottomRight: L.point(right, bottom),
        maxZoom: 17,
        animate: false
      });
      chartSyncing = false;
    }
    function expandBounds(lat, lon, box) {
      if (lat == null || lon == null) return;
      if (lat < box.minLat) box.minLat = lat;
      if (lat > box.maxLat) box.maxLat = lat;
      if (lon < box.minLon) box.minLon = lon;
      if (lon > box.maxLon) box.maxLon = lon;
    }
    function distM(a, b) {
      var c = Math.cos(((a.lat + b.lat) / 2) * Math.PI / 180);
      var y = (a.lat - b.lat) * 111000;
      var x = (a.lon - b.lon) * 111000 * c;
      return Math.sqrt(x * x + y * y);
    }
    function bearingDeg(lat1, lon1, lat2, lon2) {
      var p1 = lat1 * Math.PI / 180;
      var p2 = lat2 * Math.PI / 180;
      var dl = (lon2 - lon1) * Math.PI / 180;
      var x = Math.sin(dl) * Math.cos(p2);
      var y = Math.cos(p1) * Math.sin(p2) - Math.sin(p1) * Math.cos(p2) * Math.cos(dl);
      return (Math.atan2(x, y) * 180 / Math.PI + 360) % 360;
    }
    var TAIL_CLEAR_MS = 5000;
    var tailsUntil = 0;
    var finishFlashUntil = {};
    var focusMarkKey = null;
    var focusGate = null;
    function sizeCanvas() {
      if (!mapEl) return;
      initChart();
      var w = mapEl.clientWidth || 640;
      var h = mapEl.clientHeight || 480;
      var dpr = window.devicePixelRatio || 1;
      var needW = Math.floor(w * dpr);
      var needH = Math.floor(h * dpr);
      if (!mapCtx || mapEl.width !== needW || mapEl.height !== needH) {
        mapEl.width = needW;
        mapEl.height = needH;
        mapCtx = mapEl.getContext("2d");
      }
      mapCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
      mapCtx.imageSmoothingEnabled = true;
      mapCtx.imageSmoothingQuality = "high";
      mapCtx.lineJoin = "round";
      mapCtx.lineCap = "round";
      if (!mapBounds) {
        mapBounds = { w: w, h: h, midLat: -33.87, midLon: 18.46, cos: Math.cos(-33.87 * Math.PI / 180), scale: 0.2 };
      } else {
        mapBounds.w = w;
        mapBounds.h = h;
      }
    }
    function bboxOf(pts) {
      var box = { minLat: 90, maxLat: -90, minLon: 180, maxLon: -180 };
      pts.forEach(function (p) { expandBounds(p.lat, p.lon, box); });
      var midLat = (box.minLat + box.maxLat) / 2;
      var midLon = (box.minLon + box.maxLon) / 2;
      var cos = Math.cos(midLat * Math.PI / 180);
      var heightM = (box.maxLat - box.minLat) * 111000;
      var widthM = (box.maxLon - box.minLon) * 111000 * cos;
      return { box: box, midLat: midLat, midLon: midLon, cos: cos, heightM: heightM, widthM: widthM, spanM: Math.max(widthM, heightM) };
    }
    function boundsFromPts(pts, w, h, opts) {
      opts = opts || {};
      var minSpan = opts.minSpan != null ? opts.minSpan : 80;
      var maxSpan = opts.maxSpan;
      var padPx = opts.padPx != null ? opts.padPx : 44;
      var padM = opts.padM != null ? opts.padM : 0;
      var s = bboxOf(pts);
      var heightM = Math.max(s.heightM + 2 * padM, minSpan * 0.35);
      var widthM = Math.max(s.widthM + 2 * padM, minSpan * 0.35);
      var span = Math.max(heightM, widthM, minSpan);
      if (maxSpan && span > maxSpan) {
        span = maxSpan;
        heightM = maxSpan;
        widthM = maxSpan;
      } else if (span > Math.max(heightM, widthM)) {
        var grow = (span - Math.max(heightM, widthM)) / 2;
        heightM += grow;
        widthM += grow;
      }
      var innerW = Math.max(64, w - 2 * padPx);
      var innerH = Math.max(64, h - 2 * padPx);
      var scale = Math.min(innerW / Math.max(widthM, 1e-3), innerH / Math.max(heightM, 1e-3));
      return { w: w, h: h, midLat: s.midLat, midLon: s.midLon, cos: s.cos, scale: scale };
    }
    function packPts(boatPts) {
      if (!boatPts || boatPts.length < 4) return boatPts || [];
      var mid = { lat: 0, lon: 0 };
      boatPts.forEach(function (p) {
        mid.lat += p.lat;
        mid.lon += p.lon;
      });
      mid.lat /= boatPts.length;
      mid.lon /= boatPts.length;
      var scored = boatPts.map(function (p) {
        return { p: p, d: distM(p, mid) };
      });
      scored.sort(function (a, b) { return a.d - b.d; });
      var cut = scored[Math.max(2, Math.floor(scored.length * 0.75) - 1)].d;
      cut = Math.min(40, Math.max(18, cut));
      var kept = [];
      var i;
      for (i = 0; i < scored.length; i++) {
        if (scored[i].d <= cut) kept.push(scored[i].p);
      }
      return kept.length ? kept : boatPts;
    }
    function pinTrio() {
      var pts = [];
      var sl = trail.start_line;
      if (sl && sl.left) pts.push(sl.left);
      if (sl && sl.right) pts.push(sl.right);
      return pts;
    }
    function fleetNearStart(boatPts, ts) {
      if (ts != null && trail.gun_ts_ms != null && ts < trail.gun_ts_ms + 25000) return true;
      var pin = trail.start_line && trail.start_line.left;
      if (!pin || !boatPts.length) return true;
      var maxD = 0;
      for (var i = 0; i < boatPts.length; i++) {
        var d = distM(boatPts[i], pin);
        if (d > maxD) maxD = d;
      }
      return maxD < 420;
    }
    function pointNearBoatBox(pt, boatPts, padM) {
      if (!pt || !boatPts.length) return false;
      var s = bboxOf(boatPts);
      var padLat = padM / 111000;
      var padLon = padM / (111000 * Math.max(s.cos, 0.2));
      return pt.lat >= s.box.minLat - padLat && pt.lat <= s.box.maxLat + padLat &&
        pt.lon >= s.box.minLon - padLon && pt.lon <= s.box.maxLon + padLon;
    }
    function countPassed(pass, ts) {
      var n = 0;
      for (var i = 0; i < pass.boats.length; i++) {
        if (pass.boats[i].ts <= ts) n += 1;
      }
      return n;
    }
    function focusForFleet(ts, fleet) {
      var lastKey = null;
      var nextKey = null;
      var lastGate = null;
      var nextGate = null;
      var onWater = 0;
      Object.keys(trail.boats || {}).forEach(function (sail) {
        if (sampleAt(trail.boats[sail], ts)) onWater += 1;
      });
      for (var i = 0; i < PASSES.length; i++) {
        var p = PASSES[i];
        var n = countPassed(p, ts);
        if (p.id === "ST" || p.label === "ST") {
          if (n > 0) lastGate = "start_line";
          continue;
        }
        if (p.id === "FIN" || p.label === "Fin") {
          if (n > 0) lastGate = "finish_line";
          if (n < onWater) nextGate = "finish_line";
          continue;
        }
        var key = String(p.mark);
        if (n > 0) lastKey = key;
        if (n < onWater) {
          nextKey = key;
          break;
        }
      }
      var lastPos = lastKey ? markAt(lastKey, ts) : null;
      var nextPos = nextKey ? markAt(nextKey, ts) : null;
      var pickKey = null;
      var pickGate = null;
      function gateMid(name) {
        var ln = trail[name];
        if (!ln || !ln.left || !ln.right) return null;
        return { lat: (ln.left.lat + ln.right.lat) / 2, lon: (ln.left.lon + ln.right.lon) / 2 };
      }
      var candidates = [];
      if (lastPos) candidates.push({ mark: lastKey, pos: lastPos });
      if (nextPos && nextKey !== lastKey) candidates.push({ mark: nextKey, pos: nextPos });
      if (!lastKey && trail.start_line) {
        var sm = gateMid("start_line");
        if (sm) candidates.push({ gate: "start_line", pos: sm });
      }
      if (nextGate === "finish_line" || lastGate === "finish_line") {
        var fm = gateMid("finish_line");
        if (fm) candidates.push({ gate: "finish_line", pos: fm });
      }
      if (!candidates.length && trail.start_line) {
        pickGate = "start_line";
      } else if (candidates.length) {
        var best = candidates[0];
        var bestD = distM(fleet, best.pos);
        for (var c = 1; c < candidates.length; c++) {
          var d = distM(fleet, candidates[c].pos);
          if (d < bestD) { best = candidates[c]; bestD = d; }
        }
        pickKey = best.mark || null;
        pickGate = best.gate || null;
      }
      return { mark: pickKey, gate: pickGate };
    }
    function frameCam(ts) {
      sizeCanvas();
      if (!mapEl) return;
      var w = mapEl.clientWidth || 640;
      var h = mapEl.clientHeight || 480;
      var boatPts = [];
      Object.keys(trail.boats || {}).forEach(function (sail) {
        var pos = sampleAt(trail.boats[sail], ts);
        if (pos) boatPts.push(pos);
      });
      if (!boatPts.length) return;
      var cx = 0;
      var cy = 0;
      boatPts.forEach(function (p) { cx += p.lat; cy += p.lon; });
      var fleet = { lat: cx / boatPts.length, lon: cy / boatPts.length };
      var focus = focusForFleet(ts, fleet);
      focusMarkKey = focus.mark;
      focusGate = focus.gate;
      if (fleetNearStart(boatPts, ts)) focusGate = "start_line";
      var target = boundsFromPts(packPts(boatPts), w, h, {
        minSpan: 20,
        maxSpan: 48,
        padPx: 72,
        padM: 3
      });
      if (!cam) {
        cam = target;
      } else if (followFleet) {
        var aPan = playing ? 0.12 : 1;
        var aZoom = playing ? 0.08 : 1;
        if (playing && target.scale < cam.scale) aZoom = 0.22;
        cam.midLat += (target.midLat - cam.midLat) * aPan;
        cam.midLon += (target.midLon - cam.midLon) * aPan;
        cam.scale += (target.scale - cam.scale) * aZoom;
        cam.cos = Math.cos(cam.midLat * Math.PI / 180);
        cam.w = w;
        cam.h = h;
      } else {
        cam.w = w;
        cam.h = h;
      }
      mapBounds = cam;
      if (followFleet) syncChart();
    }
    function xy(lat, lon) {
      if (chartMap) {
        var pt = chartMap.latLngToContainerPoint([lat, lon]);
        return window.__dev2MapToScreen(pt.x, pt.y);
      }
      var b = mapBounds;
      return {
        x: (lon - b.midLon) * 111000 * b.cos * b.scale + b.w / 2,
        y: -(lat - b.midLat) * 111000 * b.scale + b.h / 2
      };
    }
    var lastHdg = {};
    var lastHdgAt = {};
    function hitBack(series, i) {
      var k = i;
      while (k >= 0 && series.lat[k] == null) k -= 1;
      return k;
    }
    function hitFwd(series, i) {
      var k = i;
      while (k < series.lat.length && series.lat[k] == null) k += 1;
      return k < series.lat.length ? k : -1;
    }
    function ptAt(series, i) {
      if (i < 0 || !series || series.lat[i] == null) return null;
      return { lat: series.lat[i], lon: series.lon[i], i: i };
    }
    function catmull(p0, p1, p2, p3, t) {
      var t2 = t * t;
      var t3 = t2 * t;
      function axis(a, b, c, d) {
        return 0.5 * ((2 * b) + (-a + c) * t + (2 * a - 5 * b + 4 * c - d) * t2 + (-a + 3 * b - 3 * c + d) * t3);
      }
      return {
        lat: axis(p0.lat, p1.lat, p2.lat, p3.lat),
        lon: axis(p0.lon, p1.lon, p2.lon, p3.lon)
      };
    }
    function sampleAt(series, ts) {
      if (!series) return null;
      if (typeof series.lat === "number") return { lat: series.lat, lon: series.lon, i: 0, j: 0 };
      var t = (ts - GRID_ORIGIN) / trail.step_ms;
      var i = hitBack(series, Math.min(series.lat.length - 1, Math.max(0, Math.floor(t))));
      if (i < 0) {
        var fwd = hitFwd(series, 0);
        if (fwd < 0) return null;
        return { lat: series.lat[fwd], lon: series.lon[fwd], i: fwd, j: fwd };
      }
      var j = hitFwd(series, i + 1);
      if (j < 0 || j - i > 2) {
        return { lat: series.lat[i], lon: series.lon[i], i: i, j: i };
      }
      var f = (t - i) / (j - i);
      if (f < 0) f = 0;
      if (f > 1) f = 1;
      return {
        lat: series.lat[i] + (series.lat[j] - series.lat[i]) * f,
        lon: series.lon[i] + (series.lon[j] - series.lon[i]) * f,
        i: i,
        j: j
      };
    }
    function headingAt(b, sample) {
      if (!b || !sample) return 0;
      if (sample.j != null && sample.j > sample.i && b.lat[sample.j] != null && b.lat[sample.i] != null) {
        return Math.atan2(b.lon[sample.j] - b.lon[sample.i], b.lat[sample.j] - b.lat[sample.i]) * 180 / Math.PI;
      }
      var k = hitBack(b, sample.i - 1);
      if (k < 0) return 0;
      return Math.atan2(b.lon[sample.i] - b.lon[k], b.lat[sample.i] - b.lat[k]) * 180 / Math.PI;
    }
    function blendHdg(sail, target) {
      if (target == null || isNaN(target)) return lastHdg[sail] || 0;
      var prev = lastHdg[sail];
      var now = Date.now();
      if (prev == null) {
        lastHdg[sail] = target;
        lastHdgAt[sail] = now;
        return target;
      }
      var dt = Math.min(0.05, (now - (lastHdgAt[sail] || now)) / 1000);
      lastHdgAt[sail] = now;
      var d = target - prev;
      while (d > 180) d -= 360;
      while (d < -180) d += 360;
      var k = playing ? (1 - Math.exp(-dt * 9)) : 1;
      var out = prev + d * k;
      lastHdg[sail] = out;
      return out;
    }
    var FIN_POS = {};
    (data.finish || []).forEach(function (f) {
      if (f && f.lat != null && f.lon != null) {
        FIN_POS[f.boat] = { lat: Number(f.lat), lon: Number(f.lon) };
      }
    });
    function posAt(sail, ts) {
      var b = trail.boats[sail];
      var pos = sampleAt(b, ts);
      if (!pos) return null;
      pos.hdg = blendHdg(sail, headingAt(b, pos));
      var ft = finishTs(sail);
      if (ft != null && ts >= ft) {
        if (!finishFlashUntil[sail]) finishFlashUntil[sail] = Date.now() + 10000;
        pos.finished = true;
      }
      return pos;
    }
    function markAt(k, ts) {
      return sampleAt(trail.marks[k], ts);
    }
    function metersPx(m) {
      return Math.max(4, m * mapBounds.scale);
    }
    function drawBoatIcon(p, hdg, fill, stroke, nose) {
      var r = 7;
      mapCtx.beginPath();
      mapCtx.arc(p.x, p.y, r, 0, Math.PI * 2);
      mapCtx.fillStyle = fill;
      mapCtx.fill();
      mapCtx.strokeStyle = stroke;
      mapCtx.lineWidth = 1.4;
      mapCtx.stroke();
      mapCtx.save();
      mapCtx.translate(p.x, p.y);
      mapCtx.rotate(((hdg || 0) + (window.__dev2MapSpin || 0)) * Math.PI / 180);
      mapCtx.beginPath();
      mapCtx.moveTo(0, -r - 3.6);
      mapCtx.lineTo(3.1, -r + 1.2);
      mapCtx.lineTo(-3.1, -r + 1.2);
      mapCtx.closePath();
      mapCtx.fillStyle = nose || "#ffffff";
      mapCtx.fill();
      mapCtx.restore();
    }
    function tailHits(b, ts) {
      var sail = Object.keys(trail.boats).find(function (id) { return trail.boats[id] === b; });
      // West Coast trackers can gap 5–15+ min — keep a long tail so every boat (incl. 1st–3rd) shows one.
      var windowMs = compactBoard() ? (90 * 60 * 1000) : (15 * 60 * 1000);
      var fromFixes = (data.gps_fixes[sail] || []).filter(function (fix) {
        return fix[0] <= ts && ts - fix[0] <= windowMs;
      }).map(function (fix) { return { lat: fix[1], lon: fix[2] }; });
      if (fromFixes.length >= 2) return fromFixes;
      // Fallback: sample packed trail arrays so sparse YB boats still get a visible tail.
      var series = b || (trail.boats && trail.boats[sail]);
      if (!series || !series.lat || !series.lat.length) return fromFixes;
      var out = [];
      var step = trail.step_ms || 5000;
      var origin = typeof GRID_ORIGIN !== "undefined" ? GRID_ORIGIN : (trail.grid_start_ts_ms != null ? trail.grid_start_ts_ms : GUN_TS);
      var i;
      for (i = 0; i < series.lat.length; i++) {
        if (series.lat[i] == null || series.lon[i] == null) continue;
        var tFix = origin + i * step;
        if (tFix > ts) break;
        if (ts - tFix > windowMs) continue;
        out.push({ lat: series.lat[i], lon: series.lon[i] });
      }
      return out.length >= 2 ? out : fromFixes;
    }
    function tailsCleared() {
      return tailsUntil < 0;
    }
    function armTailClear() {
      if (!tailsUntil) tailsUntil = Date.now() + TAIL_CLEAR_MS;
    }
    function resetTails(ts) {
      
      tailsUntil = 0;
    }
    function finishPulseActive(sail) {
      var until = finishFlashUntil[sail];
      return until && Date.now() < until;
    }
    function anyFinishPulse() {
      var now = Date.now();
      return Object.keys(finishFlashUntil).some(function (sail) {
        return finishFlashUntil[sail] > now;
      });
    }
    function drawFinishHalo(p, sail) {
      if (!finishPulseActive(sail)) return;
      var u = (Date.now() % 1600) / 1600;
      var wave = 0.5 - 0.5 * Math.cos(u * Math.PI * 2);
      mapCtx.beginPath();
      mapCtx.arc(p.x, p.y, 9 + 6 * wave, 0, Math.PI * 2);
      mapCtx.strokeStyle = "rgba(251,191,36," + (0.9 - 0.55 * wave) + ")";
      mapCtx.lineWidth = 2.6;
      mapCtx.stroke();
    }
    function drawTail(sail, ts) {
      // Always draw for every boat with history — including ORC/real 1st–3rd.
      var b = trail.boats[sail];
      var hits = tailHits(b, ts);
      if (hits.length < 2) return;
      var hot = ocsPending(sail, ts);
      var fill = boatPaint(sail, hot).fill;
      if (overlay.dots !== false) {
        var r = Math.max(1.6, tailBudget(chartMap).w * 0.65);
        for (var d = 0; d < hits.length; d++) {
          var pt = xy(hits[d].lat, hits[d].lon);
          var u = d / Math.max(1, hits.length - 1);
          mapCtx.beginPath();
          mapCtx.arc(pt.x, pt.y, r, 0, Math.PI * 2);
          mapCtx.fillStyle = rgbaHex(fill, 0.35 + 0.65 * u * u);
          mapCtx.fill();
        }
        return;
      }
      var budgetPx = 42;
      var head = xy(hits[hits.length - 1].lat, hits[hits.length - 1].lon);
      mapCtx.save();
      mapCtx.lineWidth = 1.5;
      mapCtx.setLineDash([2, 2]);
      mapCtx.lineCap = "round";
      mapCtx.strokeStyle = rgbaHex(fill, 0.88);
      mapCtx.beginPath();
      mapCtx.moveTo(head.x, head.y);
      for (var i = hits.length - 2; i >= 0 && budgetPx > 0; i--) {
        var next = xy(hits[i].lat, hits[i].lon);
        var length = Math.hypot(next.x - head.x, next.y - head.y);
        if (!length) continue;
        var portion = Math.min(1, budgetPx / length);
        mapCtx.lineTo(head.x + (next.x - head.x) * portion, head.y + (next.y - head.y) * portion);
        budgetPx -= length;
        head = next;
      }
      mapCtx.stroke();
      mapCtx.restore();
    }
    function drawGate(line, color, label, pinLabel, rcLabel) {
      if (!line || !line.left || !line.right) return;
      var a = xy(line.left.lat, line.left.lon);
      var b = xy(line.right.lat, line.right.lon);
      mapCtx.beginPath();
      mapCtx.moveTo(a.x, a.y);
      mapCtx.lineTo(b.x, b.y);
      mapCtx.strokeStyle = color;
      mapCtx.lineWidth = 2.4;
      mapCtx.setLineDash([7, 4]);
      mapCtx.stroke();
      mapCtx.setLineDash([]);
      mapCtx.beginPath();
      mapCtx.arc(a.x, a.y, 4, 0, Math.PI * 2);
      mapCtx.fillStyle = color;
      mapCtx.fill();
      mapCtx.fillStyle = "#e2e8f0";
      mapCtx.font = "bold 9px sans-serif";
      mapCtx.fillRect(b.x - 7, b.y - 5, 14, 10);
      mapCtx.strokeStyle = color;
      mapCtx.lineWidth = 1;
      mapCtx.strokeRect(b.x - 7, b.y - 5, 14, 10);
      mapCtx.fillStyle = "#0b1b33";
      mapCtx.fillText(rcLabel || "RC", b.x - 6, b.y + 3);
      mapCtx.fillStyle = "#ffffff";
      mapCtx.font = "bold 10px sans-serif";
      mapCtx.fillText(pinLabel || "Pin", a.x + 6, a.y - 6);
      if (label) mapCtx.fillText(label, (a.x + b.x) / 2 + 6, (a.y + b.y) / 2 - 6);
    }
    function markPassList() {
      var out = [];
      for (var i = 0; i < PASSES.length; i++) {
        var p = PASSES[i];
        if (!p) continue;
        if (p.id === "ST" || p.label === "ST") continue;
        out.push(p);
      }
      return out;
    }
    function boatsRounded(pass, ts) {
      var n = 0;
      var first = null;
      if (!pass || !pass.boats) return { n: 0, first: null };
      for (var i = 0; i < pass.boats.length; i++) {
        var b = pass.boats[i];
        var t = b.ts;
        if (t != null && t <= ts) {
          n += 1;
          if (!first) first = b.boat;
        }
      }
      return { n: n, first: first };
    }
    function passMarkKey(pass) {
      if (!pass) return "1";
      if (pass.id === "FIN" || pass.label === "Fin") return "3";
      if (pass.label === "Pin" || Number(pass.mark) === 4) return "4";
      return String(pass.mark || "1");
    }
    function completedPasses(sail, ts) {
      var n = 0;
      var list = markPassList();
      for (var i = 0; i < list.length; i++) {
        var t = tsAtPass(list[i], sail);
        if (t != null && t <= ts) n += 1;
        else break;
      }
      return n;
    }
    function nextPassFor(sail, ts) {
      var list = markPassList();
      for (var i = 0; i < list.length; i++) {
        var t = tsAtPass(list[i], sail);
        if (t == null || t > ts) return list[i];
      }
      return list.length ? list[list.length - 1] : null;
    }
    function leaderLineState(ts) {
      var fleet = Object.keys(trail.boats || {}).length || Object.keys(BOATS).length;
      var list = markPassList();
      for (var i = 0; i < list.length; i++) {
        var st = boatsRounded(list[i], ts);
        if (st.n < fleet) {
          var first = st.first;
          /* Hold previous mark's first-rounder until someone actually rounds this mark */
          if (!first && i > 0) first = boatsRounded(list[i - 1], ts).first;
          return {
            pass: list[i],
            first: first,
            rounded: st.n,
            fleet: fleet,
            key: passMarkKey(list[i])
          };
        }
      }
      var last = list[list.length - 1];
      return last ? {
        pass: last,
        first: boatsRounded(last, ts).first,
        rounded: fleet,
        fleet: fleet,
        key: passMarkKey(last)
      } : null;
    }
    function drawHaloEnd(pt, kind, caption, extra) {
      if (!pt) return;
      var p = xy(pt.lat, pt.lon);
      var r = Math.max(16, Math.min(28, metersPx(12)));
      mapCtx.beginPath();
      mapCtx.arc(p.x, p.y, r, 0, Math.PI * 2);
      mapCtx.fillStyle = "rgba(148,163,184,0.22)";
      mapCtx.fill();
      mapCtx.strokeStyle = "rgba(226,232,240,0.35)";
      mapCtx.lineWidth = 1;
      mapCtx.stroke();
      mapCtx.beginPath();
      mapCtx.arc(p.x, p.y, 7, 0, Math.PI * 2);
      if (kind === "start-rc") {
        mapCtx.fillStyle = "#2563eb";
        mapCtx.fill();
        mapCtx.beginPath();
        mapCtx.arc(p.x, p.y, 7, 0, Math.PI, false);
        mapCtx.fillStyle = "#dc2626";
        mapCtx.fill();
      } else if (kind === "finish") {
        mapCtx.strokeStyle = "#22c55e";
        mapCtx.lineWidth = 2.4;
        mapCtx.stroke();
        mapCtx.beginPath();
        mapCtx.moveTo(p.x - 4, p.y);
        mapCtx.lineTo(p.x + 4, p.y);
        mapCtx.moveTo(p.x, p.y - 4);
        mapCtx.lineTo(p.x, p.y + 4);
        mapCtx.stroke();
      } else {
        mapCtx.strokeStyle = "#ef4444";
        mapCtx.lineWidth = 2.4;
        mapCtx.stroke();
      }
      mapCtx.fillStyle = "#ffffff";
      mapCtx.font = "bold 10px sans-serif";
      mapCtx.textAlign = "center";
      mapCtx.fillText(caption, p.x, p.y + r + 11);
      if (extra) {
        mapCtx.font = "9px sans-serif";
        mapCtx.fillStyle = "#e2e8f0";
        mapCtx.fillText(extra, p.x, p.y + r + 22);
      }
      mapCtx.textAlign = "start";
    }
    function drawNumberedMark(pos, lab, focus) {
      if (!pos) return;
      var p = xy(pos.lat, pos.lon);
      var r = focus ? 20 : 16;
      mapCtx.beginPath();
      mapCtx.arc(p.x, p.y, r, 0, Math.PI * 2);
      mapCtx.fillStyle = "rgba(148,163,184,0.28)";
      mapCtx.fill();
      mapCtx.fillStyle = focus ? "#f8fafc" : "#e2e8f0";
      mapCtx.fillRect(p.x - 8, p.y - 8, 16, 16);
      mapCtx.strokeStyle = "#0f172a";
      mapCtx.lineWidth = 1.2;
      mapCtx.strokeRect(p.x - 8, p.y - 8, 16, 16);
      mapCtx.fillStyle = "#0f172a";
      mapCtx.font = "bold 11px sans-serif";
      mapCtx.textAlign = "center";
      mapCtx.textBaseline = "middle";
      mapCtx.fillText(String(lab), p.x, p.y + 0.5);
      mapCtx.textAlign = "start";
      mapCtx.textBaseline = "alphabetic";
    }
    function drawSailfishCourse(ts) {
      var sl = trail.start_line;
      var fl = trail.finish_line;
      var m1 = markAt("1", ts);
      if (sl && sl.left && sl.right) {
        var a = xy(sl.left.lat, sl.left.lon);
        var b = xy(sl.right.lat, sl.right.lon);
        mapCtx.save();
        mapCtx.setLineDash([6, 5]);
        mapCtx.strokeStyle = "rgba(248,250,252,0.92)";
        mapCtx.lineWidth = 1.6;
        mapCtx.beginPath();
        mapCtx.moveTo(a.x, a.y);
        mapCtx.lineTo(b.x, b.y);
        mapCtx.stroke();
        var mid = { lat: (sl.left.lat + sl.right.lat) / 2, lon: (sl.left.lon + sl.right.lon) / 2 };
        if (m1) {
          var toward = destPoint(mid, bearingDeg(mid.lat, mid.lon, m1.lat, m1.lon), 220);
          var mp = xy(mid.lat, mid.lon);
          var tp = xy(toward.lat, toward.lon);
          mapCtx.beginPath();
          mapCtx.moveTo(mp.x, mp.y);
          mapCtx.lineTo(tp.x, tp.y);
          mapCtx.stroke();
          var brg = bearingDeg(m1.lat, m1.lon, sl.left.lat, sl.left.lon);
          var dm = distM(m1, sl.left);
          var lab = xy((m1.lat + sl.left.lat) / 2, (m1.lon + sl.left.lon) / 2);
          mapCtx.setLineDash([4, 4]);
          mapCtx.beginPath();
          mapCtx.moveTo(xy(m1.lat, m1.lon).x, xy(m1.lat, m1.lon).y);
          mapCtx.lineTo(a.x, a.y);
          mapCtx.stroke();
          mapCtx.setLineDash([]);
          mapCtx.fillStyle = "#f8fafc";
          mapCtx.font = "bold 10px sans-serif";
          mapCtx.fillText("∠" + Math.round(brg) + "° " + dm.toFixed(1) + "m", lab.x + 6, lab.y - 4);
        }
        mapCtx.restore();
        var lineM = distM(sl.left, sl.right);
        var pinBias = m1 ? Math.abs(distM(sl.left, m1) - distM(sl.right, m1)) : 0;
        drawHaloEnd(sl.left, "start-pin", "Start", "P#" + pinBias.toFixed(1) + "m/" + lineM.toFixed(1) + "m");
        drawHaloEnd(sl.right, "start-rc", "Start", "");
      }
      if (fl && fl.left) drawHaloEnd(fl.left, "finish", "Finish", "");
      if (fl && fl.right) drawHaloEnd(fl.right, "finish", "Finish", "");
      // West Coast draws labeled marks in drawWestCoastCourses (1 / C / F).
      if (!(data && (data.courses || data.mark_labels))) {
        Object.keys(trail.marks || {}).forEach(function (k) {
          drawNumberedMark(markAt(k, ts), k, k === focusMarkKey);
        });
      }
    }
    function passRankOf(pass, sail) {
      if (!pass || !pass.boats) return null;
      if (pass.id === "ST" || pass.label === "ST") {
        return START_RANK[sail] != null ? START_RANK[sail] : null;
      }
      for (var i = 0; i < pass.boats.length; i++) {
        if (pass.boats[i].boat === sail) return i + 1;
      }
      return null;
    }
    function stTime(sail) {
      for (var i = 0; i < PASSES.length; i++) {
        if (PASSES[i].id === "ST" || PASSES[i].label === "ST") return tsAtPass(PASSES[i], sail);
      }
      return null;
    }
    function ocsPending(sail, ts) {
      if (!OCS[sail]) return false;
      if (ts < GUN_TS) return false;
      var markedAt = OCS_TS[sail] != null ? OCS_TS[sail] : GUN_TS;
      if (ts < markedAt) return false;
      if (LEGAL_TS[sail] == null) return true;
      return ts < LEGAL_TS[sail];
    }
    function mapBadge(sail, ts) {
      ensureLiveRanks(ts);
      var livePlace = liveRankCache.bySail[sail];
      var startNo = START_RANK[sail] != null ? START_RANK[sail] : null;
      var liveNo = liveStartRank(sail, ts);
      var last = -1;
      var pending = ocsPending(sail, ts);
      for (var i = 0; i < PASSES.length; i++) {
        var p = PASSES[i];
        if ((p.id === "ST" || p.label === "ST") && pending) continue;
        var t = tsAtPass(p, sail);
        if ((p.id === "ST" || p.label === "ST") && LEGAL_TS[sail] != null) t = LEGAL_TS[sail];
        if (t != null && t <= ts) last = i;
      }
      /* West Coast public place = ORC expected finish; else real distance place */
      var orcPlace = liveRankCache.bySailCorr ? liveRankCache.bySailCorr[sail] : null;
      var place = (compactBoard() && orcPlace != null) ? orcPlace : (livePlace != null ? livePlace : null);
      var started = liveNo != null || livePlace != null || orcPlace != null;
      var leg = null;
      var total = null;
      if (livePlace != null && startNo != null) total = startNo - livePlace;
      else if (last > 0 && place != null) {
        var prev = passRankOf(PASSES[last - 1], sail);
        if (prev != null) leg = prev - place;
        if (startNo != null) total = startNo - place;
      }
      return {
        place: place,
        pending: pending,
        started: started,
        onMark: last > 0,
        finished: last > 0 && PASSES[last] && (PASSES[last].id === "FIN" || PASSES[last].label === "Fin"),
        leg: leg,
        total: total,
        isLeader: (compactBoard() && orcPlace === 1) /* class leader */
          ? true
          : (RACE_NO < 2
            ? (liveRankCache.leader && liveRankCache.leader.sail === sail)
            : (liveRankCache.overallLeader && liveRankCache.overallLeader.sail === sail)),
        overallPos: liveRankCache.overallBySail[sail] || null,
        racePlace: livePlace,
        orcPlace: orcPlace
      };
    }
    function drawDelta(x, y, delta, align) {
      if (delta == null) return x;
      var txt = delta > 0 ? "▲" + delta : delta < 0 ? "▼" + (-delta) : "■0";
      mapCtx.font = "bold 8px sans-serif";
      mapCtx.textAlign = align || "left";
      mapCtx.textBaseline = "middle";
      mapCtx.fillStyle = delta > 0 ? "#4ade80" : delta < 0 ? "#f87171" : "#cbd5e1";
      mapCtx.fillText(txt, x, y);
      return mapCtx.measureText(txt).width;
    }
    /* World Sailing series-leader colours: 1st yellow, 2nd blue, 3rd red (Regulation 20.4.3 bibs) */
    var OVERALL_STICKER = { 1: "#facc15", 2: "#2563eb", 3: "#dc2626" };
    function drawOverallStickerRing(p, pos) {
      if (!pos || pos > 3) return;
      var stroke = OVERALL_STICKER[pos];
      if (!stroke) return;
      mapCtx.beginPath();
      mapCtx.arc(p.x, p.y, 17, 0, Math.PI * 2);
      mapCtx.strokeStyle = stroke;
      mapCtx.lineWidth = 2.8;
      mapCtx.stroke();
    }
    function drawBoatLabel(p, hdg, sail, ts) {
      var club = mapBoatName(sail);
      var info = mapBadge(sail, ts);
      var paint = boatPaint(sail, info.pending);
      mapCtx.save();
      if (RACE_NO >= 2) drawOverallStickerRing(p, info.overallPos);
      else if (compactBoard() && info.orcPlace) drawOverallStickerRing(p, info.orcPlace);
      if (info.isLeader) {
        mapCtx.beginPath();
        mapCtx.arc(p.x, p.y, 14, 0, Math.PI * 2);
        mapCtx.strokeStyle = "rgba(250,204,21,0.95)";
        mapCtx.lineWidth = 2.4;
        mapCtx.stroke();
      }
      drawFinishHalo(p, sail);
      drawBoatIcon(p, hdg, paint.fill, paint.stroke, paint.nose);
      if (info.racePlace != null) {
        mapCtx.fillStyle = paint.ink;
        mapCtx.font = "bold 9px sans-serif";
        mapCtx.textAlign = "center";
        mapCtx.textBaseline = "middle";
        mapCtx.fillText(String(info.racePlace), p.x, p.y + 0.4);
      }
      if (info.leg != null && !info.finished) drawDelta(p.x - 12, p.y - 1, info.leg, "right");
      var lx = p.x + 12;
      var ly = p.y - 1;
      mapCtx.font = "bold 10px sans-serif";
      mapCtx.textAlign = "left";
      mapCtx.textBaseline = "middle";
      mapCtx.shadowColor = "rgba(0,0,0,0.9)";
      mapCtx.shadowBlur = 3;
      mapCtx.fillStyle = info.pending ? "#f87171" : paint.fill;
      mapCtx.fillText(club, lx, ly);
      mapCtx.shadowBlur = 0;
      if (info.total != null) {
        var cw = mapCtx.measureText(club).width;
        drawDelta(lx + cw + 3, ly, info.total, "left");
      }
      mapCtx.textAlign = "start";
      mapCtx.textBaseline = "alphabetic";
      mapCtx.restore();
    }
    var westCoastCourses = [[[-33.89753192753893,18.41572229938528],[-33.44426738844917,18.028816528607766],[-33.139508974449,17.863112422887436],[-32.80616351691655,17.781179069120192],[-32.7430452273906,17.79718203172286],[-32.17019510699156,18.133619788155485],[-32.74605261694749,17.80643423891505],[-32.80677916613182,17.793618003093517],[-33.03849257537811,17.840105166309268],[-33.06757129198087,17.91891479383848],[-33.06092483470805,17.962074941619957],[-33.047337688244944,17.982690200621914],[-33.0384271886421,17.98131460416661],[-33.024753011299175,17.971240040925043],[-33.01924757024426,17.953196189411585]],[[-33.89752883049161,18.415722060050967],[-33.43318792399562,17.992187613252216],[-32.709916958878026,17.621424214794704],[-33.06265186029924,17.89442260404636],[-33.067577213103846,17.918916110625503],[-33.06091215756527,17.962060712687446],[-33.047345814783135,17.98268651774049],[-33.038419610801995,17.98130831615447],[-33.02474844029647,17.971231031399384],[-33.01924307711522,17.95320968498163]]];
    function liveWestCoastCourses() {
      var courses = [];
      if (data && data.courses) {
        if (data.courses.ab && data.courses.ab.length) courses.push(data.courses.ab);
        if (data.courses.c && data.courses.c.length) courses.push(data.courses.c);
      } else if (data && data.course_nodes && data.course_nodes.length) {
        courses.push(data.course_nodes);
      }
      if (!courses.length) courses = westCoastCourses;
      return courses;
    }
    function drawWestCoastCourses() {
      mapCtx.save();
      // Course geometry stays under boat tails: pale, thin, low-alpha.
      liveWestCoastCourses().forEach(function (course, index) {
        var points = course.map(function (node) { return xy(node[0], node[1]); });
        var alpha = index === 0 ? 0.22 : 0.16;
        mapCtx.strokeStyle = "rgba(226,232,240," + alpha + ")";
        mapCtx.fillStyle = "rgba(226,232,240," + (alpha * 0.85).toFixed(3) + ")";
        mapCtx.lineWidth = 1.05;
        mapCtx.lineJoin = "round";
        mapCtx.lineCap = "round";
        mapCtx.setLineDash(index === 0 ? [4, 5] : [2, 6]);
        mapCtx.beginPath();
        points.forEach(function (p, i) { if (i) mapCtx.lineTo(p.x,p.y); else mapCtx.moveTo(p.x,p.y); });
        mapCtx.stroke();
        points.slice(1).forEach(function (p,i) {
          var prev=points[i], dx=p.x-prev.x, dy=p.y-prev.y, len=Math.hypot(dx,dy);
          if (len < 48) return;
          var x=(p.x+prev.x)/2, y=(p.y+prev.y)/2, ux=dx/len, uy=dy/len;
          mapCtx.beginPath();
          mapCtx.moveTo(x+3.5*ux,y+3.5*uy);
          mapCtx.lineTo(x-2.8*ux+2.2*uy,y-2.8*uy-2.2*ux);
          mapCtx.lineTo(x-2.8*ux-2.2*uy,y-2.8*uy+2.2*ux);
          mapCtx.closePath();
          mapCtx.fill();
        });
      });
      // Draw EVERY live mark (1=A, C=Class C, 2/F=Finish, A on C-pack) with label.
      var markLabels = (trail && (trail.course_mark_labels || trail.mark_labels)) || (data && data.course_mark_labels) || {};
      var drawn = {};
      Object.keys((trail && trail.marks) || {}).forEach(function (mk) {
        var series = trail.marks[mk];
        if (!series) return;
        var pt = (typeof series.lat === "number")
          ? { lat: series.lat, lon: series.lon }
          : sampleAt(series, PLAY_END_TS);
        if (!pt) return;
        // Skip alias "B" when "1"/"A" already drawn at same turning mark (A+B share SI mark).
        var key = pt.lat.toFixed(5) + "," + pt.lon.toFixed(5);
        if (drawn[key] && (mk === "B" || mk === "A")) return;
        drawn[key] = true;
        var lab = markLabels[mk] || mk;
        if (mk === "1" || lab === "1" || lab === "A" || lab === "A/B" || mk === "B") lab = "AB";
        drawNumberedMark(pt, lab, mk === focusMarkKey || mk === "1");
        var p = xy(pt.lat, pt.lon);
        var caption = (lab === "C" || mk === "C") ? "Mark C · Class C only"
          : (lab === "A/B" || mk === "1" || mk === "B" || mk === "A") ? "Mark A/B · Class A+B"
          : (lab === "F" || mk === "2") ? "Finish"
          : "Mark " + lab;
        mapCtx.fillStyle = "#f8fafc";
        mapCtx.font = "bold 10px sans-serif";
        mapCtx.textAlign = "center";
        mapCtx.shadowColor = "rgba(0,0,0,0.85)";
        mapCtx.shadowBlur = 3;
        mapCtx.fillText(caption, p.x, p.y + 18);
        mapCtx.shadowBlur = 0;
        mapCtx.textAlign = "start";
      });
      mapCtx.restore();
    }
    function drawMap(ts) {
      if (drawingMap) return;
      drawingMap = true;
      try {
      frameCam(ts);
      if (!mapCtx || !mapBounds) {
        return;
      }
      var w = mapBounds.w;
      var h = mapBounds.h;
      mapCtx.clearRect(0, 0, w, h);
      mapCtx.fillStyle = "rgba(0, 10, 24, 0.08)";
      mapCtx.fillRect(0, 0, w, h);
      if (overlay.marks) {
        drawWestCoastCourses();
        drawSailfishCourse(ts);
      }
      Object.keys(trail.boats || {}).forEach(function (sail) {
        drawTail(sail, ts);
      });
      if (trail.start_line && ts < GUN_TS + 5 * 60 * 1000 && overlay.marks === false) {
        var boatPts = [];
        Object.keys(trail.boats || {}).forEach(function (sail) {
          var bp = posAt(sail, ts);
          if (bp) boatPts.push(bp);
        });
        drawStartDirArrows(mapCtx, xy, trail.start_line.left, trail.start_line.right, markAt("1", ts), boatPts);
      }
      try { drawSailfishOverlays(ts); } catch (overlayErr) { console.warn("[dev2] overlay", overlayErr); }
      Object.keys(trail.boats || {}).forEach(function (sail) {
        var pos = posAt(sail, ts);
        if (!pos) return;
        var p = xy(pos.lat, pos.lon);
        drawBoatLabel(p, pos.hdg, sail, ts);
      });
      drawCourseLabel(ts);
      } catch (drawErr) {
        console.warn("[dev2] drawMap", drawErr);
      } finally {
        drawingMap = false;
      }
    }
    function destPoint(from, brg, meters) {
      var R = 6371000;
      var d = meters / R;
      var br = brg * Math.PI / 180;
      var lat1 = from.lat * Math.PI / 180;
      var lon1 = from.lon * Math.PI / 180;
      var lat2 = Math.asin(Math.sin(lat1) * Math.cos(d) + Math.cos(lat1) * Math.sin(d) * Math.cos(br));
      var lon2 = lon1 + Math.atan2(Math.sin(br) * Math.sin(d) * Math.cos(lat1), Math.cos(d) - Math.sin(lat1) * Math.sin(lat2));
      return { lat: lat2 * 180 / Math.PI, lon: lon2 * 180 / Math.PI };
    }
    function sogKts(sail, ts) {
      var b = trail.boats[sail];
      var now = sampleAt(b, ts);
      if (!now) return null;
      var prev = sampleAt(b, ts - 4000);
      if (!prev) return null;
      var m = distM(prev, now);
      return (m / 4) * 1.94384;
    }
    function courseAxis(ts) {
      var sl = trail.start_line;
      var startMid = sl && sl.left && sl.right
        ? { lat: (sl.left.lat + sl.right.lat) / 2, lon: (sl.left.lon + sl.right.lon) / 2 }
        : null;
      var leg = leaderLineState(ts);
      var key = (leg && leg.key) || focusMarkKey || "1";
      var target = markAt(key, ts) || markAt("1", ts) || markAt("3", ts);
      if (!target) {
        var keys = Object.keys(trail.marks || {});
        if (keys.length) target = markAt(keys[0], ts);
      }
      var windFrom = (target && startMid && target.lat != null && startMid.lat != null)
        ? bearingDeg(startMid.lat, startMid.lon, target.lat, target.lon)
        : 0;
      return { startMid: startMid, target: target, targetKey: key, windFrom: windFrom, leg: leg };
    }
    function boatHasFinished(sail, ts) {
      var i;
      for (i = 0; i < FINISH.length; i++) {
        if (FINISH[i].boat === sail && FINISH[i].ts != null && FINISH[i].ts <= ts) return true;
      }
      return false;
    }
    function isRetired(sail, ts) {
      if (!RETIRED[sail]) return false;
      var r = RETIRED[sail];
      return !r.ts || ts >= r.ts - 5000;
    }
    function currentRacePoints(sail, ts, bySail) {
      if (PROTEST_MODE === "official" && OFFICIAL_POINTS && OFFICIAL_POINTS[sail] != null &&
          (ts >= PLAY_END_TS - 5000 || isRetired(sail, ts) || officialCodeForRace(RACE_NO, sail))) {
        return OFFICIAL_POINTS[sail];
      }
      if (isRetired(sail, ts)) return DNF_POINTS;
      if (boatHasFinished(sail, ts) && FINISH_PLACE[sail] != null) {
        return FINISH_PLACE[sail];
      }
      return bySail[sail] != null ? bySail[sail] : DNF_POINTS;
    }
    function buildOverallState(rows, ts, bySail) {
      var scored = rows.map(function (r) {
        var prior = seriesNettBeforeCurrent(r.sail);
        var cur = currentRacePoints(r.sail, ts, bySail);
        return {
          sail: r.sail,
          pos: r.pos,
          prior: prior,
          cur: cur,
          total: prior + cur,
          raceRank: bySail[r.sail]
        };
      });
      scored.sort(function (a, b) {
        if (a.total !== b.total) return a.total - b.total;
        if (a.cur !== b.cur) return a.cur - b.cur;
        return (a.raceRank || 99) - (b.raceRank || 99);
      });
      var overallBySail = {};
      scored.forEach(function (r, i) { overallBySail[r.sail] = i + 1; });
      var top = scored[0] || null;
      return {
        overallBySail: overallBySail,
        overallLeader: top ? {
          sail: top.sail,
          pos: top.pos,
          nett: top.prior,
          racePlace: top.cur,
          total: top.total
        } : null
      };
    }
    function ensureLiveRanks(ts) {
      if (liveRankCache.ts === ts && liveRankCache.leader && liveRankCache.overallLeader && liveRankCache.bySail && liveRankCache.overallBySail) {
        return liveRankCache;
      }
      var axis = courseAxis(ts);
      var rows = [];
      Object.keys(trail.boats || {}).forEach(function (sail) {
        var pos = posAt(sail, ts);
        if (!pos) return;
        var fixes = data.gps_fixes[sail] || [];
        if (!fixes.length || fixes[0][0] > ts) return;
        var mark = data.waypoint_by_boat[sail];
        var start = {lat: -33.90, lon: 18.44};
        var secondLeg = distM(mark, data.finish_target);
        var remaining = data.rounded_at[sail] && data.rounded_at[sail] <= ts
          ? distM(pos, data.finish_target) : distM(pos, mark) + secondLeg;
        rows.push({sail: sail, pos: pos, done: 0, dtm: remaining / (distM(start, mark) + secondLeg)});
        return;
        var nxt = nextPassFor(sail, ts);
        var done = completedPasses(sail, ts);
        var markPos = nxt ? (markAt(passMarkKey(nxt), ts) || axis.target) : axis.target;
        var dtm = markPos ? distM(pos, markPos) : 1e12;
        rows.push({ sail: sail, pos: pos, dtm: dtm, done: done });
      });
      var finishedLocked = {};
      var fi;
      var useOfficialRace = PROTEST_MODE === "official" && OFFICIAL_RACE_RANK &&
        Object.keys(OFFICIAL_RACE_RANK).length && ts >= PLAY_END_TS - 5000;
      if (useOfficialRace) {
        Object.keys(OFFICIAL_RACE_RANK).forEach(function (sail) {
          if (OFFICIAL_RACE_RANK[sail] != null) finishedLocked[sail] = OFFICIAL_RACE_RANK[sail];
        });
      } else {
        for (fi = 0; fi < FINISH.length; fi++) {
          var fb = FINISH[fi];
          if (fb.boat && fb.ts != null && fb.ts <= ts && FINISH_PLACE[fb.boat] != null) {
            finishedLocked[fb.boat] = FINISH_PLACE[fb.boat];
          }
        }
      }
      var finishedN = Object.keys(finishedLocked).length;
      var bySail = {};
      Object.keys(finishedLocked).forEach(function (sail) {
        bySail[sail] = finishedLocked[sail];
      });
      var open = rows.filter(function (r) {
        if (isRetired(r.sail, ts)) return false;
        if (useOfficialRace && OFFICIAL_POINTS && OFFICIAL_POINTS[r.sail] >= DNF_POINTS) return false;
        return !boatHasFinished(r.sail, ts) && !(useOfficialRace && finishedLocked[r.sail] != null);
      });
      open.sort(function (a, b) {
        if (b.done !== a.done) return b.done - a.done;
        return a.dtm - b.dtm;
      });
      var nextRank = finishedN + 1;
      open.forEach(function (r) {
        bySail[r.sail] = nextRank;
        nextRank += 1;
      });
      // Retired boats take last places (e.g. 12th of 12) and show RET.
      rows.filter(function (r) { return isRetired(r.sail, ts); }).forEach(function (r) {
        bySail[r.sail] = nextRank;
        nextRank += 1;
      });

      // ORC ranks within CLASS A/B/C/Multihull (RCYC published style — each class has its own 1st).
      var tcfMap = data.tcf || {};
      var classMap = data.orc_class || {};
      var ybOrcRank = data.orc_rank || {};
      var bySailCorr = {};
      var bySailClass = {};
      var CLASS_ORDER = { "CLASS A": 1, "CLASS B": 2, "CLASS C": 3, "MULTIHULL": 4 };
      function boatClass(sail) {
        if (classMap[sail]) return classMap[sail];
        var meta = (data.boats || {})[sail] || {};
        var f = String(meta.fleet || "").toLowerCase();
        if (f.indexOf("class c") >= 0 || f === "c") return "CLASS C";
        if (f.indexOf("multi") >= 0) return "MULTIHULL";
        return "CLASS B";
      }
      function corrScore(sail, remainingM) {
        var tcf = Number(tcfMap[sail]);
        if (!(tcf > 0)) return null;
        var ft = finishTs(sail);
        if (ft != null && ft <= ts) return ((ft - GUN_TS) / 1000) * tcf;
        var yp = (data.yb_proj || {})[sail];
        if (yp && yp.eElapsedS != null && Number(yp.eElapsedS) > 0) return Number(yp.eElapsedS) * tcf;
        if (yp && yp.eElapsedR != null && Number(yp.eElapsedR) > 0) return Number(yp.eElapsedR) * tcf;
        var elapsed = Math.max(0, (ts - GUN_TS) / 1000);
        var kts = sogKts(sail, ts);
        var ms = (kts != null && kts > 0.4) ? kts * 0.514444 : 3.0;
        var rem = remainingM != null ? remainingM : 0;
        return (elapsed + (rem > 0 ? rem / ms : 0)) * tcf;
      }
      rows.forEach(function (r) {
        r.orcClass = boatClass(r.sail);
        bySailClass[r.sail] = r.orcClass;
        var mark = data.waypoint_by_boat && data.waypoint_by_boat[r.sail];
        var start = { lat: -33.90, lon: 18.44 };
        var secondLeg = (mark && data.finish_target) ? distM(mark, data.finish_target) : 0;
        var courseLen = mark ? (distM(start, mark) + secondLeg) : 0;
        var remaining;
        if (data.rounded_at && data.rounded_at[r.sail] && data.rounded_at[r.sail] <= ts && data.finish_target) {
          remaining = distM(r.pos, data.finish_target);
        } else if (mark && data.finish_target) {
          remaining = distM(r.pos, mark) + secondLeg;
        } else {
          remaining = (r.dtm || 0) * (courseLen || 1);
        }
        r.corr = corrScore(r.sail, remaining);
        // Prefer live YB class rankS when present.
        if (ybOrcRank[r.sail] != null) bySailCorr[r.sail] = Number(ybOrcRank[r.sail]);
      });
      // Recompute per-class ORC for anyone missing yb rankS; also re-rank real place within class.
      var bySailInClass = {};
      Object.keys(CLASS_ORDER).forEach(function (cls) {
        var grp = rows.filter(function (r) { return r.orcClass === cls; });
        if (!grp.length) return;
        // Real (distance) ranks within class
        var openReal = grp.filter(function (r) { return !isRetired(r.sail, ts) && !boatHasFinished(r.sail, ts); })
          .sort(function (a, b) {
            if (b.done !== a.done) return b.done - a.done;
            return a.dtm - b.dtm;
          });
        var finReal = grp.filter(function (r) { return boatHasFinished(r.sail, ts) && !isRetired(r.sail, ts); });
        var retReal = grp.filter(function (r) { return isRetired(r.sail, ts); });
        var rn = 1;
        finReal.forEach(function (r) { bySailInClass[r.sail] = rn; rn += 1; });
        openReal.forEach(function (r) { bySailInClass[r.sail] = rn; rn += 1; });
        retReal.forEach(function (r) { bySailInClass[r.sail] = rn; rn += 1; });
        // ORC within class if not supplied by YB
        var need = grp.filter(function (r) { return bySailCorr[r.sail] == null; });
        if (need.length) {
          var finC = need.filter(function (r) { return boatHasFinished(r.sail, ts) && !isRetired(r.sail, ts) && r.corr != null; })
            .sort(function (a, b) { return a.corr - b.corr; });
          var openC = need.filter(function (r) { return !boatHasFinished(r.sail, ts) && !isRetired(r.sail, ts) && r.corr != null; })
            .sort(function (a, b) { return a.corr - b.corr; });
          var openN = need.filter(function (r) { return !boatHasFinished(r.sail, ts) && !isRetired(r.sail, ts) && r.corr == null; });
          var retC = need.filter(function (r) { return isRetired(r.sail, ts); });
          var cn = 1;
          // continue after existing yb ranks in this class
          grp.forEach(function (r) {
            if (bySailCorr[r.sail] != null && bySailCorr[r.sail] >= cn) cn = bySailCorr[r.sail] + 1;
          });
          // Better: assign only missing, using full class order
          var ordered = grp.slice().sort(function (a, b) {
            var ra = bySailCorr[a.sail];
            var rb = bySailCorr[b.sail];
            if (ra != null && rb != null) return ra - rb;
            if (ra != null) return -1;
            if (rb != null) return 1;
            var aRet = isRetired(a.sail, ts) ? 1 : 0;
            var bRet = isRetired(b.sail, ts) ? 1 : 0;
            if (aRet !== bRet) return aRet - bRet;
            if (a.corr != null && b.corr != null) return a.corr - b.corr;
            if (a.corr != null) return -1;
            if (b.corr != null) return 1;
            return a.dtm - b.dtm;
          });
          ordered.forEach(function (r, i) { bySailCorr[r.sail] = i + 1; });
        } else {
          // Normalize yb ranks to dense 1..n in case of gaps
          var ordered2 = grp.slice().sort(function (a, b) {
            return (bySailCorr[a.sail] || 99) - (bySailCorr[b.sail] || 99);
          });
          ordered2.forEach(function (r, i) { bySailCorr[r.sail] = i + 1; });
        }
      });
      // West Coast: use class-local real ranks for R column
      if (Object.keys(bySailInClass).length) {
        Object.keys(bySailInClass).forEach(function (sail) { bySail[sail] = bySailInClass[sail]; });
      }

      rows.sort(function (a, b) {
        var oa = CLASS_ORDER[a.orcClass] || 9;
        var ob = CLASS_ORDER[b.orcClass] || 9;
        if (oa !== ob) return oa - ob;
        var ca = bySailCorr[a.sail] || 99;
        var cb = bySailCorr[b.sail] || 99;
        if (ca !== cb) return ca - cb;
        return (bySail[a.sail] || 99) - (bySail[b.sail] || 99);
      });
      var raceLeader = rows[0] || null;
      var overallState;
      if (RACE_NO < 2) {
        /* Race 1: no prior nett — overall = this race only */
        overallState = {
          overallBySail: {},
          overallLeader: raceLeader
        };
        Object.keys(bySail).forEach(function (sail) {
          overallState.overallBySail[sail] = bySail[sail];
        });
      } else {
        overallState = buildOverallState(rows, ts, bySail);
      }
      liveRankCache = {
        ts: ts,
        bySail: bySail,
        bySailCorr: bySailCorr,
        bySailClass: bySailClass,
        overallBySail: overallState.overallBySail,
        order: rows,
        leader: raceLeader,
        overallLeader: overallState.overallLeader,
        target: axis.target,
        targetKey: axis.targetKey,
        startMid: axis.startMid,
        windFrom: axis.windFrom,
        leg: axis.leg
      };
      return liveRankCache;
    }
    function overallGain(sail, ts) {
      var live = ensureLiveRanks(ts);
      var cur = live.overallBySail[sail];
      var start = OVERALL_AT_GUN[sail];
      if (cur == null || start == null) return null;
      return start - cur;
    }
    function drawSailfishOverlays(ts) {
      if (!mapCtx || !mapBounds) return;
      var live = ensureLiveRanks(ts);
      var target = live.target;
      var windFrom = live.windFrom || 0;
      var raceLeader = live.leader;
      var overall = live.overallLeader;
      if (RACE_NO < 2) overall = raceLeader;
      var sameLead = !raceLeader || !overall || overall.sail === raceLeader.sail;

      if (overlay.leaderline && overall && target) {
        var lp = xy(overall.pos.lat, overall.pos.lon);
        mapCtx.save();
        mapCtx.fillStyle = "#facc15";
        mapCtx.font = "bold 10px sans-serif";
        mapCtx.fillText("LEADER " + mapBoatName(overall.sail), lp.x + 14, lp.y - (sameLead ? 14 : 24));
        mapCtx.restore();
      }

      /* Front line: perpendicular through live race leader (rank 1 this race) */
      if (overlay.frontline !== false && raceLeader && target) {
        var courseBrg = bearingDeg(raceLeader.pos.lat, raceLeader.pos.lon, target.lat, target.lon);
        var leftPt = destPoint(raceLeader.pos, courseBrg - 90, 700);
        var rightPt = destPoint(raceLeader.pos, courseBrg + 90, 700);
        var a = xy(leftPt.lat, leftPt.lon);
        var b = xy(rightPt.lat, rightPt.lon);
        mapCtx.save();
        mapCtx.setLineDash([2, 4]);
        mapCtx.strokeStyle = "rgba(248,113,113,0.9)";
        mapCtx.lineWidth = 2;
        mapCtx.beginPath();
        mapCtx.moveTo(a.x, a.y);
        mapCtx.lineTo(b.x, b.y);
        mapCtx.stroke();
        mapCtx.setLineDash([]);
        if (!sameLead) {
          mapCtx.fillStyle = "rgba(248,113,113,0.95)";
          mapCtx.font = "bold 10px sans-serif";
          var fp = xy(raceLeader.pos.lat, raceLeader.pos.lon);
          mapCtx.fillText("FRONT " + mapBoatName(raceLeader.sail), fp.x + 14, fp.y - 8);
        }
        mapCtx.restore();
      }

      /* Wind compass — always top-right of map canvas */
      if (overlay.windCompass) {
        var cx = Math.max(48, mapBounds.w - 48);
        var cy = 48;
        mapCtx.save();
        mapCtx.beginPath();
        mapCtx.arc(cx, cy, 28, 0, Math.PI * 2);
        mapCtx.fillStyle = "rgba(15,23,42,0.82)";
        mapCtx.fill();
        mapCtx.strokeStyle = "#38bdf8";
        mapCtx.lineWidth = 2.5;
        mapCtx.stroke();
        mapCtx.translate(cx, cy);
        mapCtx.rotate(windFrom * Math.PI / 180);
        mapCtx.beginPath();
        mapCtx.moveTo(0, -22);
        mapCtx.lineTo(7, 10);
        mapCtx.lineTo(0, 5);
        mapCtx.lineTo(-7, 10);
        mapCtx.closePath();
        mapCtx.fillStyle = "#f97316";
        mapCtx.fill();
        mapCtx.restore();
        mapCtx.fillStyle = "#f8fafc";
        mapCtx.font = "bold 11px sans-serif";
        mapCtx.textAlign = "center";
        mapCtx.fillText("WIND", cx, cy + 44);
        mapCtx.fillText(Math.round(windFrom) + "°", cx, cy + 58);
        mapCtx.textAlign = "start";
      }

      if (overlay.colSOG || overlay.colCOG) {
        Object.keys(trail.boats || {}).forEach(function (sail) {
          var pos = posAt(sail, ts);
          if (!pos) return;
          var p = xy(pos.lat, pos.lon);
          var bits = [];
          if (overlay.colSOG) {
            var k = sogKts(sail, ts);
            if (k != null) bits.push(k.toFixed(1) + "kt");
          }
          if (overlay.colCOG) bits.push(Math.round((pos.hdg + 360) % 360) + "°");
          if (!bits.length) return;
          mapCtx.fillStyle = "rgba(15,23,42,0.75)";
          mapCtx.font = "9px sans-serif";
          mapCtx.fillText(bits.join(" "), p.x + 10, p.y - 12);
        });
      }

      /* Pre-flagged possible protest (R6 pin traffic — tracking evidence) */
      if (PROTEST_FLAG_TS && Math.abs(ts - PROTEST_FLAG_TS) <= 45000) {
        var pinPt = (trail.finish_line && trail.finish_line.left) ||
          (trail.start_line && trail.start_line.left) || null;
        if (pinPt) {
          var pp = xy(pinPt.lat, pinPt.lon);
          mapCtx.save();
          mapCtx.strokeStyle = "rgba(251,146,60,0.95)";
          mapCtx.lineWidth = 2;
          mapCtx.setLineDash([4, 3]);
          mapCtx.beginPath();
          mapCtx.arc(pp.x, pp.y, 22, 0, Math.PI * 2);
          mapCtx.stroke();
          mapCtx.setLineDash([]);
          mapCtx.fillStyle = "rgba(251,146,60,0.95)";
          mapCtx.font = "bold 11px system-ui,sans-serif";
          mapCtx.fillText("⚑ Possible protest · 57:25", pp.x + 26, pp.y - 8);
          mapCtx.restore();
        }
      }
    }
    function courseFromTrail() {
      if (data.course && data.course.label) return data.course.label;
      var sl = trail.start_line;
      var fl = trail.finish_line;
      if (!sl || !sl.left || !trail.marks) return "";
      function mid(a, b) {
        return { lat: (a.lat + b.lat) / 2, lon: (a.lon + b.lon) / 2 };
      }
      function hav(a, b) {
        if (!a || !b) return null;
        var R = 6371000;
        var p1 = a.lat * Math.PI / 180;
        var p2 = b.lat * Math.PI / 180;
        var dphi = (b.lat - a.lat) * Math.PI / 180;
        var dl = (b.lon - a.lon) * Math.PI / 180;
        var x = Math.sin(dphi / 2) * Math.sin(dphi / 2) + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) * Math.sin(dl / 2);
        return 2 * R * Math.asin(Math.sqrt(x));
      }
      function markMid(k) {
        var s = trail.marks[k];
        if (!s || !s.lat) return null;
        var pts = [];
        for (var i = 0; i < s.lat.length; i++) {
          if (s.lat[i] != null) pts.push({ lat: s.lat[i], lon: s.lon[i] });
        }
        if (!pts.length) return null;
        var lo = Math.floor(pts.length * 0.2);
        var hi = Math.max(lo + 1, Math.floor(pts.length * 0.8));
        var slc = pts.slice(lo, hi);
        var lat = 0, lon = 0;
        for (var j = 0; j < slc.length; j++) { lat += slc[j].lat; lon += slc[j].lon; }
        return { lat: lat / slc.length, lon: lon / slc.length };
      }
      var start = mid(sl.left, sl.right);
      var finish = fl && fl.left && fl.right ? mid(fl.left, fl.right) : null;
      var m1 = markMid("1");
      var m2 = markMid("2");
      var d12 = hav(m1, m2);
      var d1s = hav(m1, start);
      var d2s = hav(m2, start);
      var sf = hav(start, finish);
      if (sf != null && sf < 50 && d12 != null && d12 < 250) return "Windward / Leeward";
      if (d12 != null && d12 > 400 && d1s != null && d2s != null && d1s > 800 && d2s > 800) return "Quadrangle";
      if (d1s != null && d1s > 800 && d2s != null && d2s < 800) return "Triangle";
      return "";
    }
    function fmtLiveClock(ms) {
      var a = Math.abs(Number(ms) || 0);
      var tenths = Math.floor(a / 100);
      var totalSec = Math.floor(tenths / 10);
      var t = tenths % 10;
      var h = Math.floor(totalSec / 3600);
      var m = Math.floor((totalSec % 3600) / 60);
      var s = totalSec % 60;
      /* Sailfish-style digital clock: HH:MM:SS.t (sign only for pre-gun) */
      var body = pad(h) + ":" + pad(m) + ":" + pad(s) + "." + t;
      return ms < 0 ? "−" + body : body;
    }
    function fitHudName(el, text) {
      if (!el) return;
      var t = (text || "").trim();
      var lines = /\s+\/\s+/.test(t) ? t.split(/\s+\/\s+/) : t.split(/\s+/);
      el.textContent = lines.length === 2 ? (lines[0] + "\n" + lines[1]) : t;
      el.style.fontSize = "";
    }
    function drawCourseLabel(ts) {
      var hud = document.getElementById("lipton-dev-map-hud");
      var nameEl = document.getElementById("lipton-dev-map-hud-name");
      var clockHud = document.getElementById("lipton-dev-map-hud-clock");
      if (!hud || !clockHud) return;
      var name = (courseFromTrail() || "").toUpperCase();
      var after = ts >= GUN_TS;
      clockHud.textContent = fmtLiveClock(ts - GUN_TS);
      hud.classList.toggle("is-after", after);
      hud.classList.toggle("is-nameless", !name);
      fitHudName(nameEl, name);
    }
    function setRateButtons() {
      if (rateEl) rateEl.textContent = RATE + "×";
      if (slowerBtn) slowerBtn.disabled = !trackerReady || RATE <= RATES[0];
      if (fasterBtn) fasterBtn.disabled = !trackerReady || RATE >= RATES[RATES.length - 1];
    }
    function bumpRate(dir) {
      var i = 0;
      var best = 0;
      for (i = 0; i < RATES.length; i++) {
        if (RATES[i] <= RATE) best = i;
      }
      var next = best + (dir > 0 ? 1 : -1);
      if (next < 0 || next >= RATES.length) return;
      RATE = RATES[next];
      lastWall = Date.now();
      setRateButtons();
    }
    function raceSpanMs() {
      return Math.max(1, PLAY_END_TS - PLAY_START_TS);
    }
    function syncScrub() {
      if (scrubbing || !scrubEl) return;
      var u = (playTs - PLAY_START_TS) / raceSpanMs();
      if (u < 0) u = 0;
      if (u > 1) u = 1;
      scrubEl.value = String(Math.round(u * 1000));
    }
    function applyScrub() {
      if (!scrubEl) return;
      if (!trackerReady) beginAfterTracker();
      playing = false;
      setPlayLabel();
      var ts = PLAY_START_TS + (Number(scrubEl.value) / 1000) * raceSpanMs();
      cancelRecallHorn();
      jump(ts);
      drawMap(playTs);
    }
    function setPlayLabel() {
      if (!playBtn) return;
      playBtn.disabled = !trackerReady;
      playBtn.classList.toggle("is-playing", !!(trackerReady && playing));
      var lab = !trackerReady ? "Wait" : (playing ? "Pause" : "Play");
      playBtn.title = lab;
      playBtn.setAttribute("aria-label", lab);
    }
    function visiblePassLimit(ts) {
      var max = 0;
      for (var i = 0; i < PASSES.length; i++) {
        for (var b = 0; b < PASSES[i].boats.length; b++) {
          if (PASSES[i].boats[b].ts <= ts) max = i;
        }
      }
      return max;
    }
    function skipLastLegDelta(limit, i) {
      return false;
    }
    function passHeadLabel(idx) {
      var p = PASSES[idx];
      if (!p) return "";
      if (p.id === "ST" || p.label === "ST") return "ST";
      if (p.id === "FIN" || p.label === "Fin") return "Fin";
      var pin = p.label === "Pin" || Number(p.mark) === 4;
      var n = 0;
      var mark = Number(p.mark);
      for (var i = 0; i <= idx; i++) {
        var q = PASSES[i];
        if (!q || q.id === "ST" || q.id === "FIN" || q.label === "ST" || q.label === "Fin") continue;
        if (pin) {
          if (q.label === "Pin" || Number(q.mark) === 4) n += 1;
        } else if (Number(q.mark) === mark) n += 1;
      }
      if (pin) return n <= 1 ? "Pin" : "Pin·" + n;
      var base = "M" + mark;
      return n <= 1 ? base : base + "·" + n;
    }
    var lastHeadKey = "";
    var marksDetailOpen = true;
    function passIsMark(p) {
      if (!p) return false;
      if (p.id === "ST" || p.label === "ST") return false;
      if (p.id === "FIN" || p.label === "Fin") return false;
      return true;
    }
    function passIsFin(p) {
      return p && (p.id === "FIN" || p.label === "Fin");
    }
    function fleetN() {
      return Object.keys(BOATS).length;
    }
    function boatsAtPass(passIdx, ts) {
      var n = 0;
      var last = null;
      var p = PASSES[passIdx];
      if (!p) return { n: 0, last: null };
      Object.keys(BOATS).forEach(function (boat) {
        var t = tsAtPass(p, boat);
        if (t != null && t <= ts) {
          n += 1;
          if (last == null || t > last) last = t;
        }
      });
      return { n: n, last: last };
    }
    function compactBoard() {
      return document.body.getAttribute("data-tracking-dev2") === "1";
    }
    function fmtLegGap(sec) {
      if (sec == null || !isFinite(sec)) return "—";
      if (Math.abs(sec) < 0.05) return "0.0";
      return (sec < 0 ? "−" : "+") + Math.abs(sec).toFixed(1);
    }
    function legGapSec(sail, ts) {
      var live = ensureLiveRanks(ts);
      var lead = live.leader;
      if (!lead) return null;
      var me = null;
      var i;
      for (i = 0; i < live.order.length; i++) {
        if (live.order[i].sail === sail) { me = live.order[i]; break; }
      }
      if (!me) return null;
      if (me.sail === lead.sail) return 0;
      var kts = sogKts(lead.sail, ts);
      var ms = (kts != null && kts > 0.5) ? kts * 0.514444 : 3;
      if (me.done === lead.done) return (me.dtm - lead.dtm) / ms;
      if (me.done < lead.done) return me.dtm / ms;
      return 0;
    }
    var FOLD_AFTER_MS = 10000;
    function passFolded(passIdx, ts) {
      if (passIdx < 1 || !PASSES[passIdx]) return false;
      var info = boatsAtPass(passIdx, ts);
      if (info.n < fleetN() || info.last == null) return false;
      return ts >= info.last + FOLD_AFTER_MS;
    }
    function showStCol(ts) {
      return !passFolded(1, ts);
    }
    function showDeltaAfter(i, ts, limit) {
      if (i >= limit) return false;
      if (passIsFin(PASSES[i + 1])) return true;
      return !passFolded(i + 1, ts);
    }
    function fillHead(limit) {
      if (!headRow) return;
      if (limit == null) limit = PASSES.length - 1;
      var ts = viewTs;
      var compact = compactBoard();
      var key = String(limit) + "|orc1" + (compact ? "|gap|start|ov" : (showStCol(ts) ? "|ST" : "|noST")) + (marksDetailOpen ? "|md1" : "|md0");
      for (var i = 0; i < limit; i++) key += showDeltaAfter(i, ts, limit) ? "|d" : "|f";
      if (key === lastHeadKey) return;
      lastHeadKey = key;
      var html = "<th class=\"rank-col\" title=\"Real rank (distance / course)\">R</th>";
      html += "<th class=\"orc-col\" title=\"ORC place within class (RCYC style)\">ORC</th>";
      html += "<th class=\"wc-meta-col\">Bow</th><th class=\"boat-name-col\">Boat</th><th class=\"club-col\">Club</th>";
      if (compact) {
        html += "<th class=\"timer-col\" title=\"Seconds behind the race leader on this leg\">Gap</th>";
        html += "<th class=\"start-rank-col\" title=\"Start position this race\">Start</th>";
        html += "<th class=\"place-delta-col\" title=\"Overall places gained (+) or lost (−) since race start\">O/all</th>";
      } else {
        html += "<th class=\"timer-col\" title=\"Seconds behind the race leader on this leg\">Gap</th>";
      }
      if (!compact || marksDetailOpen) {
        for (i = 0; i <= limit; i++) {
          if (i === 0 && !showStCol(ts)) continue;
          if (compact && i === 0) continue;
          var p = PASSES[i];
          var lab = passHeadLabel(i);
          var title = "Lap " + p.lap + " mark " + p.mark + " — confirmed rounding";
          if (p.id === "FIN" || p.label === "Fin") title = "Finish time. Overall places are in the column to the left.";
          else if (p.id === "ST" || p.label === "ST") title = "Seconds after first legal start.";
          else if (passFolded(i, ts)) title = lab + " places vs previous mark";
          html += "<th class=\"timer-col" + (passIsFin(p) ? " timer-col--fin" : "") + (passIsMark(p) ? " timer-col--mark" : "") + (!marksDetailOpen && passIsMark(p) && passFolded(i, ts) ? " timer-col--tight" : "") + "\" title=\"" + esc(title) + "\"><span class=\"ld-mark-lab\">" + esc(lab) + "</span></th>";
          if (showDeltaAfter(i, ts, limit)) {
            if (passIsFin(PASSES[i + 1])) {
              html += "<th class=\"place-delta-col ld-overall-head\" title=\"Overall places vs start (sum of mark gains and losses). Arrow shows or hides mark times.\" aria-label=\"Overall place change. Show or hide mark times.\">" +
                "<span class=\"ld-fin-legend\" aria-hidden=\"true\"><i class=\"ld-tri ld-tri--up\"></i><i class=\"ld-tri ld-tri--down\"></i></span>" +
                "<button type=\"button\" class=\"ld-mark-twist\" data-mark-twist=\"1\" aria-expanded=\"" + (marksDetailOpen ? "true" : "false") + "\" title=\"" + (marksDetailOpen ? "Hide mark times" : "Show mark times") + "\" aria-label=\"" + (marksDetailOpen ? "Hide mark times" : "Show mark times") + "\">" + (marksDetailOpen ? "▾" : "▸") + "</button></th>";
            } else {
              var nlab = passHeadLabel(i + 1);
              html += "<th class=\"place-delta-col\" title=\"Places gained or lost " + esc(lab) + " to " + esc(nlab) + "\" aria-label=\"Place change " + esc(lab) + " to " + esc(nlab) + "\">±</th>";
            }
          }
        }
      }
      headRow.innerHTML = html;
    }
    function tsAtPass(pass, boat) {
      if ((pass.id === "ST" || pass.label === "ST") && LEGAL_TS[boat] != null) {
        return LEGAL_TS[boat];
      }
      for (var i = 0; i < pass.boats.length; i++) {
        if (pass.boats[i].boat === boat) return pass.boats[i].ts;
      }
      return null;
    }
    function boatTimes(boat, ts) {
      var out = [];
      for (var i = 0; i < PASSES.length; i++) {
        var t = tsAtPass(PASSES[i], boat);
        out.push(t != null && t <= ts ? t : null);
      }
      return out;
    }
    function furthest(times) {
      var k = -1;
      for (var i = 0; i < times.length; i++) {
        if (times[i] != null) k = i;
      }
      if (k < 0) return { idx: -1, lab: null, ts: null, lap: 1 };
      var p = PASSES[k];
      return { idx: k, lab: passHeadLabel(k), ts: times[k], lap: p.lap };
    }
    function finishTs(boat) {
      for (var i = 0; i < FINISH.length; i++) {
        if (FINISH[i].boat === boat) return FINISH[i].ts;
      }
      return null;
    }
    function finCell(r, ts) {
      var ft = finishTs(r.boat);
      if (ft != null && ft <= ts) return fmtClock(ft - GUN_TS);
      return "";
    }
    function fmtBehindFirst(t) {
      if (ST_LEAD_TS == null) return "";
      var sec = (t - ST_LEAD_TS) / 1000;
      if (sec <= -0.05) return sec.toFixed(1);
      if (sec < 0.05) return "0.0";
      return "+" + sec.toFixed(1);
    }
    function knownLegSum(times) {
      var s = 0;
      for (var i = 1; i < times.length; i++) {
        if (times[i] != null && times[i - 1] != null) s += times[i] - times[i - 1];
      }
      return s;
    }
    function holeRemainder(times) {
      var st = times[0];
      var fin = times[times.length - 1];
      if (st == null || fin == null) return null;
      var rem = (fin - st) - knownLegSum(times);
      if (rem < 1500) return null;
      return rem;
    }
    function missingMarkIdx(times) {
      var miss = [];
      for (var i = 1; i < times.length - 1; i++) {
        if (times[i] == null) miss.push(i);
      }
      return miss;
    }
    var viewTs = PLAY_START_TS;
    function fleetMedianLeg(passIdx) {
      if (passIdx < 1 || !PASSES[passIdx - 1]) return null;
      var xs = [];
      var boats = PASSES[passIdx].boats || [];
      for (var k = 0; k < boats.length; k++) {
        var sail = boats[k].boat;
        var t = tsAtPass(PASSES[passIdx], sail);
        var p = tsAtPass(PASSES[passIdx - 1], sail);
        if (t == null || p == null || t > viewTs) continue;
        var d = t - p;
        if (d > 2000 && d < 2 * 3600 * 1000) xs.push(d);
      }
      if (xs.length < 3) return null;
      xs.sort(function (a, b) { return a - b; });
      return xs[Math.floor(xs.length / 2)];
    }
    function prevKnown(times, i) {
      for (var j = i - 1; j >= 0; j--) {
        if (times[j] != null) return { i: j, t: times[j] };
      }
      return null;
    }
    function nextKnown(times, i) {
      for (var k = i + 1; k < times.length; k++) {
        if (times[k] != null) return { i: k, t: times[k] };
      }
      return null;
    }
    function splitCell(times, i, boat) {
      var t = times[i];
      if (PASSES[i] && (PASSES[i].id === "ST" || PASSES[i].label === "ST")) {
        if (t == null) {
          return ocsPending(boat, viewTs) ? "OCS" : "";
        }
        var gap = fmtBehindFirst(t);
        if (OCS[boat]) return "OCS " + gap;
        return gap;
      }
      if (PASSES[i] && (PASSES[i].id === "FIN" || PASSES[i].label === "Fin")) {
        if (t == null) return "";
        return fmtClock(t - GUN_TS);
      }
      var med = fleetMedianLeg(i);
      if (t != null) {
        var prev = i > 0 ? times[i - 1] : null;
        if (prev != null) return fmtClock(t - prev);
        if (med != null) return fmtClock(med);
        return "";
      }
      var before = prevKnown(times, i);
      var after = nextKnown(times, i);
      if (before && after && after.i === i + 1) {
        var mashed = after.t - before.t;
        var nextMed = fleetMedianLeg(after.i);
        if (nextMed != null && mashed > nextMed * 1.8) return fmtClock(mashed - nextMed);
        if (med != null) return fmtClock(med);
        return fmtClock(mashed);
      }
      var miss = missingMarkIdx(times);
      if (miss.length === 1 && miss[0] === i) {
        var rem = holeRemainder(times);
        if (rem != null) return fmtClock(rem);
      }
      return "";
    }
    function pairRankMaps(ts) {
      var out = [];
      for (var i = 0; i < PASSES.length - 1; i++) {
        var a = PASSES[i];
        var b = PASSES[i + 1];
        var both = {};
        for (var x = 0; x < a.boats.length; x++) {
          var t1 = tsAtPass(a, a.boats[x].boat);
          if (t1 == null || t1 > ts) continue;
          var t2 = tsAtPass(b, a.boats[x].boat);
          if (t2 != null && t2 <= ts) both[a.boats[x].boat] = true;
        }
        function rankOf(pass) {
          var hit = [];
          for (var k = 0; k < pass.boats.length; k++) {
            var boat = pass.boats[k].boat;
            var t = tsAtPass(pass, boat);
            if (both[boat] && t != null && t <= ts) hit.push({ boat: boat, ts: t });
          }
          hit.sort(function (p, q) { return p.ts - q.ts; });
          var map = {};
          for (var n = 0; n < hit.length; n++) map[hit[n].boat] = n + 1;
          return map;
        }
        out.push({ prev: rankOf(a), next: rankOf(b) });
      }
      return out;
    }
    function deltaSpan(gained, flash) {
      if (gained == null) return "";
      var flashCls = flash && gained !== 0 ? " place-delta--flash" : "";
      var n;
      var cls;
      var label;
      var tri;
      if (gained > 0) {
        n = String(gained);
        cls = "place-delta--up";
        label = "Gained " + gained;
        tri = "up";
      } else if (gained < 0) {
        n = String(-gained);
        cls = "place-delta--down";
        label = "Lost " + n;
        tri = "down";
      } else {
        n = "0";
        cls = "place-delta--same";
        label = "No change";
        tri = "same";
      }
      return "<span class=\"place-delta " + cls + flashCls + "\" title=\"" + label + "\" aria-label=\"" + label + "\"><i class=\"ld-tri ld-tri--" + tri + "\" aria-hidden=\"true\"></i>" + n + "</span>";
    }
    function deltaGain(prevMap, nextMap, boat) {
      if (!prevMap || !nextMap) return null;
      var prev = prevMap[boat];
      var next = nextMap[boat];
      if (prev == null || next == null) return null;
      return prev - next;
    }
    function totalGain(boat, rankMaps) {
      if (!rankMaps || !rankMaps.length) return null;
      var sum = 0;
      var any = false;
      var i;
      for (i = 0; i < rankMaps.length; i++) {
        var g = deltaGain(rankMaps[i].prev, rankMaps[i].next, boat);
        if (g == null) continue;
        sum += g;
        any = true;
      }
      return any ? sum : null;
    }
    function rememberDelta(key, gained) {
      var flash = deltaSeen[key] !== gained;
      deltaSeen[key] = gained;
      return flash;
    }
    function deltaCell(boat, passIdx, prevMap, nextMap) {
      var gained = deltaGain(prevMap, nextMap, boat);
      if (gained == null) return "<td class=\"place-delta-col\"></td>";
      return "<td class=\"place-delta-col\">" + deltaSpan(gained, rememberDelta(boat + "|" + passIdx, gained)) + "</td>";
    }
    function foldMask(ts) {
      var mask = 0;
      var i;
      for (i = 1; i < PASSES.length; i++) {
        if (passFolded(i, ts)) mask |= (1 << i);
      }
      return mask;
    }
    function timerTd(r, i, rankMaps, ts) {
      var time = splitCell(r.times, i, r.boat);
      var p = PASSES[i];
      var isFin = passIsFin(p);
      var finCls = isFin ? " timer-col--fin" : "";
      if (isFin) return "<td class=\"timer-col" + finCls + "\">" + time + "</td>";
      if (!passFolded(i, ts)) return "<td class=\"timer-col\">" + time + "</td>";
      var gained = deltaGain(
        rankMaps[i - 1] && rankMaps[i - 1].prev,
        rankMaps[i - 1] && rankMaps[i - 1].next,
        r.boat
      );
      var flash = rememberDelta(r.boat + "|fold|" + i, gained);
      if (!marksDetailOpen) {
        return "<td class=\"timer-col timer-col--places\">" + deltaSpan(gained, flash) + "</td>";
      }
      return "<td class=\"timer-col timer-col--folded\">" + time + deltaSpan(gained, flash) + "</td>";
    }
    function boatHasStarted(boat, ts) {
      if (ts < GUN_TS) return false;
      if (ocsPending(boat, ts)) return true;
      return LEGAL_TS[boat] != null && ts >= LEGAL_TS[boat];
    }
    function boatStartTs(boat, ts) {
      if (ocsPending(boat, ts)) return GUN_TS;
      return LEGAL_TS[boat] != null ? LEGAL_TS[boat] : ts;
    }
    function resetRankPosts() {
      posted = {};
      postQueue = [];
      lastPostWall = 0;
      scrolledHome = false;
      if (postHoldTimer) {
        clearTimeout(postHoldTimer);
        postHoldTimer = null;
      }
      if (wrapEl) wrapEl.scrollTop = 0;
    }
    function syncPostQueue(rows, ts) {
      for (var i = 0; i < rows.length; i++) {
        var boat = rows[i].boat;
        if (posted[boat]) continue;
        var st = boatStartTs(boat, ts);
        if (!playing || scrubbing || ts - st > 3000) {
          posted[boat] = true;
          continue;
        }
        if (postQueue.indexOf(boat) < 0) postQueue.push(boat);
      }
    }
    function postIsDue() {
      if (!postQueue.length) return false;
      if (!playing || scrubbing) return true;
      return !lastPostWall || (Date.now() - lastPostWall >= POST_GAP_MS);
    }
    function takeDuePost() {
      if (!playing || scrubbing) {
        for (var i = 0; i < postQueue.length; i++) posted[postQueue[i]] = true;
        postQueue = [];
        return null;
      }
      if (!postIsDue()) return null;
      var boat = postQueue.shift();
      posted[boat] = true;
      lastPostWall = Date.now();
      return boat;
    }
    function rowByBoat(boat) {
      if (!tbody) return null;
      var nodes = tbody.querySelectorAll("tr[data-boat]");
      for (var i = 0; i < nodes.length; i++) {
        if (nodes[i].getAttribute("data-boat") === boat) return nodes[i];
      }
      return null;
    }
    function scrollTableTop() {
      if (!wrapEl) return;
      if (wrapEl.scrollTo) wrapEl.scrollTo({ top: 0, behavior: "smooth" });
      else wrapEl.scrollTop = 0;
    }
    function scrollNewRankIntoView(boat, shownN) {
      if (!wrapEl || !boat) return;
      if (shownN <= VISIBLE_BEFORE_SCROLL) {
        wrapEl.scrollTop = 0;
        return;
      }
      var row = rowByBoat(boat);
      if (!row) return;
      var wrapRect = wrapEl.getBoundingClientRect();
      var rowRect = row.getBoundingClientRect();
      var nextTop = wrapEl.scrollTop + (rowRect.bottom - wrapRect.bottom) + 6;
      if (nextTop < 0) nextTop = 0;
      if (wrapEl.scrollTo) wrapEl.scrollTo({ top: nextTop, behavior: "smooth" });
      else wrapEl.scrollTop = nextTop;
    }
    function holdThenScrollToRankOne(shownN) {
      if (!playing || scrubbing || scrolledHome || postHoldTimer) return;
      if (shownN < 17) return;
      postHoldTimer = setTimeout(function () {
        postHoldTimer = null;
        scrolledHome = true;
        scrollTableTop();
      }, POST_HOLD_MS);
    }
    function rowsAt(ts) {
      var names = {};
      Object.keys(BOATS).forEach(function (boat) { names[boat] = true; });
      Object.keys(trail.boats || {}).forEach(function (boat) { names[boat] = true; });
      PASSES.forEach(function (pass) {
        pass.boats.forEach(function (b) {
          names[b.boat] = true;
        });
      });
      var rows = Object.keys(names).filter(function (boat) {
        return boatHasStarted(boat, ts);
      }).map(function (boat) {
        var times = boatTimes(boat, ts);
        var far = furthest(times);
        return {
          boat: boat,
          times: times,
          farIdx: far.idx,
          farTs: far.ts,
          farLab: far.lab,
          farLap: far.lap
        };
      });
      rows.sort(function (a, b) {
        var live = ensureLiveRanks(ts);
        // West Coast: CLASS A→B→C→Multi, then ORC place within class (RCYC style).
        if (compactBoard() && live.bySailClass) {
          var CLASS_ORDER = { "CLASS A": 1, "CLASS B": 2, "CLASS C": 3, "MULTIHULL": 4 };
          var cA = CLASS_ORDER[live.bySailClass[a.boat]] || 9;
          var cB = CLASS_ORDER[live.bySailClass[b.boat]] || 9;
          if (cA !== cB) return cA - cB;
          var ocA = (live.bySailCorr && live.bySailCorr[a.boat]) || 99;
          var ocB = (live.bySailCorr && live.bySailCorr[b.boat]) || 99;
          if (ocA !== ocB) return ocA - ocB;
        }
        if (RACE_NO >= 2) {
          var oa = live.overallBySail[a.boat] || 99;
          var ob = live.overallBySail[b.boat] || 99;
          if (oa !== ob) return oa - ob;
        } else {
          var ra = live.bySail[a.boat] || 99;
          var rb = live.bySail[b.boat] || 99;
          if (ra !== rb) return ra - rb;
        }
        if (b.farIdx !== a.farIdx) return b.farIdx - a.farIdx;
        if (a.farTs != null && b.farTs != null && a.farTs !== b.farTs) return a.farTs - b.farTs;
        var ia = ident(a.boat);
        var ib = ident(b.boat);
        var ba = ia && ia.bow != null ? Number(ia.bow) : 99;
        var bb = ib && ib.bow != null ? Number(ib.bow) : 99;
        if (ba !== bb) return ba - bb;
        return String(a.boat).localeCompare(String(b.boat));
      });
      rows.forEach(function (r) {
        var live = ensureLiveRanks(ts);
        r.raceRank = live.bySail[r.boat] || null;
        r.orcRank = (live.bySailCorr && live.bySailCorr[r.boat]) || null;
        r.orcClass = (live.bySailClass && live.bySailClass[r.boat]) || null;
        r.overallRank = live.overallBySail[r.boat] || r.raceRank;
        r.rank = (compactBoard() && r.orcRank != null)
          ? r.orcRank
          : (RACE_NO >= 2 ? r.overallRank : r.raceRank);
        r.gap = legGapSec(r.boat, ts);
        r.startRank = START_RANK[r.boat] != null ? START_RANK[r.boat] : null;
        r.overallGain = overallGain(r.boat, ts);
      });
      return rows;
    }
    function leadMark(rows) {
      return rows.length ? rows[0].farLab : null;
    }
    function stateKey(rows, ts) {
      var passLimit = visiblePassLimit(ts);
      return "p" + passLimit + "|f" + foldMask(ts) + (marksDetailOpen ? "|md1" : "|md0") + "|" + rows.map(function (r) {
        var pending = ocsPending(r.boat, ts);
        var badge = mapBadge(r.boat, ts);
        var place = badge.place == null ? "" : badge.place;
        return [r.boat, pending ? "O" : "S", place, r.orcClass || "", r.rank || "", r.orcRank || "", r.raceRank || "", r.startRank || "", r.overallGain != null ? r.overallGain : "", r.farIdx, r.farTs || "", r.gap != null ? r.gap.toFixed(1) : ""].join(":");
      }).join("|");
    }
    function boatIconHtml(sail, ts, rank) {
      var pending = ocsPending(sail, ts);
      var retired = isRetired(sail, ts);
      var paint = boatPaint(sail, false);
      var label = retired ? "RET" : (rank != null ? String(rank) : (pending ? "OCS" : ""));
      var fs = (label === "OCS" || label === "RET") ? "5.2" : "8";
      var title = retired ? "RET" : (label ? (label === "OCS" ? "OCS" : "Rank " + label) : "Boat");
      return "<svg class=\"lipton-boat-dot\" viewBox=\"0 0 24 24\" aria-hidden=\"true\" title=\"" + esc(title) + "\">" +
        "<circle cx=\"12\" cy=\"13.2\" r=\"8.1\" fill=\"" + paint.fill + "\" stroke=\"#fff\" stroke-width=\"1.5\"/>" +
        "<polygon points=\"12,3 15.8,8.4 8.2,8.4\" fill=\"" + paint.fill + "\" stroke=\"#fff\" stroke-width=\"1.1\"/>" +
        "<text x=\"12\" y=\"16\" text-anchor=\"middle\" fill=\"" + paint.ink + "\" font-size=\"" + fs + "\" font-weight=\"800\">" + esc(label) + "</text>" +
        "</svg>";
    }
    function rowHtml(r, unroll, rankMaps, passLimit) {
      var id = ident(r.boat);
      var pending = ocsPending(r.boat, viewTs);
      var medal = "";
      // West Coast: reserve gold/silver/bronze for ORC 1st–3rd within class.
      var medalRank = compactBoard()
        ? r.orcRank
        : (RACE_NO >= 2 ? r.overallRank : r.raceRank);
      if (medalRank === 1) medal = " medal-gold";
      else if (medalRank === 2) medal = " medal-silver";
      else if (medalRank === 3) medal = " medal-bronze";
      var cls = medal + (unroll ? " lipton-unroll" : "") + (pending ? " ocs-pending" : "");
      var html = "<tr class=\"" + cls + "\" data-bow=\"" + esc(id ? id.bow : "") + "\" data-boat=\"" + esc(r.boat) + "\">";
      html += "<td class=\"rank-col\" title=\"Real rank (distance / course)\">" + boatIconHtml(r.boat, viewTs, r.raceRank) + "</td>";
      var tcfVal = (data.tcf && data.tcf[r.boat] != null) ? Number(data.tcf[r.boat]) : null;
      var orcTitle = (r.orcClass || "ORC") + " corrected place (updates live)" + (tcfVal ? (" · TCF " + tcfVal.toFixed(4)) : "");
      html += "<td class=\"orc-col\" title=\"" + esc(orcTitle) + "\">" + (isRetired(r.boat, viewTs) ? "RET" : (r.orcRank != null ? esc(String(r.orcRank)) : "—")) + "</td>";
      html += "<td class=\"wc-meta-col\">" + bowCell(id) + "</td>";
      html += "<td class=\"boat-name-col\">" + boatNameCell(id) + "</td>";
      html += "<td class=\"club-col\">" + clubCell(id, pending) + "</td>";
      html += "<td class=\"timer-col\" title=\"Seconds behind race leader this leg\">" + fmtLegGap(r.gap) + "</td>";
      if (compactBoard()) {
        html += "<td class=\"start-rank-col\" title=\"Start position this race\">" + (r.startRank != null ? esc(String(r.startRank)) : "—") + "</td>";
        html += "<td class=\"place-delta-col ld-overall-col\">" + deltaSpan(r.overallGain, rememberDelta(r.boat + "|ovgain", r.overallGain)) + "</td>";
      }
      if (!compactBoard() || marksDetailOpen) {
      for (var i = 0; i <= passLimit; i++) {
        if (i === 0 && !showStCol(viewTs)) continue;
        if (compactBoard() && i === 0) continue;
        html += timerTd(r, i, rankMaps, viewTs);
        if (showDeltaAfter(i, viewTs, passLimit)) {
          if (passIsFin(PASSES[i + 1])) {
            var net = totalGain(r.boat, rankMaps);
            html += "<td class=\"place-delta-col ld-overall-col\">" + deltaSpan(net, rememberDelta(r.boat + "|net", net)) + "</td>";
          } else {
            html += deltaCell(r.boat, i, rankMaps[i].prev, rankMaps[i].next);
          }
        }
      }
      }
      html += "</tr>";
      return html;
    }
    function setSailed(rows) {
      if (!sailedEl) {
        fillChecksum();
        return;
      }
      if (viewTs < GUN_TS) {
        sailedEl.textContent = RACE_LAB + " · gun " + GUN_CLOCK + " · T−5 · approaching start";
        fillChecksum();
        return;
      }
      if (!rows.length) {
        sailedEl.textContent = "Race " + RACE_NO + " · gun " + GUN_CLOCK + " · approaching start";
        fillChecksum();
        return;
      }
      var lead = rows[0];
      if (lead.farIdx < 0) {
        var ocsN = 0;
        rows.forEach(function (r) { if (ocsPending(r.boat, viewTs)) ocsN += 1; });
        if (ocsN) {
          sailedEl.textContent = RACE_LAB + " · gun " + GUN_CLOCK + " · OCS " + ocsN;
        } else {
          sailedEl.textContent = RACE_LAB + " · gun " + GUN_CLOCK + " · approaching start";
        }
        fillChecksum();
        return;
      }
      var n = 0;
      rows.forEach(function (r) { if (r.farIdx === lead.farIdx) n += 1; });
      var tot = PASSES[lead.farIdx] ? PASSES[lead.farIdx].boats.length : n;
      var p = PASSES[lead.farIdx];
      var isFin = p && (p.id === "FIN" || p.label === "Fin");
      var isSt = p && (p.id === "ST" || p.label === "ST");
      var lapBit = !isFin && !isSt && lead.farLap > 1 ? " · lap " + lead.farLap : "";
      var ocsBit = isSt && Object.keys(OCS).length ? " · OCS " + Object.keys(OCS).join(",") : "";
      var rankLab = isSt ? "start" : lead.farLab;
      sailedEl.textContent = (isSt ? RACE_LAB + " · gun " + GUN_CLOCK : RACE_LAB + " replay") + " · " + lead.farLab + lapBit + " · " + n + " of " + tot + " · rank by " + rankLab + ocsBit;
      fillChecksum();
    }
    function sanityReport() {
      var maps = pairRankMaps(PLAY_END_TS);
      var names = {};
      PASSES.forEach(function (p) {
        (p.boats || []).forEach(function (b) { names[b.boat] = true; });
      });
      var timeFail = [];
      var placeFail = [];
      var legFail = [];
      Object.keys(names).forEach(function (sail) {
        var times = boatTimes(sail, PLAY_END_TS);
        var last = null;
        for (var i = 0; i < times.length; i++) {
          if (times[i] == null) continue;
          if (last != null && times[i] <= last) {
            timeFail.push(clubCode(sail));
            break;
          }
          last = times[i];
        }
        var complete = times.length && times.every(function (t) { return t != null; });
        if (!complete) return;
        var deltaSum = 0;
        var deltaN = 0;
        for (var j = 0; j < maps.length; j++) {
          var a = maps[j].prev[sail];
          var b = maps[j].next[sail];
          if (a == null || b == null) continue;
          deltaSum += a - b;
          deltaN += 1;
        }
        var stRank = maps.length ? maps[0].prev[sail] : null;
        var finRank = maps.length ? maps[maps.length - 1].next[sail] : null;
        if (stRank != null && finRank != null && deltaN === maps.length && deltaSum !== stRank - finRank) {
          placeFail.push(clubCode(sail) + " " + stRank + "→" + finRank);
        }
        if (Math.abs((times[times.length - 1] - times[0]) - knownLegSum(times)) > 1) {
          legFail.push(clubCode(sail));
        }
      });
      return { timeFail: timeFail, placeFail: placeFail, legFail: legFail };
    }
    function fillChecksum() {
      if (!checksumEl) return;
      var cs = data.checksum || {};
      var bits = [];
      if (cs.ok) {
        bits.push("marks ok");
      } else if (cs.gaps && cs.gaps.length) {
        bits.push("gaps " + cs.gaps.map(function (g) {
          return g.id + " " + (g.missing || []).map(clubCode).join(" ");
        }).join(" · "));
      }
      var san = sanityReport();
      if (!san.placeFail.length) bits.push("± ok");
      else bits.push("± fail " + san.placeFail.join(" "));
      if (!san.timeFail.length && !san.legFail.length) bits.push("times ok");
      else {
        if (san.timeFail.length) bits.push("times " + san.timeFail.join(" "));
        if (san.legFail.length) bits.push("legs " + san.legFail.join(" "));
      }
      if (RACE_NO === 6 && PROTEST_META) {
        bits.push("R6 protests: 2 · DSQ KYC LDYC RNYC · pre-flag 57:25");
      }
      if (SERIES_CHECKSUM.ok === true) bits.push("series sheet ok");
      else if (SERIES_CHECKSUM.ok === false) bits.push("series sheet MISMATCH");
      var retNames = Object.keys(RETIRED);
      if (retNames.length) bits.push("RET " + retNames.map(clubCode).join(" "));
      if (SERIES_OFFICIAL && SERIES_OFFICIAL.ret_tracking) {
        var rt = SERIES_OFFICIAL.ret_tracking[String(RACE_NO)] || {};
        Object.keys(rt).forEach(function (sail) {
          if (RET_DETECT[sail]) bits.push("RET detect " + clubCode(sail));
          else if (!trail.boats || !trail.boats[sail]) bits.push("RET official " + clubCode(sail));
        });
      }
      checksumEl.textContent = bits.length ? "checksum " + bits.join(" · ") : "";
    }
    function clockText(ts, rows) {
      var clock = fmtClock(ts - GUN_TS);
      if (!rows.length) return clock + " · awaiting first GPS fix";
      return clock;
    }
    function render(ts) {
      viewTs = ts;
      var all = rowsAt(ts);
      syncPostQueue(all, ts);
      var justPosted = takeDuePost();
      var rows = all.filter(function (r) { return posted[r.boat]; });
      // Keep raceRank / orcRank from rowsAt; only set display index.
      rows.forEach(function (r, i) {
        r.displayOrder = i + 1;
        if (r.orcRank != null && compactBoard()) r.rank = r.orcRank;
        else if (r.raceRank != null) r.rank = r.raceRank;
        else r.rank = i + 1;
      });
      var rankMaps = pairRankMaps(ts);
      var passLimit = visiblePassLimit(ts);
      if (!rows.length) {
        tbody.innerHTML = "";
        if (wrapEl) setTableVisible(false);
        lastHeadKey = "";
        if (clockEl) clockEl.textContent = clockText(ts, rows);
        setSailed(rows);
        lastKey = stateKey(all, ts);
        drawMap(ts);
        syncScrub();
        return;
      }
      if (wrapEl) setTableVisible(true);
      fillHead(passLimit);
      var html = "";
      var prevClass = null;
      for (var i = 0; i < rows.length; i++) {
        var first = !seen[rows[i].boat];
        seen[rows[i].boat] = true;
        if (compactBoard() && rows[i].orcClass && rows[i].orcClass !== prevClass) {
          prevClass = rows[i].orcClass;
          html += "<tr class=\"wc-class-head\"><td colspan=\"8\">" + esc(prevClass) + "</td></tr>";
        }
        html += rowHtml(rows[i], first, rankMaps, passLimit);
      }
      tbody.innerHTML = html;
      if (clockEl) clockEl.textContent = clockText(ts, rows);
      setSailed(rows);
      lastKey = stateKey(all, ts);
      drawMap(ts);
      syncScrub();
      if (justPosted) {
        window.requestAnimationFrame(function () {
          scrollNewRankIntoView(justPosted, rows.length);
          holdThenScrollToRankOne(rows.length);
        });
      }
    }

    function jump(ts) {
      playTs = ts;
      lastWall = Date.now();
      lastKey = "";
      seen = {};
      resetRankPosts();
      deltaSeen = {};
      lastHdg = {};
      lastHdgAt = {};
      if (followFleet) cam = null;
      lastHeadKey = "";
      finishFlashUntil = {};
      resetTails(ts);
      var gunAt = GUN_TS - GUN_HORN_EARLY_MS - GUN_HORN_LEAD_MS * (RATE > 0 ? RATE : 1);
      if (ts < gunAt) {
        gunFired = false;
        cancelRecallHorn();
        stopHornSources();
        stopHornEls();
      } else {
        gunFired = true;
        cancelRecallHorn();
      }
      render(ts);
      syncScrub();
    }

    function tick() {
      try {
      if (playing && trackerReady) {
        var now = Date.now();
        var prevTs = playTs;
        var rate = Number(RATE);
        if (!(rate > 0)) rate = 5;
        playTs += (now - lastWall) * rate;
        lastWall = now;
        var gunAt = GUN_TS - GUN_HORN_EARLY_MS - GUN_HORN_LEAD_MS * rate;
        if (prevTs < gunAt && playTs >= gunAt) {
          try { fireGunHorn(); } catch (hornErr) {}
        }
        if (playTs > PLAY_END_TS) {
          playTs = PLAY_END_TS;
          playing = false;
          setPlayLabel();
          if (!compactBoard()) armTailClear();
        }
        var rows = rowsAt(playTs);
        syncPostQueue(rows, playTs);
        var key = stateKey(rows, playTs);
        if (key !== lastKey || postIsDue()) {
          render(playTs);
        } else {
          drawCourseLabel(playTs);
          drawMap(playTs);
        }
        syncScrub();
      } else {
        lastWall = Date.now();
        if ((tailsUntil > 0 && Date.now() >= tailsUntil) || anyFinishPulse()) {
          if (tailsUntil > 0 && Date.now() >= tailsUntil) tailsUntil = -1;
          drawMap(playTs);
        }
      }
      } catch (tickErr) {
        console.warn("[dev2] tick", tickErr);
        lastWall = Date.now();
      }
      window.requestAnimationFrame(tick);
    }

    function beginAfterTracker() {
      if (trackerReady) return;
      trackerReady = true;
      playTs = PLAY_END_TS;
      lastWall = Date.now();
      playing = false;
      RATE = Math.max(RATE || 1, 5);
      resetHorns();
      try {
        frameCam(playTs);
        setPlayLabel();
        setRateButtons();
        render(playTs);
      } catch (bootErr) {
        console.warn("[dev2] begin", bootErr);
      }
      if (sailedEl) sailedEl.textContent = RACE_LAB + " · gun " + GUN_CLOCK + " · playing " + RATE + "×";
      fillChecksum();
      setPlayLabel();
    }

    function waitForTracker() {
      if (sailedEl) sailedEl.textContent = "Loading GPS trail…";
      setPlayLabel();
      setRateButtons();
      beginAfterTracker();
    }

    if (slowerBtn) slowerBtn.addEventListener("click", function () { if (trackerReady) bumpRate(-1); });
    if (fasterBtn) fasterBtn.addEventListener("click", function () { if (trackerReady) bumpRate(1); });
    if (scrubEl) {
      var scrubPad = document.getElementById("lipton-dev-scrub-pad") || scrubEl;
      function scrubEventX(ev) {
        if (ev.touches && ev.touches[0]) return ev.touches[0].clientX;
        if (ev.changedTouches && ev.changedTouches[0]) return ev.changedTouches[0].clientX;
        return ev.clientX;
      }
      function scrubFromEvent(ev) {
        var rect = scrubPad.getBoundingClientRect();
        if (!rect.width) return;
        var x = (scrubEventX(ev) - rect.left) / rect.width;
        if (x < 0) x = 0;
        if (x > 1) x = 1;
        scrubEl.value = String(Math.round(x * 1000));
        applyScrub();
      }
      function scrubDown(ev) {
        if (ev.button != null && ev.button !== 0 && ev.type === "pointerdown") return;
        scrubbing = true;
        playing = false;
        setPlayLabel();
        if (ev.preventDefault) ev.preventDefault();
        ev.stopPropagation();
        if (ev.pointerId != null && scrubPad.setPointerCapture) {
          try { scrubPad.setPointerCapture(ev.pointerId); } catch (err) {}
        }
        scrubFromEvent(ev);
      }
      function scrubMove(ev) {
        if (!scrubbing) return;
        if (ev.preventDefault) ev.preventDefault();
        ev.stopPropagation();
        scrubFromEvent(ev);
      }
      function scrubUp(ev) {
        if (ev && ev.preventDefault) ev.preventDefault();
        scrubbing = false;
      }
      var scrubOpts = { capture: true, passive: false };
      scrubPad.addEventListener("pointerdown", scrubDown, scrubOpts);
      scrubPad.addEventListener("pointermove", scrubMove, scrubOpts);
      scrubPad.addEventListener("pointerup", scrubUp, true);
      scrubPad.addEventListener("pointercancel", scrubUp, true);
      scrubPad.addEventListener("touchstart", scrubDown, scrubOpts);
      scrubPad.addEventListener("touchmove", scrubMove, scrubOpts);
      scrubPad.addEventListener("touchend", scrubUp, scrubOpts);
      scrubEl.addEventListener("input", applyScrub);
      scrubEl.addEventListener("change", function () {
        applyScrub();
        scrubbing = false;
      });
    }
    window.addEventListener("pointerup", function () { scrubbing = false; });
    if (playBtn) {
      playBtn.addEventListener("pointerdown", function () { unlockGunHorn(); });
      playBtn.addEventListener("click", function () {
        if (!trackerReady) {
          beginAfterTracker();
          return;
        }
        if (!playing) {
          unlockGunHorn();
          if (playTs >= PLAY_END_TS - 250) jump(PLAY_START_TS);
          playing = true;
          lastWall = Date.now();
        } else {
          playing = false;
        }
        setPlayLabel();
      });
    }
    if (soundBtn) {
      setSoundLabel();
      soundBtn.addEventListener("click", function () {
        if (soundOn) {
          soundOn = false;
          cancelRecallHorn();
          setSoundLabel();
          return;
        }
        unlockGunHorn();
      });
    }
    document.addEventListener("visibilitychange", function () {
      if (!document.hidden && gunCtx && gunCtx.state === "suspended") gunCtx.resume();
    });

    window.addEventListener("resize", function () {
      sizeDev2Map();
      if (chartMap) chartMap.invalidateSize({ animate: false });
      if (followFleet) cam = null;
      frameCam(playTs);
      drawMap(playTs);
    });

    if (headRow) {
      headRow.addEventListener("click", function (ev) {
        var th = ev.target && ev.target.closest ? ev.target.closest("th.ld-overall-head") : null;
        if (!th || !th.querySelector("[data-mark-twist]")) return;
        ev.preventDefault();
        ev.stopPropagation();
        marksDetailOpen = !marksDetailOpen;
        lastHeadKey = "";
        lastKey = "";
        render(viewTs);
      });
    }
    fillHead(0);
    setRateButtons();
    wireMapTools();
    sizeDev2Map();
    if (chartMap) {
      try { chartMap.invalidateSize({ animate: false }); } catch (err) {}
    }
    waitForTracker();
    window.__westCoastJumpLive = function () {
      try {
        playing = false;
        jump(PLAY_END_TS);
      } catch (_) {}
    };
    function westCoastFetchJson(url, ms) {
      var bust = url + (url.indexOf("?") >= 0 ? "&" : "?") + "_=" + Date.now();
      var ctrl = (typeof AbortController !== "undefined") ? new AbortController() : null;
      var timer = null;
      if (ctrl) {
        timer = setTimeout(function () {
          try { ctrl.abort(); } catch (_) {}
        }, ms || 20000);
      }
      return fetch(bust, {
        cache: "no-store",
        headers: { "Cache-Control": "no-cache", Pragma: "no-cache" },
        signal: ctrl ? ctrl.signal : undefined,
      }).then(function (res) {
        if (!res.ok) throw new Error(url + " " + res.status);
        return res.json();
      }).finally(function () {
        if (timer) clearTimeout(timer);
      });
    }
    function westCoastCaption(ts) {
      var el = document.querySelector(".west-gps-caption");
      if (!el) return;
      var fmt = new Intl.DateTimeFormat("en-ZA", {
        timeZone: "Africa/Johannesburg",
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
      });
      var through = fmt.format(Number(ts) || Date.now());
      var checked = fmt.format(Date.now());
      el.textContent = "Live GPS · through " + through + " SAST · checked " + checked + " · auto-refresh on";
    }
    async function updateWestCoastFixes() {
      try {
        var pack = await Promise.all([
          westCoastFetchJson(DATA_URL, 15000),
          westCoastFetchJson(TRAIL_URL, 30000),
        ]);
        var next = pack[0];
        var positions = pack[1];
        var latest = Number(next && next.end_ts_ms);
        var trailEnd = Number(positions && positions.end_ts_ms);
        if (!Number.isFinite(latest) || !Number.isFinite(trailEnd)) {
          westCoastCaption(PLAY_END_TS);
          return;
        }
        var gridOk = Number(positions.grid_start_ts_ms) === Number(trail.grid_start_ts_ms);
        var stepOk = Number(positions.step_ms) === Number(trail.step_ms);
        var boatsOk = true;
        Object.keys(BOATS).forEach(function (id) {
          if (!positions.boats || !positions.boats[id] || !next.gps_fixes || !next.gps_fixes[id]) {
            boatsOk = false;
          }
        });
        // Always surface the newest packed timestamp we can safely apply.
        if (gridOk && stepOk && boatsOk && latest >= PLAY_END_TS && trailEnd >= PLAY_END_TS) {
          var applyEnd = Math.min(latest, trailEnd);
          var followLive = window.__westCoastFollowLive !== false;
          var follow = followLive || (!playing && playTs >= PLAY_END_TS - 250);
          Object.assign(trail, positions);
          Object.assign(data, next);
          Object.keys(next.boats || {}).forEach(function (id) {
            BOATS[id] = next.boats[id];
          });
          (next.retired || []).forEach(function (entry) {
            var sail = typeof entry === "string" ? entry : (entry && entry.boat);
            if (!sail) return;
            var rts = (typeof entry === "object" && entry && entry.ts != null)
              ? Number(entry.ts)
              : GUN_TS;
            if (!RETIRED[sail]) RETIRED[sail] = { ts: rts, source: "replay" };
          });
          // Marks/courses move with the live pack (same poll as boats).
          if (positions.marks) trail.marks = positions.marks;
          if (positions.course_mark_labels) trail.course_mark_labels = positions.course_mark_labels;
          else if (positions.mark_labels) trail.course_mark_labels = positions.mark_labels;
          if (next.course_mark_labels) data.course_mark_labels = next.course_mark_labels;
          // Do NOT assign next.mark_labels onto data.mark_labels — that breaks loadPasses.
          if (next.waypoint) data.waypoint = next.waypoint;
          if (next.waypoint_by_boat) data.waypoint_by_boat = next.waypoint_by_boat;
          if (next.finish_target) data.finish_target = next.finish_target;
          if (next.courses) data.courses = next.courses;
          if (next.course_nodes) data.course_nodes = next.course_nodes;
          if (next.rounded_at) data.rounded_at = next.rounded_at;
          if (next.tcf) data.tcf = next.tcf;
          if (next.yb_proj) data.yb_proj = next.yb_proj;
          if (next.orc_class) data.orc_class = next.orc_class;
          if (next.orc_rank) data.orc_rank = next.orc_rank;
          liveRankCache.ts = null;
          if (applyEnd > PLAY_END_TS) {
            PLAY_END_TS = applyEnd;
            liveRankCache.ts = null;
            if (follow) jump(applyEnd);
            else {
              render(playTs);
              syncScrub();
            }
          } else if (follow) {
            // Same end_ts but fresher lat/lon arrays — jump to tip anyway.
            jump(PLAY_END_TS);
          }
          westCoastCaption(PLAY_END_TS);
        } else {
          westCoastCaption(PLAY_END_TS);
        }
      } catch (err) {
        try { console.warn("[west-coast] live refresh", err); } catch (_) {}
      } finally {
        setTimeout(updateWestCoastFixes, 15000);
      }
    }
    westCoastCaption(PLAY_END_TS);
    updateWestCoastFixes();
    window.requestAnimationFrame(tick);
  }
})();
