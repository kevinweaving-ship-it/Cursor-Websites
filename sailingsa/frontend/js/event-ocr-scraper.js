(function () {
  var STORAGE_KEY = "event-ocr-scraper-divider";
  var state = {
    session: null,
    selectedTab: "status",
    selectedSourceId: null,
    dirty: false,
    droppedFile: null,
    mirror: null,
    activeMirrorField: null,
    draftSaveLabel: "Draft idle",
  };

  var refs = {
    eventSearch: document.getElementById("ocr-event-search"),
    eventInput: document.getElementById("ocr-event-input"),
    sourceInput: document.getElementById("ocr-source-input"),
    file: document.getElementById("ocr-file-input"),
    drop: document.getElementById("ocr-drop"),
    processBtn: document.getElementById("ocr-process-btn"),
    loadEventBtn: document.getElementById("ocr-load-event-btn"),
    newDraftBtn: document.getElementById("ocr-new-draft-btn"),
    clearBtn: document.getElementById("ocr-clear-btn"),
    status: document.getElementById("ocr-status"),
    left: document.getElementById("ocr-left-panel"),
    right: document.getElementById("ocr-right-panel"),
    divider: document.getElementById("ocr-divider"),
    tabs: document.getElementById("ocr-panel-tabs"),
    leftBody: document.getElementById("ocr-left-content"),
    sourceTabs: document.getElementById("ocr-source-tabs"),
    rightBody: document.getElementById("ocr-right-content"),
    prevBtn: document.getElementById("ocr-prev-event"),
    nextBtn: document.getElementById("ocr-next-event"),
    currentEvent: document.getElementById("ocr-current-event"),
    progressPercent: document.getElementById("ocr-progress-percent"),
    progressStage: document.getElementById("ocr-progress-stage"),
    progressFill: document.getElementById("ocr-progress-fill"),
    progressMeta: document.getElementById("ocr-progress-meta"),
    matchPercent: document.getElementById("ocr-match-percent"),
    matchStatus: document.getElementById("ocr-match-status"),
    matchFill: document.getElementById("ocr-match-fill"),
    matchComponents: document.getElementById("ocr-match-components"),
  };

  function esc(v) {
    return String(v == null ? "" : v)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function qs() {
    return new URLSearchParams(window.location.search);
  }

  function slugifyLikeServer(s) {
    return String(s || "")
      .trim()
      .toLowerCase()
      .replace(/[^\w\s-]+/g, "")
      .replace(/[\s-]+/g, "-")
      .replace(/^-+|-+$/g, "");
  }

  function setStatus(msg, isError) {
    refs.status.textContent = msg || "";
    refs.status.className = "ocr-status" + (isError ? " is-error" : "");
  }

  function setBusy(on, msg) {
    refs.processBtn.disabled = !!on;
    refs.loadEventBtn.disabled = !!on;
    refs.newDraftBtn.disabled = !!on;
    refs.clearBtn.disabled = !!on;
    refs.prevBtn.disabled = !!on || !state.session || !state.session.navigation || !state.session.navigation.previous;
    refs.nextBtn.disabled = !!on || !state.session || !state.session.navigation || !state.session.navigation.next;
    setStatus(msg || "");
  }

  function setSummaryBar(summary) {
    summary = summary || {};
    if (refs.matchPercent) refs.matchPercent.textContent = summary.matchText || "Not calculated";
    if (refs.matchStatus) refs.matchStatus.textContent = summary.processingText || "Idle";
    if (refs.matchFill) refs.matchFill.style.width = String(summary.matchPercent || 0) + "%";
    if (refs.progressPercent) refs.progressPercent.textContent = "Changes " + String(summary.changeCount || 0);
    if (refs.progressStage) refs.progressStage.textContent = "Errors " + String(summary.errorCount || 0) + " | Warnings " + String(summary.warningCount || 0);
    if (refs.progressFill) refs.progressFill.style.width = String(Math.min(100, Math.max(0, summary.progressPercent || 0))) + "%";
    if (refs.progressMeta) refs.progressMeta.textContent = summary.meta || state.draftSaveLabel || "";
    if (refs.matchComponents) refs.matchComponents.textContent = summary.componentsText || "";
  }

  async function fetchJson(url, options) {
    var res = await fetch(url, options || {});
    var data = await res.json().catch(function () {
      return {};
    });
    if (!res.ok) {
      throw new Error(data.detail || ("HTTP " + res.status));
    }
    return data;
  }

  function activeTabList() {
    if (!state.session) return ["status"];
    if (state.session.mode === "existing_event") {
      return ["status", "event", "url_review", "metadata", "warnings", "errors"];
    }
    return ["status", "header", "url_review", "results", "raw_text", "raw_tables", "warnings", "errors", "metadata"];
  }

  function tabLabel(key) {
    return {
      status: "Status",
      event: "Event",
      header: "Header",
      url_review: "URL Review",
      results: "Results",
      raw_text: "Raw Text",
      raw_tables: "Raw Tables",
      warnings: "Warnings",
      errors: "Errors",
      metadata: "Metadata",
    }[key] || key;
  }

  function renderTabs() {
    if (state.session && state.session.mode === "existing_event") {
      refs.tabs.innerHTML = '<div class="ocr-panel-label">LIVE REFERENCE</div>';
      return;
    }
    var tabs = activeTabList();
    if (tabs.indexOf(state.selectedTab) === -1) {
      state.selectedTab = tabs[0];
    }
    refs.tabs.innerHTML = tabs
      .map(function (tab) {
        return '<button class="ocr-tab' + (tab === state.selectedTab ? ' is-active' : '') + '" data-tab="' + esc(tab) + '">' + esc(tabLabel(tab)) + "</button>";
      })
      .join("");
    refs.tabs.querySelectorAll("[data-tab]").forEach(function (el) {
      el.addEventListener("click", function () {
        state.selectedTab = el.getAttribute("data-tab");
        persistDraft({ ui_state: { selected_tab: state.selectedTab } }, false);
        renderLeft();
        renderTabs();
      });
    });
  }

  function renderToolbar() {
    var nav = state.session && state.session.navigation;
    refs.currentEvent.textContent = nav && nav.current_label ? nav.current_label : "No event loaded";
    refs.prevBtn.disabled = !nav || !nav.previous;
    refs.nextBtn.disabled = !nav || !nav.next;
  }

  function kvCard(title, items) {
    var rows = (items || [])
      .map(function (item) {
        return "<dt>" + esc(item.label) + "</dt><dd>" + esc(item.value) + "</dd>";
      })
      .join("");
    return '<section class="ocr-card"><h3>' + esc(title) + '</h3><dl class="ocr-kv">' + rows + "</dl></section>";
  }

  function renderStatusTab() {
    if (!state.session) return '<div class="ocr-empty">Load a document URL, SailingSA event URL, or upload a file.</div>';
    var blocks = [];
    blocks.push(
      kvCard("Session", [
        { label: "Session ID", value: state.session.session_id || "" },
        { label: "Mode", value: state.session.mode || "" },
        { label: "Created", value: state.session.created_at || "" },
        { label: "Updated", value: state.session.updated_at || "" },
      ])
    );
    if (state.session.navigation && state.session.navigation.position) {
      blocks.push(
        '<section class="ocr-card"><h3>Event Position</h3><div class="ocr-badge">Event ' +
          esc(state.session.navigation.position) +
          " of " +
          esc(state.session.navigation.total) +
          "</div></section>"
      );
    }
    return '<div class="ocr-section">' + blocks.join("") + "</div>";
  }

  function renderEventTab() {
    var eventData = state.session && state.session.left_panel;
    if (!eventData) return '<div class="ocr-empty">No event loaded.</div>';
    return '<div class="ocr-section">' + kvCard("Existing Event Fields", eventData.fields || []) + "</div>";
  }

  function renderHeaderTab() {
    var left = state.session && state.session.left_panel;
    var header = (left && left.header) || {};
    return (
      '<div class="ocr-section">' +
      kvCard("Detected Header", [
        { label: "Title guess", value: header.title_line_guess || "" },
        { label: "Dates found", value: (header.dates_found || []).join(", ") },
        { label: "Header char length", value: header.char_len_first_page || "" },
      ]) +
      ((header.first_lines || []).length
        ? '<section class="ocr-card"><h3>Source Lines</h3><ol class="ocr-list">' +
          header.first_lines.map(function (line) { return "<li>" + esc(line) + "</li>"; }).join("") +
          "</ol></section>"
        : "") +
      "</div>"
    );
  }

  function buildSuggestedReviewHtml(review) {
    var current = review.current || {};
    var suggested = review.suggested || {};
    var conflicts = review.conflicts || [];
    var conflictHtml = conflicts.length
      ? '<section class="ocr-card"><h3>Conflict / Alias Review</h3><ul class="ocr-list">' +
        conflicts.map(function (c) {
          return "<li><strong>" + esc(c.status || "") + ":</strong> " + esc(c.canonical_url || c.match_reason || "") + "</li>";
        }).join("") +
        "</ul></section>"
      : "";
    return (
      '<div class="ocr-url-review">' +
      '<section class="ocr-card"><h3>Current Live URL</h3><dl class="ocr-kv">' +
      '<dt>Event name</dt><dd>' + esc(current.event_name || "") + "</dd>" +
      '<dt>Start date</dt><dd>' + esc(current.start_date || "") + "</dd>" +
      '<dt>End date</dt><dd>' + esc(current.end_date || "") + "</dd>" +
      '<dt>Slug</dt><dd>' + esc(current.slug || "") + "</dd>" +
      '<dt>Canonical URL</dt><dd>' + esc(current.canonical_url || "") + "</dd>" +
      "</dl></section>" +
      '<section class="ocr-card"><h3>Suggested Canonical URL</h3>' +
      '<div class="ocr-form-grid">' +
      '<label>Event name<input id="ocr-suggested-name" type="text" value="' + esc(suggested.event_name || "") + '"></label>' +
      '<label>End date<input id="ocr-suggested-end-date" type="date" value="' + esc(suggested.end_date || suggested.selected_date || "") + '"></label>' +
      '<label>Slug<input id="ocr-suggested-slug" type="text" value="' + esc(suggested.slug || "") + '"></label>' +
      '<label>Canonical URL<input id="ocr-suggested-url" type="text" value="' + esc(suggested.canonical_url || "") + '" readonly></label>' +
      "</div>" +
      '<dl class="ocr-kv" style="margin-top:.9rem">' +
      '<dt>Status</dt><dd>' + esc(review.status || "") + "</dd>" +
      '<dt>Reason</dt><dd>' + esc(review.reason || "") + "</dd>" +
      '<dt>Difference</dt><dd>' + esc(review.difference_summary || "") + "</dd>" +
      "</dl>" +
      '<div class="ocr-actions" style="margin-top:.9rem">' +
      '<button class="ocr-btn ocr-btn--ghost" type="button" data-url-choice="keep_existing">Keep Existing</button>' +
      '<button class="ocr-btn" type="button" data-url-choice="use_suggested">Use Suggested</button>' +
      '<button class="ocr-btn ocr-btn--ghost" type="button" data-url-choice="edit_suggested">Edit Suggested</button>' +
      "</div>" +
      '<div class="ocr-muted" style="margin-top:.75rem">Current choice: ' + esc(review.choice || "") + "</div>" +
      "</section>" +
      conflictHtml +
      "</div>"
    );
  }

  function renderResultsTab() {
    var tables = (((state.session || {}).left_panel || {}).raw_tables) || [];
    if (!tables.length) return '<div class="ocr-empty">No parsed tables.</div>';
    var html = tables.map(function (fleet) {
      var races = Math.max(0, (((fleet.meta || {}).races_sailed) || 0));
      var raceHeaders = [];
      for (var i = 1; i <= races; i += 1) raceHeaders.push("R" + i);
      return (
        '<section class="ocr-card"><h3>' +
        esc(fleet.fleet_label || fleet.class_name || "Overall") +
        '</h3><div class="ocr-table-wrap"><table class="ocr-table"><thead><tr><th>Rank</th><th>Sail</th><th>Helm</th><th>Crew</th><th>Club</th>' +
        raceHeaders.map(function (h) { return "<th>" + esc(h) + "</th>"; }).join("") +
        "<th>Total</th><th>Nett</th></tr></thead><tbody>" +
        (fleet.rows || []).map(function (row) {
          return (
            "<tr><td>" + esc(row.rank) + "</td><td>" + esc(row.sail_number) + "</td><td>" + esc(row.helm_name) +
            "</td><td>" + esc(row.crew_name) + "</td><td>" + esc(row.club_raw) + "</td>" +
            raceHeaders.map(function (_, idx) { return "<td>" + esc(((row.race_scores || {})[String(idx + 1)]) || "") + "</td>"; }).join("") +
            "<td>" + esc(row.total) + "</td><td>" + esc(row.nett) + "</td></tr>"
          );
        }).join("") +
        "</tbody></table></div></section>"
      );
    }).join("");
    return '<div class="ocr-section">' + html + "</div>";
  }

  function renderRawTextTab() {
    var raw = (((state.session || {}).left_panel || {}).raw_text) || "";
    return '<section class="ocr-card"><h3>Raw Extracted Text</h3><pre style="white-space:pre-wrap;word-break:break-word">' + esc(raw) + "</pre></section>";
  }

  function renderRawTablesTab() {
    var raw = (((state.session || {}).left_panel || {}).raw_tables) || [];
    return '<section class="ocr-card"><h3>Raw Table Extraction</h3><pre style="white-space:pre-wrap;word-break:break-word">' + esc(JSON.stringify(raw, null, 2)) + "</pre></section>";
  }

  function renderListTab(title, items) {
    if (!(items || []).length) return '<div class="ocr-empty">No ' + esc(title.toLowerCase()) + ".</div>";
    return '<section class="ocr-card"><h3>' + esc(title) + '</h3><ul class="ocr-list">' +
      items.map(function (item) { return "<li>" + esc(item) + "</li>"; }).join("") +
      "</ul></section>";
  }

  function renderMetadataTab() {
    var meta = (((state.session || {}).left_panel || {}).metadata) || {};
    var items = Object.keys(meta).sort().map(function (key) {
      return { label: key.replace(/_/g, " "), value: typeof meta[key] === "object" ? JSON.stringify(meta[key]) : meta[key] };
    });
    return '<div class="ocr-section">' + kvCard("Extraction Metadata", items) + "</div>";
  }

  function bindUrlReview() {
    if (!state.session || !state.session.url_review) return;
    var nameInput = document.getElementById("ocr-suggested-name");
    var endDateInput = document.getElementById("ocr-suggested-end-date");
    var slugInput = document.getElementById("ocr-suggested-slug");
    var urlInput = document.getElementById("ocr-suggested-url");
    if (!nameInput || !slugInput || !urlInput) return;
    function sync(manualSlug) {
      if (!manualSlug) {
        slugInput.value = slugifyLikeServer((nameInput.value || "").replace(/^20\d{2}\s+/, ""));
      }
      var full = endDateInput.value && slugInput.value
        ? "https://sailingsa.co.za/regatta/" + endDateInput.value + "-" + slugInput.value
        : "";
      urlInput.value = full;
      state.session.url_review.suggested = {
        event_name: nameInput.value,
        end_date: endDateInput.value,
        slug: slugInput.value,
        canonical_url: full
      };
      persistDraft({
        draft: {
          suggested_url_review: state.session.url_review.suggested,
          url_review_choice: state.session.url_review.choice || "edit_suggested"
        }
      }, false);
    }
    nameInput.addEventListener("input", function () { sync(false); });
    endDateInput.addEventListener("input", function () { sync(true); });
    slugInput.addEventListener("input", function () { sync(true); });
    document.querySelectorAll("[data-url-choice]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        state.session.url_review.choice = btn.getAttribute("data-url-choice");
        state.dirty = true;
        persistDraft({ draft: { url_review_choice: state.session.url_review.choice } }, false);
        renderLeft();
      });
    });
  }

  function renderLeft() {
    if (!state.session) {
      refs.leftBody.innerHTML = '<div class="ocr-empty">Load a document or event to start auditing.</div>';
      return;
    }
    var html = "";
    switch (state.selectedTab) {
      case "event":
        html = renderEventTab();
        break;
      case "header":
        html = renderHeaderTab();
        break;
      case "url_review":
        html = buildSuggestedReviewHtml(state.session.url_review || {});
        break;
      case "results":
        html = renderResultsTab();
        break;
      case "raw_text":
        html = renderRawTextTab();
        break;
      case "raw_tables":
        html = renderRawTablesTab();
        break;
      case "warnings":
        html = renderListTab("Warnings", (((state.session || {}).left_panel || {}).warnings) || []);
        break;
      case "errors":
        html = renderListTab("Errors", (((state.session || {}).left_panel || {}).errors) || []);
        break;
      case "metadata":
        html = renderMetadataTab();
        break;
      default:
        html = renderStatusTab();
        break;
    }
    refs.leftBody.innerHTML = html;
    bindUrlReview();
  }

  function renderSourceTabs() {
    if (state.session && state.session.mode === "existing_event") {
      refs.sourceTabs.innerHTML = '<div class="ocr-panel-label">EDITABLE MIRROR</div>';
      return;
    }
    var sources = (state.session && state.session.sources) || [];
    state.selectedSourceId = state.selectedSourceId || state.session && state.session.active_source_id || (sources[0] && sources[0].source_id);
    refs.sourceTabs.innerHTML = sources.length
      ? sources.map(function (source) {
          return '<button class="ocr-source-tab' + (String(source.source_id) === String(state.selectedSourceId) ? ' is-active' : '') + '" data-source-id="' + esc(source.source_id) + '">' + esc(source.label || source.filename || source.source_id) + "</button>";
        }).join("")
      : "";
    refs.sourceTabs.querySelectorAll("[data-source-id]").forEach(function (el) {
      el.addEventListener("click", function () {
        state.selectedSourceId = el.getAttribute("data-source-id");
        persistDraft({ ui_state: { selected_source_id: state.selectedSourceId } }, false);
        renderSourceTabs();
        renderRight();
      });
    });
  }

  function renderRight() {
    if (!state.session) {
      refs.rightBody.innerHTML = '<div class="ocr-empty">Original source will appear here.</div>';
      refs.sourceTabs.innerHTML = "";
      return;
    }
    if (state.session.mode === "existing_event") {
      renderSourceTabs();
      renderExistingMirrorMode();
      return;
    }
    renderSourceTabs();
    var sources = state.session.sources || [];
    var source = sources.find(function (item) { return String(item.source_id) === String(state.selectedSourceId); });
    if (!source) {
      refs.rightBody.innerHTML = '<div class="ocr-empty">NO SOURCE DOCUMENT LINKED</div>';
      return;
    }
    if (source.previewable && source.actual_type === "pdf") {
      refs.rightBody.innerHTML =
        '<iframe class="ocr-preview-frame" src="/api/event-ocr-scraper/session/' +
        encodeURIComponent(state.session.session_id) +
        "/source/" +
        encodeURIComponent(source.source_id) +
        '/preview"></iframe>';
      return;
    }
    if (source.previewable && source.actual_type === "image") {
      refs.rightBody.innerHTML =
        '<div class="ocr-preview-image-wrap"><img class="ocr-preview-image" src="/api/event-ocr-scraper/session/' +
        encodeURIComponent(state.session.session_id) +
        "/source/" +
        encodeURIComponent(source.source_id) +
        '/preview" alt=""></div>';
      return;
    }
    refs.rightBody.innerHTML =
      '<section class="ocr-card ocr-source-meta"><h3>' +
      esc(source.label || "Source") +
      "</h3>" +
      "<div><strong>URL:</strong> " +
      (source.final_url ? '<a class="ocr-link" href="' + esc(source.final_url) + '" target="_blank" rel="noopener">' + esc(source.final_url) + "</a>" : "—") +
      "</div><div><strong>Filename:</strong> " + esc(source.filename || "") + "</div>" +
      "<div><strong>Type:</strong> " + esc(source.actual_type || "") + "</div>" +
      '<div class="ocr-empty">This source is linked but not previewable in the first release.</div></section>';
  }

  function updateBrowserState() {
    var params = new URLSearchParams();
    if (state.session && state.session.event_id) {
      params.set("event_id", state.session.event_id);
    }
    var query = params.toString();
    history.replaceState({}, "", window.location.pathname + (query ? "?" + query : ""));
  }

  function renderSession(session) {
    state.session = session;
    state.selectedTab = (((session || {}).ui_state || {}).selected_tab) || state.selectedTab || "status";
    state.selectedSourceId = (((session || {}).ui_state || {}).selected_source_id) || session.active_source_id || state.selectedSourceId;
    state.dirty = false;
    state.mirror = null;
    state.activeMirrorField = null;
    renderToolbar();
    renderTabs();
    renderLeft();
    renderRight();
    updateBrowserState();
  }

  async function persistDraft(payload, noisy) {
    if (!state.session) return;
    try {
      var data = await fetchJson("/api/event-ocr-scraper/session/" + encodeURIComponent(state.session.session_id) + "/draft", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload || {})
      });
      state.session = data;
      state.dirty = true;
      state.draftSaveLabel = "Draft saved";
      if (noisy) setStatus("Draft saved");
    } catch (err) {
      state.draftSaveLabel = "Draft save failed";
      if (noisy) setStatus(err.message || "Draft save failed", true);
    }
  }

  function ensureExternalStyles(doc) {
    (doc.querySelectorAll('link[rel="stylesheet"][href], style') || []).forEach(function (node) {
      if (node.tagName === "LINK") {
        var href = node.getAttribute("href");
        if (!href) return;
        if (document.head.querySelector('link[data-live-mirror="' + CSS.escape(href) + '"]')) return;
        var link = document.createElement("link");
        link.rel = "stylesheet";
        link.href = href;
        link.setAttribute("data-live-mirror", href);
        document.head.appendChild(link);
      } else if (node.tagName === "STYLE") {
        var marker = node.textContent || "";
        if (document.head.querySelector('style[data-live-mirror-style="' + marker.length + '"]')) return;
        var style = document.createElement("style");
        style.textContent = marker;
        style.setAttribute("data-live-mirror-style", String(marker.length));
        document.head.appendChild(style);
      }
    });
  }

  function normalizeContainer(doc) {
    return doc.querySelector("main") || doc.querySelector(".main-content") || doc.body;
  }

  function collectEditableNodes(root) {
    return Array.prototype.slice.call(root.querySelectorAll("h1,h2,h3,h4,p,span,td,th,li,dd,a")).filter(function (el) {
      if (!el) return false;
      if (el.closest("script,style,noscript,svg,header,footer,nav")) return false;
      if ((el.textContent || "").trim().length === 0) return false;
      return true;
    });
  }

  function updateMirrorSummary() {
    var left = ((state.session || {}).left_panel) || {};
    var errors = (left.errors || []).length;
    var warnings = (left.warnings || []).length;
    var changes = state.mirror && state.mirror.changes ? Object.keys(state.mirror.changes).length : 0;
    setSummaryBar({
      matchText: "100%",
      matchPercent: 100,
      processingText: "Processing complete",
      progressPercent: 100,
      changeCount: changes,
      errorCount: errors,
      warningCount: warnings,
      meta: state.draftSaveLabel || "Draft idle",
      componentsText: "Live event mirrored on left | Editable duplicate on right",
    });
  }

  function attachMirrorEditing(root) {
    var changes = (((state.session || {}).draft || {}).mirror_changes) || {};
    state.mirror = { changes: changes };
    collectEditableNodes(root).forEach(function (el, idx) {
      var id = String(idx + 1);
      el.setAttribute("data-mirror-id", id);
      el.setAttribute("contenteditable", "true");
      el.classList.add("ocr-mirror-editable");
      var original = (el.textContent || "").trim();
      el.setAttribute("data-original-value", original);
      if (changes[id]) {
        el.textContent = changes[id].value;
        el.classList.add("ocr-edited");
      }
      el.addEventListener("focus", function () {
        state.activeMirrorField = id;
      });
      el.addEventListener("input", function () {
        var current = (el.textContent || "").trim();
        var initial = el.getAttribute("data-original-value") || "";
        if (current !== initial) {
          state.mirror.changes[id] = { original: initial, value: current };
          el.classList.add("ocr-edited");
        } else {
          delete state.mirror.changes[id];
          el.classList.remove("ocr-edited");
        }
        state.draftSaveLabel = "Draft saving...";
        updateMirrorSummary();
        clearTimeout(attachMirrorEditing._t);
        attachMirrorEditing._t = setTimeout(function () {
          persistDraft({ draft: { mirror_changes: state.mirror.changes } }, false).then(updateMirrorSummary);
        }, 350);
      });
    });
  }

  async function loadMirrorHtml(url) {
    var res = await fetch(url, { credentials: "same-origin" });
    if (!res.ok) throw new Error("Mirror load failed");
    var text = await res.text();
    var parser = new DOMParser();
    var doc = parser.parseFromString(text, "text/html");
    ensureExternalStyles(doc);
    return normalizeContainer(doc).innerHTML;
  }

  function mirrorActionsHtml() {
    return (
      '<div class="ocr-mirror-actions">' +
      '<button class="ocr-btn ocr-btn--ghost" type="button" id="ocr-undo-field">Undo field</button>' +
      '<button class="ocr-btn ocr-btn--ghost" type="button" id="ocr-undo-all">Undo all</button>' +
      '<button class="ocr-btn ocr-btn--ghost" type="button" id="ocr-keep-existing">Keep existing</button>' +
      '<button class="ocr-btn ocr-btn--ghost" type="button" id="ocr-accept-suggested">Accept suggested</button>' +
      '<button class="ocr-btn ocr-btn--ghost" type="button" id="ocr-validate-draft">Validate draft</button>' +
      '<button class="ocr-btn ocr-btn--ghost" type="button" id="ocr-preview-changes">Preview changes</button>' +
      '<button class="ocr-btn" type="button" id="ocr-apply-approved" disabled>Apply approved changes</button>' +
      '</div>'
    );
  }

  function bindMirrorActions(root) {
    var undoField = document.getElementById("ocr-undo-field");
    var undoAll = document.getElementById("ocr-undo-all");
    if (undoField) {
      undoField.addEventListener("click", function () {
        if (!state.activeMirrorField) return;
        var el = root.querySelector('[data-mirror-id="' + state.activeMirrorField + '"]');
        if (!el) return;
        el.textContent = el.getAttribute("data-original-value") || "";
        el.dispatchEvent(new Event("input", { bubbles: true }));
      });
    }
    if (undoAll) {
      undoAll.addEventListener("click", function () {
        root.querySelectorAll("[data-mirror-id]").forEach(function (el) {
          el.textContent = el.getAttribute("data-original-value") || "";
          el.classList.remove("ocr-edited");
        });
        state.mirror.changes = {};
        persistDraft({ draft: { mirror_changes: {} } }, false).then(updateMirrorSummary);
      });
    }
  }

  async function renderExistingMirrorMode() {
    var eventData = (state.session && state.session.event) || {};
    var url = eventData.canonical_public_url || eventData.current_live_url;
    if (!url) {
      refs.leftBody.innerHTML = '<div class="ocr-empty">No current live event URL.</div>';
      refs.rightBody.innerHTML = '<div class="ocr-empty">No editable mirror available.</div>';
      updateMirrorSummary();
      return;
    }
    refs.leftBody.innerHTML = '<div class="ocr-live-shell"><div class="ocr-live-loading">Loading live event…</div></div>';
    refs.rightBody.innerHTML = '<div class="ocr-live-shell"><div class="ocr-live-loading">Building editable mirror…</div></div>';
    try {
      var html = await loadMirrorHtml(url);
      refs.leftBody.innerHTML = '<div class="ocr-live-shell"><div class="ocr-live-reference">' + html + "</div></div>";
      refs.rightBody.innerHTML = '<div class="ocr-live-shell">' + mirrorActionsHtml() + '<div id="ocr-editable-mirror" class="ocr-editable-mirror">' + html + "</div></div>";
      var root = document.getElementById("ocr-editable-mirror");
      attachMirrorEditing(root);
      bindMirrorActions(root);
      updateMirrorSummary();
    } catch (err) {
      refs.leftBody.innerHTML = '<div class="ocr-empty">Live reference failed: ' + esc(err.message || "load failed") + "</div>";
      refs.rightBody.innerHTML = '<div class="ocr-empty">Editable mirror failed: ' + esc(err.message || "load failed") + "</div>";
      setStatus(err.message || "Mirror load failed", true);
      updateMirrorSummary();
    }
  }

  async function processSource() {
    var file = state.droppedFile || (refs.file.files && refs.file.files[0]);
    var value = (refs.sourceInput.value || "").trim();
    if (!file && !value) {
      setStatus("Enter a source document URL or choose a file", true);
      return;
    }
    setBusy(true, "Processing...");
    try {
      var session;
      if (file) {
        var fd = new FormData();
        fd.append("file", file);
        session = await fetchJson("/api/event-ocr-scraper/upload", { method: "POST", body: fd });
      } else {
        session = await fetchJson("/api/event-ocr-scraper/url", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ url: value })
        });
      }
      renderSession(session);
      setStatus("Ready");
    } catch (err) {
      setStatus(err.message || "Processing failed", true);
    } finally {
      setBusy(false, refs.status.textContent);
    }
  }

  async function loadEventFromInput() {
    var value = (refs.eventInput.value || "").trim();
    if (!value) {
      setStatus("Enter a SailingSA parent event URL", true);
      return;
    }
    if (!/^https?:\/\/(www\.)?sailingsa\.co\.za\/regatta\//i.test(value)) {
      setStatus("Event URL must be a SailingSA parent event URL under /regatta/", true);
      return;
    }
    setBusy(true, "Loading event...");
    try {
      var session = await fetchJson("/api/event-ocr-scraper/resolve-event", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: value })
      });
      renderSession(session);
      setStatus("Event loaded");
    } catch (err) {
      setStatus(err.message || "Event load failed", true);
    } finally {
      setBusy(false, refs.status.textContent);
    }
  }

  async function navigateToEvent(eventId) {
    if (!eventId) return;
    if (state.dirty) {
      var ok = window.confirm("This event has staged draft changes. Navigate anyway and keep the current draft session?");
      if (!ok) return;
    }
    setBusy(true, "Loading event...");
    try {
      var session = await fetchJson("/api/event-ocr-scraper/resolve-event", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ event_id: eventId })
      });
      renderSession(session);
      setStatus("Event loaded");
    } catch (err) {
      setStatus(err.message || "Navigation failed", true);
    } finally {
      setBusy(false, refs.status.textContent);
    }
  }

  function clearAll() {
    state.session = null;
    state.selectedTab = "status";
    state.selectedSourceId = null;
    state.dirty = false;
    refs.eventInput.value = "";
    refs.sourceInput.value = "";
    refs.file.value = "";
    state.droppedFile = null;
    refs.tabs.innerHTML = "";
    refs.sourceTabs.innerHTML = "";
    refs.leftBody.innerHTML = '<div class="ocr-empty">Load a document or event to start auditing.</div>';
    refs.rightBody.innerHTML = '<div class="ocr-empty">Original source will appear here.</div>';
    refs.currentEvent.textContent = "No event loaded";
    history.replaceState({}, "", window.location.pathname);
    setStatus("Cleared");
  }

  function initDivider() {
    var dragging = false;
    var pct = parseFloat(localStorage.getItem(STORAGE_KEY) || "50");
    if (!(pct > 20 && pct < 80)) pct = 50;
    refs.left.style.flexBasis = pct + "%";
    refs.divider.addEventListener("mousedown", function () {
      dragging = true;
      document.body.style.cursor = "col-resize";
    });
    window.addEventListener("mousemove", function (e) {
      if (!dragging || window.innerWidth < 1100) return;
      var bounds = refs.divider.parentElement.getBoundingClientRect();
      var next = ((e.clientX - bounds.left) / bounds.width) * 100;
      if (next < 20) next = 20;
      if (next > 80) next = 80;
      refs.left.style.flexBasis = next + "%";
      localStorage.setItem(STORAGE_KEY, String(next));
    });
    window.addEventListener("mouseup", function () {
      dragging = false;
      document.body.style.cursor = "";
    });
  }

  function initDnD() {
    ["dragenter", "dragover"].forEach(function (name) {
      refs.drop.addEventListener(name, function (e) {
        e.preventDefault();
        refs.drop.classList.add("is-drag");
      });
    });
    ["dragleave", "drop"].forEach(function (name) {
      refs.drop.addEventListener(name, function (e) {
        e.preventDefault();
        refs.drop.classList.remove("is-drag");
      });
    });
    refs.drop.addEventListener("drop", function (e) {
      var files = e.dataTransfer && e.dataTransfer.files;
      if (files && files[0]) {
        state.droppedFile = files[0];
        refs.sourceInput.value = "";
        setStatus("File ready: " + files[0].name);
      }
    });
  }

  async function initFromQuery() {
    var params = qs();
    var eventId = params.get("event_id");
    if (!eventId) return;
    await navigateToEvent(eventId);
  }

  refs.processBtn.addEventListener("click", processSource);
  refs.loadEventBtn.addEventListener("click", loadEventFromInput);
  refs.file.addEventListener("change", function () {
    state.droppedFile = refs.file.files && refs.file.files[0] ? refs.file.files[0] : null;
    if (state.droppedFile) {
      refs.sourceInput.value = "";
      setStatus("File ready: " + state.droppedFile.name);
    }
  });
  refs.newDraftBtn.addEventListener("click", function () {
    refs.eventInput.value = "";
    refs.currentEvent.textContent = "New event draft";
    setStatus("New event draft mode");
  });
  refs.clearBtn.addEventListener("click", clearAll);
  refs.prevBtn.addEventListener("click", function () {
    navigateToEvent(state.session && state.session.navigation && state.session.navigation.previous && state.session.navigation.previous.event_id);
  });
  refs.nextBtn.addEventListener("click", function () {
    navigateToEvent(state.session && state.session.navigation && state.session.navigation.next && state.session.navigation.next.event_id);
  });
  refs.sourceInput.addEventListener("keydown", function (e) {
    if (e.key === "Enter") {
      e.preventDefault();
      processSource();
    }
  });
  refs.eventInput.addEventListener("keydown", function (e) {
    if (e.key === "Enter") {
      e.preventDefault();
      loadEventFromInput();
    }
  });
  initDivider();
  initDnD();
  renderLeft();
  renderRight();
  initFromQuery();
})();
