/* LIPTON_R10_RESULTS_WATCH_V1 — poll live GPS ranks and refresh main results table */
(function () {
  var PATH = "/regatta/2026-08-29-lipton-challenge-cup";
  if (location.pathname.indexOf(PATH) !== 0) return;
  if (/lipton-challenge-cup-dev/.test(location.pathname)) return;
  if (window.__liptonR10Watch) return;
  window.__liptonR10Watch = true;

  /* R10_LIVE_ICON_SIZE_V1 */
  if (!document.getElementById("lipton-r10-icon-css")) {
    var s = document.createElement("style");
    s.id = "lipton-r10-icon-css";
    s.textContent = ".fleet-results-table td.rank-col--live-icon{width:2.7rem;min-width:2.7rem;max-width:3rem;padding:2px 1px!important;text-align:center;vertical-align:middle;line-height:0;overflow:hidden;box-sizing:border-box;}.fleet-results-table .r10-live-icon,.fleet-results-table svg.lipton-boat-dot.r10-live-icon{width:36px!important;height:36px!important;max-width:36px;max-height:36px;display:inline-block;vertical-align:middle;}.regatta-page{padding-top:0!important;}.regatta-page > .regatta-header-wrap,.regatta-page > .header.header--lipton,.regatta-page > .header{margin-top:20px!important;margin-bottom:0!important;}.regatta-page > .fleet-section{margin-top:20px!important;}.regatta-page .fleet-section > .table-wrapper,.regatta-page .table-wrapper{margin-top:20px!important;}.regatta-page .class-header{margin-bottom:0!important;}";
    document.head.appendChild(s);
  }

  /* LIPTON_RACE_COMPLETE_HIDE_V1 client */
  if (!document.getElementById("lipton-race-complete-hide")) {
    var hs = document.createElement("style");
    hs.id = "lipton-race-complete-hide";
    hs.textContent = ".regatta-live-board,.regatta-live-board-row,.regatta-live-board-status,.regatta-live-board-start,button.regatta-live-board-status,.regatta-live-wx,.regatta-live-track,.regatta-live-clip,.regatta-live-map,.regatta-live-camera{display:none!important}";
    document.head.appendChild(hs);
  }
  try {
    var pg = document.querySelector(".regatta-page");
    if (pg) {
      pg.removeAttribute("data-live-race-underway");
      pg.setAttribute("data-live-board-page-status", "");
    }
    document.querySelectorAll(".regatta-live-board,.regatta-live-board-row,.regatta-live-wx,.regatta-live-track,.regatta-live-clip").forEach(function (el) {
      if (el && el.parentNode) el.parentNode.removeChild(el);
    });
  } catch (e) {}


  var lastKey = "";
  var busy = false;
  var stopped = false;

  function rankKey(st) {
    if (!st) return "";
    var ranks = st.ranks || [];
    return String(st.updated_at || "") + "|" + String(st.mode || "") + "|" +
      ranks.map(function (x) { return String(x.bow) + ":" + String(x.place); }).join(",");
  }

  function replaceNode(sel, doc) {
    var cur = document.querySelector(sel);
    var neu = doc.querySelector(sel);
    if (cur && neu) cur.replaceWith(neu);
  }

  function refreshTable() {
    if (busy || stopped) return;
    busy = true;
    fetch(PATH + (location.search || ""), { cache: "no-store", credentials: "same-origin" })
      .then(function (r) { return r.text(); })
      .then(function (html) {
        var doc = new DOMParser().parseFromString(html, "text/html");
        replaceNode(".fleet-results-table", doc);
        replaceNode(".sailed-line", doc);
        var statusSels = [
          ".results-are-line",
          ".regatta-status-line",
          ".status-line",
          ".results-status"
        ];
        for (var i = 0; i < statusSels.length; i++) {
          if (document.querySelector(statusSels[i]) && doc.querySelector(statusSels[i])) {
            replaceNode(statusSels[i], doc);
            break;
          }
        }
        // Fallback: any element whose text starts with "Results are"
        var all = doc.querySelectorAll("p, div, span");
        for (var j = 0; j < all.length; j++) {
          var t = (all[j].textContent || "").trim();
          if (/^Results are\b/i.test(t)) {
            var curAll = document.querySelectorAll("p, div, span");
            for (var k = 0; k < curAll.length; k++) {
              var ct = (curAll[k].textContent || "").trim();
              if (/^Results are\b/i.test(ct)) {
                curAll[k].replaceWith(all[j].cloneNode(true));
                break;
              }
            }
            break;
          }
        }
      })
      .catch(function () {})
      .then(function () { busy = false; });
  }

  function tick() {
    if (stopped) return;
    fetch("/api/lipton-dev/r10-live-status", { cache: "no-store" })
      .then(function (r) { return r.json(); })
      .then(function (st) {
        if (!st) return;
        var key = rankKey(st);
        if (!key) return;
        if (!lastKey) {
          lastKey = key;
          return;
        }
        if (key !== lastKey) {
          lastKey = key;
          refreshTable();
        }
        if (st.confirmed || st.mode === "text") {
          // one more refresh then slow down
          setTimeout(refreshTable, 800);
        }
      })
      .catch(function () {});
  }

  tick();
  setInterval(tick, 3000);
})();
