/* Cape Classic / regatta results PDF share + print.
 * Keep this as a src file. Inlining it into the sheet HTML lets a footer
 * splice steal the first body/html closer and dump the rest as page text.
 * Print / preview use the stored PDF URL. Never pdf.js (it freezes on the
 * 4.5MB Cape Classic file). Never delayed window.open (iOS blocks it).
 */
(function () {
  var _pdfFile = null;
  var _pdfWarm = null;

  function sheetUrl() {
    var c = document.querySelector('link[rel="canonical"]');
    if (c && c.href && c.href.indexOf("http") === 0) {
      return c.href.split("#")[0].split("?")[0];
    }
    var u = (location.href || "").split("#")[0].split("?")[0];
    if (u.indexOf("http") === 0) return u;
    var p = location.pathname || "";
    if (p.indexOf("/regatta/") === 0 || p.indexOf("/event/") === 0) {
      return "https://sailingsa.co.za" + p.replace(/\/+$/, "");
    }
    return "";
  }

  function pdfPath() {
    var p = (location.pathname || "").replace(/\/+$/, "");
    if (p.indexOf("/regatta/") !== 0 && p.indexOf("/event/") !== 0) return "";
    if (/\/results\.pdf$/i.test(p)) return p;
    return p + "/results.pdf";
  }

  function pdfAbs() {
    var p = pdfPath();
    if (!p) return "";
    if (p.indexOf("http") === 0) return p;
    return (location.origin || "https://sailingsa.co.za") + p;
  }

  function pdfTitle() {
    var n = document.querySelector(".regatta-name");
    var t = (n && n.textContent || document.title || "SailingSA results")
      .replace(/\s*\|\s*SailingSA\s*$/i, "")
      .replace(/\s+/g, " ")
      .trim();
    return t || "SailingSA results PDF";
  }

  function pdfFileName() {
    var p = pdfPath().replace(/\/+$/, "").replace(/\/results\.pdf$/i, "");
    var tail = (p.split("/").filter(Boolean).pop() || "results").replace(/\.pdf$/i, "");
    return tail + ".pdf";
  }

  function wirePdfLinks() {
    var p = pdfPath();
    if (!p) return p;
    var abs = pdfAbs();
    var dl = document.getElementById("ssaPdfDownload");
    if (dl) {
      dl.setAttribute("href", p + "?download=1");
      dl.setAttribute("download", pdfFileName());
    }
    var pr = document.getElementById("ssaPdfPrint");
    if (pr) {
      pr.setAttribute("href", abs || p);
      pr.setAttribute("target", "_blank");
      pr.setAttribute("rel", "noopener");
    }
    return p;
  }

  function setPdfStatus(msg) {
    var host = document.getElementById("ssaPdfView");
    if (!host) return;
    host.innerHTML = '<p class="ssa-pdf-status"></p>';
    host.firstChild.textContent = msg || "Loading PDF\u2026";
  }

  function embedPdfFrame(host, u) {
    host.innerHTML = "";
    var fr = document.createElement("iframe");
    fr.setAttribute("title", pdfTitle());
    fr.setAttribute("src", u);
    host.appendChild(fr);
  }

  function showPdfPreview() {
    var host = document.getElementById("ssaPdfView");
    if (!host) return;
    var u = pdfAbs();
    if (!u) {
      setPdfStatus("Could not load the PDF file.");
      return;
    }
    embedPdfFrame(host, u);
  }

  function loadPdfFile() {
    var u = pdfAbs();
    if (!u) return Promise.reject(new Error("no-pdf"));
    return fetch(u, { credentials: "same-origin", cache: "no-store" })
      .then(function (r) {
        if (!r.ok) throw new Error("pdf");
        return r.blob();
      })
      .then(function (blob) {
        var file = new File([blob], pdfFileName(), { type: "application/pdf" });
        _pdfFile = file;
        return file;
      });
  }

  function warmPdf() {
    if (!_pdfWarm) {
      _pdfWarm = loadPdfFile().catch(function (err) {
        _pdfWarm = null;
        throw err;
      });
    }
    return _pdfWarm;
  }

  function withPdfFile(fn) {
    if (_pdfFile) return Promise.resolve(fn(_pdfFile));
    return warmPdf().then(fn);
  }

  function downloadPdfFile(file) {
    if (!file) return;
    var url = URL.createObjectURL(file);
    var a = document.createElement("a");
    a.href = url;
    a.download = pdfFileName();
    a.rel = "noopener";
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () {
      URL.revokeObjectURL(url);
    }, 2500);
  }

  function u8ToB64(u8) {
    var chunk = 0x8000;
    var s = "";
    for (var i = 0; i < u8.length; i += chunk) {
      s += String.fromCharCode.apply(null, u8.subarray(i, i + chunk));
    }
    return btoa(s);
  }

  function wrap76(b64) {
    return String(b64 || "").replace(/.{1,76}/g, "$&\r\n");
  }

  function emlSubject(s) {
    s = String(s || "SailingSA results");
    if (/^[\x20-\x7e]*$/.test(s)) return s;
    try {
      return "=?UTF-8?B?" + btoa(unescape(encodeURIComponent(s))) + "?=";
    } catch (e) {
      return "SailingSA results";
    }
  }

  function pdfAsEml(file) {
    var name = pdfFileName();
    return file.arrayBuffer().then(function (buf) {
      var b64 = wrap76(u8ToB64(new Uint8Array(buf)));
      var bnd = "ssa_pdf_" + Date.now();
      return (
        "X-Unsent: 1\r\n" +
        "MIME-Version: 1.0\r\n" +
        "To: \r\n" +
        "Subject: " +
        emlSubject(pdfTitle()) +
        "\r\n" +
        'Content-Type: multipart/mixed; boundary="' +
        bnd +
        '"\r\n' +
        "\r\n" +
        "--" +
        bnd +
        "\r\n" +
        'Content-Type: application/pdf; name="' +
        name +
        '"\r\n' +
        "Content-Transfer-Encoding: base64\r\n" +
        'Content-Disposition: attachment; filename="' +
        name +
        '"\r\n' +
        "\r\n" +
        b64 +
        "\r\n" +
        "--" +
        bnd +
        "--\r\n"
      );
    });
  }

  function openEmailWithPdf(file) {
    return pdfAsEml(file).then(function (eml) {
      var blob = new Blob([eml], { type: "message/rfc822" });
      var url = URL.createObjectURL(blob);
      var a = document.createElement("a");
      a.href = url;
      a.download = pdfFileName().replace(/\.pdf$/i, "") + ".eml";
      a.rel = "noopener";
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(function () {
        URL.revokeObjectURL(url);
      }, 8000);
    });
  }

  function sharePdfFileOnly(file) {
    if (!file || !navigator.share) return Promise.reject(new Error("no-share"));
    var payload = { files: [file] };
    if (navigator.canShare && !navigator.canShare(payload)) {
      return Promise.reject(new Error("no-files"));
    }
    return navigator.share(payload);
  }

  function downloadPdfAttach() {
    withPdfFile(function (file) {
      downloadPdfFile(file);
    }).catch(function () {
      var u = pdfAbs();
      if (!u) return;
      var a = document.createElement("a");
      a.href = u + (u.indexOf("?") >= 0 ? "&" : "?") + "download=1";
      a.download = pdfFileName();
      a.rel = "noopener";
      document.body.appendChild(a);
      a.click();
      a.remove();
    });
  }

  function openWhatsAppUrl() {
    var t = pdfTitle();
    var u = sheetUrl() || pdfAbs() || location.href;
    var text = encodeURIComponent(t + "\n" + u);
    window.open("https://wa.me/?text=" + text, "_blank", "noopener");
  }

  function openMailtoUrl() {
    var t = pdfTitle();
    var u = sheetUrl() || pdfAbs() || location.href;
    location.href =
      "mailto:?subject=" +
      encodeURIComponent(t) +
      "&body=" +
      encodeURIComponent(t + "\n" + u);
  }

  function emailPdf() {
    withPdfFile(function (file) {
      return sharePdfFileOnly(file).catch(function (err) {
        if (err && err.name === "AbortError") return;
        return openEmailWithPdf(file).catch(function () {
          openMailtoUrl();
        });
      });
    }).catch(function () {
      openMailtoUrl();
    });
  }

  function whatsappPdf() {
    withPdfFile(function (file) {
      return sharePdfFileOnly(file).catch(function (err) {
        if (err && err.name === "AbortError") return;
        openWhatsAppUrl();
      });
    }).catch(function () {
      openWhatsAppUrl();
    });
  }

  function printPdf() {
    var u = pdfAbs();
    if (!u) return false;
    var w = window.open(u, "_blank");
    if (w) {
      try {
        w.focus();
      } catch (e) {}
      return true;
    }
    location.assign(u);
    return true;
  }

  function flashShareBtn(msg) {
    var b = document.getElementById("regattaShareBtn");
    if (!b) return;
    var old = b.getAttribute("data-ssa-share-label") || b.textContent;
    b.setAttribute("data-ssa-share-label", old);
    b.textContent = msg;
    setTimeout(function () {
      b.textContent = old || "Share";
    }, 1600);
  }

  function copySheetUrl() {
    var u = sheetUrl() || location.href;
    function ok() {
      flashShareBtn("URL copied");
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(u).then(ok).catch(function () {
        prompt("Copy this URL:", u);
      });
    }
    prompt("Copy this URL:", u);
    return Promise.resolve();
  }

  function shareEventUrl() {
    var t = pdfTitle();
    var u = sheetUrl() || location.href;
    var payload = { title: t, text: t, url: u };
    if (_pdfFile && navigator.canShare) {
      try {
        if (navigator.canShare({ files: [_pdfFile], title: t, url: u })) {
          payload.files = [_pdfFile];
        }
      } catch (e) {}
    }
    if (typeof navigator.share === "function") {
      navigator.share(payload).catch(function (err) {
        if (err && err.name === "AbortError") return;
        copySheetUrl();
      });
      return;
    }
    copySheetUrl();
  }

  function openChooser() {
    var el = document.getElementById("ssaPrintChooser");
    if (!el) {
      printPdf();
      return;
    }
    if (!wirePdfLinks()) {
      printPdf();
      return;
    }
    if (el.parentNode !== document.body) {
      document.body.appendChild(el);
    }
    el.classList.add("is-open");
    showPdfPreview();
    warmPdf().catch(function () {});
  }

  function closeChooser() {
    var el = document.getElementById("ssaPrintChooser");
    if (el) el.classList.remove("is-open");
  }

  window.ssaRegattaPrint = openChooser;
  window.ssaRegattaPrintPdf = printPdf;
  window.ssaRegattaShare = shareEventUrl;

  document.addEventListener("click", function (ev) {
    var t = ev.target;
    if (t && t.id === "ssaPrintChooser") {
      closeChooser();
      return;
    }
    var shareHit = t && t.closest ? t.closest("#regattaShareBtn") : null;
    if (shareHit) {
      ev.preventDefault();
      shareEventUrl();
      return;
    }
    var printHit = t && t.closest ? t.closest("#regattaPrintBtn") : null;
    if (printHit) {
      ev.preventDefault();
      openChooser();
      return;
    }
    var hit = t && t.closest ? t.closest("[data-ssa-print]") : null;
    if (!hit) return;
    var act = hit.getAttribute("data-ssa-print");
    if (act === "whatsapp") {
      ev.preventDefault();
      whatsappPdf();
      return;
    }
    if (act === "email") {
      ev.preventDefault();
      emailPdf();
      return;
    }
    if (act === "download") {
      return;
    }
    if (act === "printer") {
      return;
    }
    if (act === "cancel") {
      ev.preventDefault();
      closeChooser();
    }
  });

  wirePdfLinks();
})();

/* DAM_BOTTLE_HMYC_LIVE_CARDS_v1 */
(function () {
  var path = String((window.location && window.location.pathname) || "")
    .replace(/\/+$/, "")
    .toLowerCase();
  if (
    path !== "/regatta/2026-10-10-hmyc-dam-bottle-sprints" &&
    path.indexOf("/regatta/2026-10-10-hmyc-dam-bottle-sprints/") !== 0
  )
    return;
  if (!document.getElementById("dam-bottle-pre-css")) {
    var hide = document.createElement("style");
    hide.id = "dam-bottle-pre-css";
    hide.textContent =
      '.fleet-section[data-block-id="2026-10-10-hmyc-dam-bottle-sprints:open"]{visibility:hidden!important}' +
      'html[data-dbs-ready="1"] .fleet-section[data-block-id="2026-10-10-hmyc-dam-bottle-sprints:open"]{visibility:visible!important}';
    (document.head || document.documentElement).appendChild(hide);
  }
  if (document.querySelector('script[src*="hmyc-dam-bottle-live-boot.js"]')) return;
  var s = document.createElement("script");
  s.src = "/js/hmyc-dam-bottle-live-boot.js?v=dbs51admintimes";
  s.defer = true;
  document.head.appendChild(s);
})();

/* DAM_BOTTLE_20261024_PY_v1 */
(function () {
  var path = String((window.location && window.location.pathname) || "")
    .replace(/\/+$/, "")
    .toLowerCase();
  if (
    path !== "/regatta/2026-10-24-hmyc-dam-bottle-sprints" &&
    path.indexOf("/regatta/2026-10-24-hmyc-dam-bottle-sprints/") !== 0
  )
    return;
  if (!document.getElementById("dam-bottle-pre-css")) {
    var hide = document.createElement("style");
    hide.id = "dam-bottle-pre-css";
    hide.textContent =
      '.fleet-section[data-block-id="2026-10-24-hmyc-dam-bottle-sprints:open"]{visibility:hidden!important}' +
      'html[data-dbs-ready="1"] .fleet-section[data-block-id="2026-10-24-hmyc-dam-bottle-sprints:open"]{visibility:visible!important}';
    (document.head || document.documentElement).appendChild(hide);
  }
  if (document.querySelector('script[src*="hmyc-dam-bottle-live-boot.js"]')) return;
  var s = document.createElement("script");
  s.src = "/js/hmyc-dam-bottle-live-boot.js?v=dbs51admintimes";
  s.defer = true;
  document.head.appendChild(s);
})();

/* PARENT_EVENT_LOGO_TRUTH_v5 */
/* Parent header left stays the Event Logo.
 * Fleet header left of "Fleet" keeps the Class Logo.
 * Open (no class mark) on a single-fleet page still uses the Event Logo
 * so that slot is not empty. Multi-class pages keep every fleet mark.
 * Do not edit gold api.py.
 */
(function () {
  function norm(path) {
    try {
      return decodeURIComponent(String(path || "").split("?")[0]).toLowerCase();
    } catch (_) {
      return String(path || "").split("?")[0].toLowerCase();
    }
  }
  function isEventLogo(path) {
    return norm(path).indexOf("/artwork/event logo/") !== -1;
  }
  function isClassLogo(path) {
    return norm(path).indexOf("/artwork/class logo/") !== -1;
  }
  function isOpenClassLogo(path) {
    return norm(path).indexOf("open-class-logo") !== -1;
  }
  function leftImg() {
    return document.querySelector(
      ".regatta-header-logo-col img.regatta-header-left-logo-img, .regatta-header-logo-col img.regatta-header-logo-img"
    );
  }
  function fleetMarkImgs() {
    var out = [];
    var nodes = document.querySelectorAll(
      ".class-header-logo-col img, .fleet-title-with-logo img, img.rs-fleet-title-logo"
    );
    for (var i = 0; i < nodes.length; i++) {
      if (nodes[i].closest && nodes[i].closest(".class-header-club-logo-col")) continue;
      out.push(nodes[i]);
    }
    return out;
  }
  function uniqueClassSrcs(imgs) {
    var seen = {};
    for (var i = 0; i < imgs.length; i++) {
      var src = imgs[i].getAttribute("src") || imgs[i].src || "";
      if (!isClassLogo(src)) continue;
      var key = norm(src);
      if (key) seen[key] = 1;
    }
    return Object.keys(seen);
  }
  function showCol(img) {
    if (!img) return;
    img.style.display = "";
    img.style.visibility = "";
    img.removeAttribute("data-sa-event-logo-superseded");
    var col = img.closest ? img.closest(".class-header-logo-col") : null;
    if (col) {
      col.style.display = "";
      col.style.visibility = "";
      col.setAttribute("data-sa-event-logo-fleet", "1");
    }
  }
  function paintFleetEventLogo(eventSrc) {
    var marks = fleetMarkImgs();
    var multi = uniqueClassSrcs(marks).length > 1;
    for (var i = 0; i < marks.length; i++) {
      var img = marks[i];
      var cur = img.getAttribute("src") || img.src || "";
      if (isClassLogo(cur) && !isOpenClassLogo(cur)) {
        showCol(img);
        continue;
      }
      if (!multi && (isOpenClassLogo(cur) || !cur || img.getAttribute("data-sa-event-logo-superseded") === "1")) {
        img.src = eventSrc;
        img.alt = img.alt && !/open/i.test(img.alt) ? img.alt : "Event";
        img.removeAttribute("title");
      }
      showCol(img);
    }
    document.documentElement.setAttribute("data-sa-event-logo-parent", "1");
  }
  function apply() {
    var left = leftImg();
    if (!left) return false;
    var src = left.getAttribute("src") || left.src || "";
    if (!isEventLogo(src)) return false;
    left.setAttribute("loading", "eager");
    left.setAttribute("fetchpriority", "high");
    left.loading = "eager";
    try {
      left.fetchPriority = "high";
    } catch (_) {}
    paintFleetEventLogo(src);
    return true;
  }
  if (!document.getElementById("sa-parent-event-logo-fleet-css")) {
    var css = document.createElement("style");
    css.id = "sa-parent-event-logo-fleet-css";
    css.textContent =
      "html:has(.regatta-header-left-logo-img[src*='Event Logo']) img.class-header-logo-img[src*='Open-Class-Logo']," +
      "html:has(.regatta-header-left-logo-img[src*='Event%20Logo']) img.class-header-logo-img[src*='Open-Class-Logo']," +
      "html:has(.regatta-header-left-logo-img[src*='Event Logo']) img.rs-fleet-title-logo[src*='Open-Class-Logo']," +
      "html:has(.regatta-header-left-logo-img[src*='Event%20Logo']) img.rs-fleet-title-logo[src*='Open-Class-Logo']" +
      "{visibility:hidden!important;opacity:0!important}" +
      "html:has(.regatta-header-left-logo-img[src*='Event Logo']) .class-header-logo-col>img.class-header-logo-img[src*='Event Logo']," +
      "html:has(.regatta-header-left-logo-img[src*='Event%20Logo']) .class-header-logo-col>img.class-header-logo-img[src*='Event%20Logo']," +
      "html:has(.regatta-header-left-logo-img[src*='Event Logo']) img.rs-fleet-title-logo[src*='Event Logo']," +
      "html:has(.regatta-header-left-logo-img[src*='Event%20Logo']) img.rs-fleet-title-logo[src*='Event%20Logo']" +
      "{visibility:visible!important;opacity:1!important}" +
      ".class-header-logo-col[data-sa-event-logo-fleet='1']{display:flex!important;visibility:visible!important;align-items:center;}" +
      ".class-header-logo-col[data-sa-event-logo-fleet='1'] img{display:block!important;visibility:visible!important;opacity:1!important;" +
      "height:auto;width:auto;max-height:min(18vw,80px);max-width:min(42vw,220px);object-fit:contain;}" +
      "#dam-bottle-open-fleet .table-container,#dam-bottle-open-fleet .table-wrapper{" +
      "overflow-x:auto;-webkit-overflow-scrolling:touch;width:100%!important;max-width:100%;box-sizing:border-box;}" +
      "#dam-bottle-open-fleet table.fleet-results-table{width:100%!important;min-width:100%!important;max-width:none;box-sizing:border-box;}";
    (document.head || document.documentElement).appendChild(css);
  }
  apply();
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", apply);
  }
  try {
    var mo = new MutationObserver(function () {
      apply();
    });
    mo.observe(document.documentElement, { childList: true, subtree: true });
    setTimeout(function () {
      try {
        mo.disconnect();
      } catch (_) {}
    }, 8000);
  } catch (_) {}
})();



/* Tour de Vlei 2026: remove only the mistaken venue prefix from its date row. */
(function () {
  if (!/^\/(?:regatta|event)\/2026-10-24-vyc-tour-de-vlei(?:\/|$)/.test(window.location.pathname)) return;
  function fixTourDateLabel() {
    document.querySelectorAll('.regatta-venue').forEach(function (row) {
      if (row.textContent.trim() !== 'Venue : Sat 24 - Sun 25 October 2026') return;
      var first = row.firstChild;
      if (first && first.nodeType === 3) first.nodeValue = first.nodeValue.replace('Venue : ', '');
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', fixTourDateLabel);
  else fixTourDateLabel();
})();

/* Tour de Vlei 2026: source class standings are views of the existing fleet entries.
 * No extra result records, profile results, entry counts, or fleet scores are created. */
(function () {
  'use strict';
  var eventSlug = '2026-10-24-vyc-tour-de-vlei';
  var path = window.location.pathname.replace(/\/$/, '');
  var allowed = ['/regatta/', '/event/'].some(function (prefix) {
    return ['', '/class-dinghy', '/class-multihull', '-dinghy', '-multihull'].some(function (tail) {
      return path === prefix + eventSlug + tail;
    });
  });
  if (!allowed) return;
  var sourceClassStandings = [{"name":"Bosun","slug":"bosun","entries":2,"parent":"dinghy","rows":[{"sail":"001","rank":1,"points":1,"code":""},{"sail":"6","rank":2,"points":2,"code":""}]},{"name":"Dart","slug":"dart","entries":7,"parent":"multihull","rows":[{"sail":"3862","rank":1,"points":1,"code":""},{"sail":"4354","rank":2,"points":2,"code":""},{"sail":"5407","rank":3,"points":3,"code":""},{"sail":"4544","rank":4,"points":4,"code":""},{"sail":"7051","rank":5,"points":5,"code":""},{"sail":"3642","rank":6,"points":6,"code":""},{"sail":"3605","rank":7,"points":8,"code":"DNF"}]},{"name":"Extra","slug":"extra","entries":19,"parent":"dinghy","rows":[{"sail":"907","rank":1,"points":1,"code":""},{"sail":"868","rank":2,"points":2,"code":""},{"sail":"891","rank":3,"points":3,"code":""},{"sail":"905","rank":4,"points":4,"code":""},{"sail":"875","rank":5,"points":5,"code":""},{"sail":"911","rank":6,"points":6,"code":""},{"sail":"892","rank":7,"points":7,"code":""},{"sail":"881","rank":8,"points":8,"code":""},{"sail":"877","rank":9,"points":9,"code":""},{"sail":"903","rank":10,"points":10,"code":""},{"sail":"913","rank":11,"points":11,"code":""},{"sail":"895","rank":12,"points":12,"code":""},{"sail":"896","rank":13,"points":13,"code":""},{"sail":"880","rank":14,"points":14,"code":""},{"sail":"865","rank":15,"points":15,"code":""},{"sail":"872","rank":16,"points":16,"code":""},{"sail":"863","rank":17,"points":17,"code":""},{"sail":"860","rank":18,"points":20,"code":"DNC"},{"sail":"878","rank":18,"points":20,"code":"RET"}]},{"name":"Hobie 16","slug":"hobie-16","entries":2,"parent":"multihull","rows":[{"sail":"112934","rank":1,"points":1,"code":""},{"sail":"112489","rank":2,"points":2,"code":""}]},{"name":"ILCA 7","slug":"ilca-7","entries":4,"parent":"dinghy","rows":[{"sail":"160063","rank":1,"points":1,"code":""},{"sail":"209409","rank":2,"points":2,"code":""},{"sail":"37113","rank":3,"points":3,"code":""},{"sail":"55802","rank":4,"points":4,"code":""}]},{"name":"Mosquito","slug":"mosquito","entries":5,"parent":"multihull","rows":[{"sail":"2012","rank":1,"points":1,"code":""},{"sail":"2015","rank":2,"points":2,"code":""},{"sail":"2016","rank":3,"points":3,"code":""},{"sail":"2020","rank":4,"points":4,"code":""},{"sail":"2004","rank":5,"points":5,"code":""}]},{"name":"Sonnet","slug":"sonnet","entries":4,"parent":"dinghy","rows":[{"sail":"555","rank":1,"points":1,"code":""},{"sail":"539","rank":2,"points":2,"code":""},{"sail":"557","rank":3,"points":3,"code":""},{"sail":"538","rank":4,"points":4,"code":""}]}];
  function ordinal(n) {
    if (n % 100 >= 11 && n % 100 <= 13) return n + 'th';
    return n + ({1:'st',2:'nd',3:'rd'}[n % 10] || 'th');
  }
  function installClassStandings() {
    if (document.querySelector('.tour-class-breakdown')) return;
    var sections = Array.from(document.querySelectorAll('.fleet-section[data-block-id]')).filter(function (s) {
      return s.getAttribute('data-block-id').indexOf(eventSlug + ':') === 0;
    });
    if (!sections.length) return;
    var fragment = document.createDocumentFragment();
    sourceClassStandings.forEach(function (definition) {
      var source = sections.find(function (s) {
        return s.getAttribute('data-block-id') === eventSlug + ':' + definition.parent;
      });
      if (!source) return;
      var sourceRows = {};
      source.querySelectorAll('tbody > tr').forEach(function (row) {
        var sail = row.querySelector('td.sail-col');
        if (sail) sourceRows[sail.textContent.trim()] = row;
      });
      if (!definition.rows.every(function (r) { return !!sourceRows[r.sail]; })) return;
      var section = source.cloneNode(true);
      section.classList.add('tour-class-breakdown');
      section.removeAttribute('data-block-id');
      section.id = 'class-' + definition.slug;
      section.setAttribute('data-class-view', definition.slug);
      section.querySelectorAll('[id]').forEach(function (el) { el.removeAttribute('id'); });
      section.querySelectorAll('.wc-sa-edit-only, .fleet-entries-closed-badge').forEach(function (el) { el.remove(); });
      var title = section.querySelector('.fleet-title-row');
      title.textContent = '';
      var titleLink = document.createElement('a');
      titleLink.href = '/regatta/' + eventSlug + '#class-' + definition.slug;
      titleLink.textContent = definition.name + ' Class';
      title.appendChild(titleLink);
      var sailed = section.querySelector('.sailed-line');
      sailed.textContent = 'Sailed: 1, Discards: 0, To count: 1, Entries: ' + definition.entries +
        ', Scoring system: ' + (definition.parent === 'dinghy' ? 'Portsmouth Yardstick (PY)' : 'Handicap (elapsed / rating)');
      var table = section.querySelector('table.fleet-results-table');
      var body = table.querySelector('tbody');
      body.textContent = '';
      definition.rows.forEach(function (result) {
        var row = sourceRows[result.sail].cloneNode(true);
        row.querySelector('td.rank-col').textContent = ordinal(result.rank);
        row.querySelector('td.race-col').textContent = result.points + (result.code ? ' ' + result.code : '');
        row.querySelector('td.race-col').classList.toggle('code', !!result.code);
        row.querySelector('td.race-col').classList.toggle('score-counts', !result.code);
        row.querySelector('td.total-col').textContent = String(result.points);
        row.querySelector('td.nett-col').textContent = String(result.points);
        body.appendChild(row);
      });
      section.querySelectorAll('th.class-col,td.class-col').forEach(function (el) { el.remove(); });
      section.querySelectorAll('*').forEach(function (el) {
        Array.from(el.attributes).forEach(function (attribute) {
          if (attribute.name === 'id' || attribute.name === 'contenteditable' || attribute.name.indexOf('data-') === 0) {
            el.removeAttribute(attribute.name);
          }
        });
      });
      var left = section.querySelector('.class-header-logo-col');
      var classLogo = sourceRows[definition.rows[0].sail].querySelector('td.class-col img');
      var leftImage = left && left.querySelector('img');
      if (leftImage && classLogo) {
        leftImage.src = classLogo.getAttribute('src');
        leftImage.alt = definition.name;
        var leftLink = left.querySelector('a');
        var classLink = classLogo.closest('a');
        if (leftLink && classLink) {
          leftLink.href = classLink.getAttribute('href');
          leftLink.title = 'Open ' + definition.name + ' class page';
        }
      }
      fragment.appendChild(section);
    });
    sections[sections.length - 1].after(fragment);
    if (window.location.hash.indexOf('#class-') === 0) {
      var target = document.getElementById(window.location.hash.slice(1));
      if (target) target.scrollIntoView();
    }
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', installClassStandings);
  else installClassStandings();
})();

/* Tour de Vlei mixed fleets: visible, logo-only Class column. */
(function () {
  'use strict';
  var slug = '2026-10-24-vyc-tour-de-vlei';
  if (window.location.pathname.indexOf('/regatta/' + slug) !== 0 &&
      window.location.pathname.indexOf('/event/' + slug) !== 0) return;
  function showMixedFleetClassLogos() {
    document.querySelectorAll('.fleet-section[data-block-id]').forEach(function (section) {
      var bid = section.getAttribute('data-block-id');
      if (bid !== slug + ':dinghy' && bid !== slug + ':multihull') return;
      section.querySelectorAll('th.class-col, td.class-col').forEach(function (cell) {
        cell.style.setProperty('display', 'table-cell', 'important');
      });
      section.querySelectorAll('td.class-col').forEach(function (cell) {
        var walker = document.createTreeWalker(cell, NodeFilter.SHOW_TEXT);
        var nodes = [], node;
        while ((node = walker.nextNode())) nodes.push(node);
        nodes.forEach(function (text) { text.nodeValue = ''; });
      });
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', showMixedFleetClassLogos);
  else showMixedFleetClassLogos();
})();

/* Extend the standard West Coast Offshore results sheet with its GPS replay. */
(() => {
  const eventPath = '/regatta/2026-11-20-rcyc-west-coast-offshore';
  if (location.pathname.replace(/\/$/, '') !== eventPath) return;

  const page = document.querySelector('.regatta-page');
  const fleets = page?.querySelectorAll('.fleet-section');
  if (!fleets?.length || document.getElementById('west-coast-gps')) return;

  const entriesLine = page.querySelector('.regatta-header-wrap .entry-total-line');
  if (entriesLine && !entriesLine.textContent.trim()) {
    const count = page.querySelectorAll('.fleet-section tbody tr[data-result-id]').length;
    const total = document.createElement('span');
    total.className = 'entry-total-count';
    total.textContent = String(count);
    total.setAttribute('aria-label', count + ' entries');
    entriesLine.append(total);
  }

  for (const fleet of fleets) {
    const table = fleet.querySelector('.fleet-results-table');
    if (!table) continue;
    table.querySelectorAll('.total-col, .nett-col').forEach(cell => cell.remove());
    table.querySelectorAll('.class-col, .helm-col, .crew-col').forEach(cell => {
      cell.style.setProperty('display', 'table-cell', 'important');
    });
    for (const classCell of table.querySelectorAll('td.class-col')) {
      const logo = classCell.querySelector('img[alt]');
      if (logo?.alt && !classCell.textContent.trim()) {
        logo.replaceWith(document.createTextNode(logo.alt));
      }
    }

    const headerRow = table.tHead?.rows[0];
    if (headerRow && !headerRow.querySelector('.crew-col')) {
      const crewHeader = document.createElement('th');
      crewHeader.className = 'crew-col';
      crewHeader.scope = 'col';
      crewHeader.textContent = 'Crew';
      headerRow.querySelector('.helm-col')?.after(crewHeader);
      for (const body of table.tBodies) {
        for (const row of body.rows) {
          const helm = row.querySelector('.helm-col');
          if (!helm) continue;
          const crew = document.createElement('td');
          crew.className = 'crew-col';
          helm.after(crew);
        }
      }
    }
  }

  const panel = document.createElement('details');
  panel.id = 'west-coast-gps';
  panel.open = true;

  const toggle = document.createElement('summary');
  const setToggleText = () => {
    toggle.textContent = (panel.open ? 'Hide' : 'Show') + ' GPS tracking and replay';
  };
  setToggleText();
  panel.addEventListener('toggle', setToggleText);

  const frame = document.createElement('iframe');
  frame.src = '/west-coast-offshore-grouped.html?race=1&embedded=1';
  frame.title = 'West Coast Offshore GPS replay and ranking board';
  if (!window.matchMedia('(max-width: 768px) and (orientation: portrait)').matches) frame.loading = 'lazy';
  frame.style.cssText = 'display:block;width:100%;height:78vh;min-height:520px;border:0';
  panel.append(toggle, frame);
  fleets[fleets.length - 1].after(panel);

  const printStyle = document.createElement('style');
  printStyle.textContent = '@media print { #west-coast-gps { display:none; } }'
    + '.fleet-section[data-block-id^="2026-11-20-rcyc-west-coast-offshore:"] '
    + ':is(.class-col,.helm-col,.crew-col) { display:table-cell!important; }';
  document.head.append(printStyle);
})();
