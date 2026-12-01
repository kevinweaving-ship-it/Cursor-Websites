/**
 * Regatta ENTER — find yourself / sign-in / entry form.
 * Submit writes into the event fleet table (no email).
 */
(function () {
  "use strict";

  var MODAL_ID = "regatta-entry-modal";
  var state = {
    regattaId: "",
    eventName: "",
    mailto: "",
    session: null,
    profile: null,
    boats: [],
    entry: null, // current fleet entry for logged-in sailor on this regatta
    attachAs: null, // "helm" | "crew" when adding to existing boat
    selectedClass: null, // {class_id, class_name, logo_path, sail_numbers?}
    classSearchTimer: null,
    teammateSearchTimer: null,
    findSearchTimer: null,
    findSearchReq: 0,
  };

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function $(sel, root) {
    return (root || document).querySelector(sel);
  }

  function logoHtml(path, name) {
    var src = (path || "").trim();
    if (!src) {
      return '<span class="re-logo re-logo--empty" aria-hidden="true"></span>';
    }
    return (
      '<img class="re-logo" src="' +
      esc(src) +
      '" alt="' +
      esc(name || "") +
      '" loading="lazy" decoding="async" onerror="this.style.display=\'none\';this.nextElementSibling&&this.nextElementSibling.classList.add(\'re-logo--show\')" />' +
      '<span class="re-logo re-logo--empty" aria-hidden="true" style="display:none"></span>'
    );
  }

  function clubLineHtml(p) {
    var club = (p && p.club) || "";
    var logo = (p && p.club_logo) || (club ? "/api/club-logo/" + String(club).trim().toUpperCase() : "");
    if (!club) return '<div class="re-meta-line"><span>Club</span> —</div>';
    return (
      '<div class="re-meta-line re-meta-line--club"><span>Club</span> ' +
      '<span class="re-club-code">' +
      esc(club) +
      "</span>" +
      (logo
        ? '<img class="re-club-logo" src="' +
          esc(logo) +
          '" alt="' +
          esc(club) +
          '" loading="lazy" decoding="async" onerror="this.style.display=\'none\'" />'
        : "") +
      "</div>"
    );
  }

  function profileCardHtml(p) {
    p = p || {};
    return (
      '<div class="re-card re-card--profile">' +
      '<div class="re-name">' +
      esc(p.first_name || "") +
      " " +
      esc(p.last_name || "") +
      "</div>" +
      '<div class="re-meta-row">' +
      '<div class="re-meta-line"><span>SAS ID</span> ' +
      esc(p.sas_id || "—") +
      "</div>" +
      clubLineHtml(p) +
      "</div></div>"
    );
  }

  function ensureModal() {
    var el = document.getElementById(MODAL_ID);
    if (el) return el;
    el = document.createElement("div");
    el.id = MODAL_ID;
    el.className = "re-modal";
    el.setAttribute("aria-hidden", "true");
    el.innerHTML =
      '<div class="re-backdrop" data-re-close="1"></div>' +
      '<div class="re-panel" role="dialog" aria-modal="true" aria-labelledby="re-title">' +
      '<button type="button" class="re-x" data-re-close="1" aria-label="Close">&times;</button>' +
      '<div class="re-body" id="re-body"></div>' +
      "</div>";
    document.body.appendChild(el);
    el.addEventListener("click", function (e) {
      if (e.target && e.target.getAttribute("data-re-close") === "1") closeModal();
    });
    return el;
  }

  function openModal() {
    ensureModal().classList.add("re-open");
    ensureModal().setAttribute("aria-hidden", "false");
    document.body.classList.add("re-lock");
  }

  function closeModal() {
    var el = document.getElementById(MODAL_ID);
    if (!el) return;
    el.classList.remove("re-open");
    el.setAttribute("aria-hidden", "true");
    document.body.classList.remove("re-lock");
  }

  function setBody(html) {
    ensureModal();
    var b = document.getElementById("re-body");
    if (b) b.innerHTML = html;
    openModal();
  }

  async function fetchJson(url, opts) {
    var r = await fetch(url, Object.assign({ credentials: "include" }, opts || {}));
    if (!r.ok) {
      var detail = "";
      try {
        detail = (await r.json()).detail || "";
      } catch (e) {}
      throw new Error(detail || "HTTP " + r.status);
    }
    return r.json();
  }

  async function loadSession() {
    try {
      if (typeof checkSession === "function") {
        state.session = await checkSession();
      } else {
        state.session = await fetchJson(
          "/auth/session?path=" + encodeURIComponent(location.pathname || "/")
        );
      }
    } catch (e) {
      state.session = { valid: false };
    }
    return state.session && state.session.valid === true;
  }

  async function loadProfileForSas(sasId) {
    var data = await fetchJson("/api/regatta-entry/profile?sas_id=" + encodeURIComponent(sasId));
    state.profile = data.profile || null;
    state.boats = data.boats || [];
    return data;
  }

  async function loadMe() {
    var data = await fetchJson("/api/regatta-entry/me");
    state.profile = data.profile || null;
    state.boats = data.boats || [];
    return data;
  }

  function loginUrl() {
    var ret = location.pathname + location.search + location.hash;
    return "/login.html?returnTo=" + encodeURIComponent(ret);
  }

  function wireActions() {
    var root = document.getElementById("re-body");
    if (!root) return;
    root.querySelectorAll("[data-re-act]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var act = btn.getAttribute("data-re-act");
        if (act === "chooser") renderChooser();
        else if (act === "find") renderFindSelf();
        else if (act === "search") runSearch();
        else if (act === "login") location.href = loginUrl();
        else if (act === "email") {
          if (state.mailto) location.href = state.mailto;
        } else if (act === "form-draft") renderForm();
        else if (act === "form-me") { loadMe().then(function(){ renderForm(); }).catch(function(){ renderForm(); }); }
        else if (act === "add-another") { state.profile=null; state.boats=[]; state.selectedClass=null; renderChooser(); }
        else if (act === "submit") submitEntry();
        else if (act === "reload") location.reload();
      });
    });
  }

  function renderChooser() {
    var loggedIn = !!(state.session && state.session.valid);
    var meBtn = "";
    if (loggedIn && state.profile) {
      var nm = ((state.profile.first_name || "") + " " + (state.profile.last_name || "")).trim() || "me";
      meBtn =
        '<button type="button" class="re-btn re-btn--primary" data-re-act="form-me">' +
        '<span class="re-btn-title">Enter as ' + esc(nm) + '</span>' +
        '<span class="re-btn-sub">Use my signed-in profile</span></button>';
    }
    setBody(
      '<div class="re-hero">' +
        '<p class="re-kicker">Event entry</p>' +
        '<h2 id="re-title" class="re-h">' +
        esc(state.eventName || "Enter") +
        "</h2>" +
        '<p class="re-lead">Add an entry — you can do this more than once for other sailors.</p>' +
        "</div>" +
        '<div class="re-choices">' +
        meBtn +
        '<button type="button" class="re-btn' + (meBtn ? '' : ' re-btn--primary') + '" data-re-act="find">' +
        '<span class="re-btn-title">Find a sailor</span>' +
        '<span class="re-btn-sub">Name, surname or SAS ID (shared computer / admin)</span></button>' +
        '<button type="button" class="re-btn" data-re-act="login">' +
        '<span class="re-btn-title">Sign in / Sign up</span>' +
        '<span class="re-btn-sub">Use a SailingSA account</span></button>' +
        '<button type="button" class="re-btn re-btn--ghost" data-re-act="email">' +
        '<span class="re-btn-title">Email the club</span>' +
        '<span class="re-btn-sub">Fallback only</span></button>' +
        "</div>"
    );
    wireActions();
  }

  function renderFindSelf() {
    setBody(
      '<div class="re-hero">' +
        '<p class="re-kicker">Identify</p>' +
        '<h2 id="re-title" class="re-h">Find yourself</h2>' +
        '<p class="re-lead">Start typing — matches appear as you type (narrows with each letter).</p>' +
        "</div>" +
        '<div class="re-form">' +
        '<label class="re-lab">Name, surname or SAS ID' +
        '<input id="re-q" class="re-inp" placeholder="e.g. Tim Weav… or 21172" autocomplete="off"></label>' +
        '<div class="re-grid2">' +
        '<label class="re-lab">First name <span class="re-opt">(optional)</span><input id="re-fn" class="re-inp" autocomplete="given-name"></label>' +
        '<label class="re-lab">Surname <span class="re-opt">(optional)</span><input id="re-sn" class="re-inp" autocomplete="family-name"></label>' +
        "</div>" +
        '<p class="re-hint re-hint--tight">Partial spelling is fine. Click a match below.</p>' +
        '<div id="re-results" class="re-results re-results--live"><p class="re-muted">Type at least 2 characters…</p></div>' +
        '<div class="re-row">' +
        '<button type="button" class="re-btn re-btn--ghost" data-re-act="chooser">Back</button>' +
        '<button type="button" class="re-btn" data-re-act="login">Can\'t find me — Sign up</button>' +
        "</div></div>"
    );
    wireActions();
    wireFindLiveSearch();
    var q = $("#re-q");
    if (q) q.focus();
  }

  function wireFindLiveSearch() {
    var inputs = ["#re-q", "#re-fn", "#re-sn"];
    inputs.forEach(function (sel) {
      var el = $(sel);
      if (!el) return;
      el.addEventListener("input", function () {
        clearTimeout(state.findSearchTimer);
        state.findSearchTimer = setTimeout(runSearch, 180);
      });
      el.addEventListener("keydown", function (e) {
        if (e.key === "Enter") {
          e.preventDefault();
          clearTimeout(state.findSearchTimer);
          runSearch();
        }
      });
    });
  }

  async function runSearch() {
    var box = $("#re-results");
    if (!box) return;
    var first = ($("#re-fn") && $("#re-fn").value.trim()) || "";
    var sur = ($("#re-sn") && $("#re-sn").value.trim()) || "";
    var q = ($("#re-q") && $("#re-q").value.trim()) || "";
    var typed = (q || [first, sur].filter(Boolean).join(" ")).trim();
    if (typed.length < 2 && !(first.length >= 1 && sur.length >= 1)) {
      box.innerHTML = '<p class="re-muted">Type at least 2 characters…</p>';
      return;
    }
    var reqId = (state.findSearchReq = (state.findSearchReq || 0) + 1);
    box.innerHTML = '<p class="re-muted">Matching…</p>';
    var urls = [];
    if (/^\d+$/.test(typed)) {
      urls.push("/api/search?sas_id=" + encodeURIComponent(typed) + "&limit=20");
    }
    if (first || sur) {
      urls.push(
        "/api/search?first_names=" +
          encodeURIComponent(first) +
          "&surname=" +
          encodeURIComponent(sur) +
          "&limit=40&hub=1"
      );
    }
    if (q) {
      urls.push("/api/search?q=" + encodeURIComponent(q) + "&limit=40&hub=1");
    } else if (!first && !sur && typed) {
      urls.push("/api/search?q=" + encodeURIComponent(typed) + "&limit=40&hub=1");
    }
    if (!urls.length) {
      box.innerHTML = '<p class="re-muted">Type a name or SAS ID…</p>';
      return;
    }
    try {
      var seen = {};
      var rows = [];
      for (var i = 0; i < urls.length; i++) {
        var data = await fetchJson(urls[i]);
        if (reqId !== state.findSearchReq) return;
        var list = Array.isArray(data) ? data : data.results || [];
        list.forEach(function (r) {
          var id = String(r.sas_id || r.sa_sailing_id || r.sa_id || "").trim();
          if (!id || seen[id]) return;
          seen[id] = 1;
          rows.push(r);
        });
      }
      if (reqId !== state.findSearchReq) return;
      // Client-side narrow: prefer rows that contain typed tokens
      var tokens = typed
        .toLowerCase()
        .split(/\s+/)
        .filter(function (t) {
          return t.length >= 1 && !/^\d+$/.test(t);
        });
      if (tokens.length) {
        rows.sort(function (a, b) {
          function score(r) {
            var name = (
              r.full_name ||
              [r.first_names || r.first_name, r.surname || r.last_name].filter(Boolean).join(" ") ||
              ""
            ).toLowerCase();
            var hit = 0;
            tokens.forEach(function (t) {
              if (name.indexOf(t) >= 0) hit += 2;
              else if (name.split(/\s+/).some(function (w) { return w.indexOf(t) === 0; })) hit += 1;
            });
            return -hit;
          }
          return score(a) - score(b);
        });
      }
      if (!rows.length) {
        box.innerHTML =
          '<p class="re-warn">No matches yet — keep typing, or try another spelling.</p>';
        return;
      }
      box.innerHTML =
        '<p class="re-hint re-hint--tight">' +
        Math.min(rows.length, 40) +
        (rows.length === 1 ? " match" : " matches") +
        (rows.length > 40 ? "+" : "") +
        " — tap to select</p>" +
        '<ul class="re-list re-list--compact">' +
        rows
          .slice(0, 40)
          .map(function (r) {
            return "<li>" + sailorPickHtml(r) + "</li>";
          })
          .join("") +
        "</ul>";
      box.querySelectorAll(".re-pick").forEach(function (btn) {
        var id = btn.getAttribute("data-re-tm-sas") || btn.getAttribute("data-re-pick");
        if (!id) return;
        btn.setAttribute("data-re-pick", id);
        btn.addEventListener("click", function () {
          confirmIdentity(id);
        });
      });
    } catch (e) {
      if (reqId !== state.findSearchReq) return;
      box.innerHTML = '<p class="re-warn">Search failed. Try again.</p>';
    }
  }

  async function confirmIdentity(sasId) {
    setBody('<p class="re-muted">Loading profile…</p>');
    try {
      await loadProfileForSas(sasId);
      var p = state.profile || {};
      setBody(
        '<div class="re-hero">' +
          '<p class="re-kicker">Confirm</p>' +
          '<h2 id="re-title" class="re-h">Is this you?</h2></div>' +
          profileCardHtml(p) +
          '<div class="re-choices">' +
          '<button type="button" class="re-btn re-btn--primary" data-re-act="login">Sign in / Sign up to claim</button>' +
          '<button type="button" class="re-btn" data-re-act="form-draft">Continue to entry form</button>' +
          '<button type="button" class="re-btn re-btn--ghost" data-re-act="find">Back to search</button>' +
          "</div>"
      );
      try {
        sessionStorage.setItem("regatta_entry_pending_sas", String(sasId));
        sessionStorage.setItem("regatta_entry_return", location.pathname);
      } catch (e) {}
      wireActions();
    } catch (e) {
      setBody('<p class="re-warn">Could not load that sailor.</p>');
    }
  }

  function classRowHtml(b, selected) {
    var id = b.class_id != null ? String(b.class_id) : "";
    var name = b.class_name || "Class";
    var on = selected && String(selected.class_id) === id ? " re-class-opt--on" : "";
    return (
      '<button type="button" class="re-class-opt' +
      on +
      '" data-class-id="' +
      esc(id) +
      '" data-class-name="' +
      esc(name) +
      '" data-logo="' +
      esc(b.logo_path || "") +
      '">' +
      logoHtml(b.logo_path, name) +
      '<span class="re-class-opt-text"><span class="re-class-opt-name">' +
      esc(name) +
      "</span>" +
      (b.race_count
        ? '<span class="re-class-opt-sub">' + b.race_count + " races in history</span>"
        : "") +
      "</span></button>"
    );
  }

  function renderForm() {
    state.selectedClass = null;
    var p = state.profile || {};
    var history =
      (state.boats || []).length > 0
        ? (state.boats || []).map(function (b) {
            return classRowHtml(b, null);
          }).join("")
        : '<p class="re-muted">No classes in your results history yet — search the catalogue below.</p>';

    setBody(
      '<div class="re-hero">' +
        '<p class="re-kicker">Your entry</p>' +
        '<h2 id="re-title" class="re-h">Entry form</h2>' +
        '<p class="re-lead">' +
        esc(state.eventName || state.regattaId) +
        "</p></div>" +
        profileCardHtml(p) +
        '<div class="re-form">' +
        '<label class="re-lab">I am sailing as' +
        '<select id="re-role" class="re-inp re-select">' +
        '<option value="helm">Helm</option>' +
        '<option value="crew">Crew</option>' +
        '<option value="helm_with_crew">Helm with crew / teammate</option>' +
        '<option value="crew_with_helm">Crew with helm / teammate</option>' +
        "</select></label>" +
        '<div class="re-lab re-teammate-wrap" hidden>Teammate name' +
        '<div class="re-teammate-box">' +
        '<input id="re-teammate" class="re-inp" placeholder="Search name or SAS ID…" autocomplete="off">' +
        '<input type="hidden" id="re-teammate-sas" value="">' +
        '<div id="re-teammate-results" class="re-teammate-results"></div>' +
        '<div id="re-teammate-picked" class="re-teammate-picked" hidden></div>' +
        "</div>" +
        '<p class="re-hint re-hint--tight">Type to search, then choose a sailor (name + club).</p></div>' +
        '<div class="re-lab">Class / boat' +
        '<div class="re-class-panel">' +
        '<p class="re-section-label">From your history</p>' +
        '<div class="re-class-list" id="re-class-history">' +
        history +
        "</div>" +
        '<p class="re-section-label">Other valid class</p>' +
        '<input id="re-class-search" class="re-inp" placeholder="Search classes e.g. Optimist A, Ilca 6…" autocomplete="off">' +
        '<div class="re-class-list" id="re-class-search-results"></div>' +
        '<div id="re-class-selected" class="re-class-selected" hidden></div>' +
        "</div></div>" +
        '<label class="re-lab">Sail number' +
        '<select id="re-sail" class="re-inp re-select"><option value="">— Choose class first —</option></select></label>' +
        '<label class="re-lab re-sail-free-wrap" hidden>New / borrowed sail no.' +
        '<input id="re-sail-free" class="re-inp" placeholder="Sail number"></label>' +
        '<label class="re-lab">Boat name <span class="re-opt">(optional)</span>' +
        '<input id="re-boat" class="re-inp" placeholder="If named"></label>' +
        '<label class="re-lab">Note <span class="re-opt">(optional)</span>' +
        '<textarea id="re-note" class="re-inp re-ta" rows="2" placeholder="Borrowed boat, visiting, etc."></textarea></label>' +
        '<button type="button" class="re-btn re-btn--primary" data-re-act="submit">Add me to the fleet</button>' +
        '<p class="re-hint">Places you on the Open Fleet table for this event. No email is sent.</p>' +
        '<button type="button" class="re-btn re-btn--ghost" data-re-act="chooser">Cancel</button>' +
        "</div>"
    );
    wireActions();
    wireFormInteractions();
  }

  function setSelectedClass(cls) {
    state.selectedClass = cls;
    var box = $("#re-class-selected");
    if (box) {
      box.hidden = false;
      box.innerHTML =
        '<div class="re-class-opt re-class-opt--on re-class-opt--static">' +
        logoHtml(cls.logo_path, cls.class_name) +
        '<span class="re-class-opt-text"><span class="re-class-opt-name">Selected: ' +
        esc(cls.class_name) +
        "</span></span></div>";
    }
    document.querySelectorAll(".re-class-opt[data-class-id]").forEach(function (btn) {
      btn.classList.toggle(
        "re-class-opt--on",
        String(btn.getAttribute("data-class-id")) === String(cls.class_id || "")
      );
    });
    refreshSailOptions(cls);
  }

  function refreshSailOptions(cls) {
    var sailSel = $("#re-sail");
    var freeWrap = $(".re-sail-free-wrap");
    if (!sailSel) return;
    var sails = [];
    if (cls && cls.sail_numbers && cls.sail_numbers.length) sails = cls.sail_numbers;
    else {
      var hist = (state.boats || []).find(function (b) {
        return String(b.class_id) === String(cls && cls.class_id);
      });
      if (hist && hist.sail_numbers) sails = hist.sail_numbers;
    }
    var html = ['<option value="">— Select sail no. —</option>'];
    sails.forEach(function (sn) {
      html.push('<option value="' + esc(sn) + '">' + esc(sn) + "</option>");
    });
    html.push('<option value="__other__">Other / new / borrowed…</option>');
    sailSel.innerHTML = html.join("");
    if (freeWrap) freeWrap.hidden = sails.length > 0;
    sailSel.onchange = function () {
      if (freeWrap) freeWrap.hidden = sailSel.value !== "__other__" && !!sailSel.value;
      if (!sailSel.value && sails.length === 0 && freeWrap) freeWrap.hidden = false;
    };
  }

  function sailorPickHtml(r) {
    var id = String(r.sas_id || r.sa_sailing_id || r.sa_id || "").trim();
    var name =
      r.full_name ||
      [r.first_names || r.first_name, r.surname || r.last_name].filter(Boolean).join(" ") ||
      "Sailor";
    var club = r.club || r.primary_club || r.club_1 || "";
    var clubLogo = club ? "/api/club-logo/" + String(club).trim().toUpperCase() : "";
    return (
      '<button type="button" class="re-pick re-pick--teammate" data-re-tm-sas="' +
      esc(id) +
      '" data-re-tm-name="' +
      esc(name) +
      '" data-re-tm-club="' +
      esc(club) +
      '"><span class="re-pick-main">' +
      esc(name) +
      '</span><span class="re-pick-meta">' +
      (club
        ? '<span class="re-pick-club"><span class="re-club-code">' +
          esc(club) +
          "</span>" +
          (clubLogo
            ? '<img class="re-club-logo re-club-logo--sm" src="' +
              esc(clubLogo) +
              '" alt="" loading="lazy" decoding="async" onerror="this.style.display=\'none\'" />'
            : "") +
          "</span>"
        : "<span>No club</span>") +
      " · SAS " +
      esc(id) +
      "</span></button>"
    );
  }

  function clearTeammatePick() {
    var hid = $("#re-teammate-sas");
    var picked = $("#re-teammate-picked");
    var inp = $("#re-teammate");
    if (hid) hid.value = "";
    if (picked) {
      picked.hidden = true;
      picked.innerHTML = "";
    }
    if (inp) {
      inp.value = "";
      inp.hidden = false;
      inp.focus();
    }
  }

  function setTeammatePick(sasId, name, club) {
    var hid = $("#re-teammate-sas");
    var picked = $("#re-teammate-picked");
    var results = $("#re-teammate-results");
    var inp = $("#re-teammate");
    if (hid) hid.value = String(sasId || "");
    if (inp) {
      inp.value = name || "";
      inp.hidden = true;
    }
    if (results) results.innerHTML = "";
    if (picked) {
      picked.hidden = false;
      var clubLogo = club ? "/api/club-logo/" + String(club).trim().toUpperCase() : "";
      picked.innerHTML =
        '<div class="re-teammate-chip">' +
        '<div class="re-teammate-chip-text">' +
        '<span class="re-pick-main">' +
        esc(name || "") +
        "</span>" +
        '<span class="re-pick-meta">' +
        (club
          ? '<span class="re-pick-club"><span class="re-club-code">' +
            esc(club) +
            "</span>" +
            (clubLogo
              ? '<img class="re-club-logo re-club-logo--sm" src="' +
                esc(clubLogo) +
                '" alt="" loading="lazy" decoding="async" onerror="this.style.display=\'none\'" />'
              : "") +
            "</span>"
          : "") +
        (sasId ? " · SAS " + esc(String(sasId)) : "") +
        "</span></div>" +
        '<button type="button" class="re-teammate-clear" data-re-tm-clear="1" aria-label="Change teammate">&times;</button>' +
        "</div>";
    }
  }

  function wireTeammateSearch() {
    var inp = $("#re-teammate");
    var results = $("#re-teammate-results");
    var wrap = $(".re-teammate-wrap");
    if (!inp || !results) return;
    if (wrap) {
      wrap.addEventListener("click", function (e) {
        if (e.target && e.target.getAttribute("data-re-tm-clear") === "1") {
          clearTeammatePick();
        }
      });
    }
    results.addEventListener("click", function (e) {
      var btn = e.target.closest("[data-re-tm-sas]");
      if (!btn) return;
      setTeammatePick(
        btn.getAttribute("data-re-tm-sas"),
        btn.getAttribute("data-re-tm-name"),
        btn.getAttribute("data-re-tm-club")
      );
    });
    inp.addEventListener("input", function () {
      var hid = $("#re-teammate-sas");
      if (hid) hid.value = "";
      clearTimeout(state.teammateSearchTimer);
      var q = inp.value.trim();
      if (q.length < 2) {
        results.innerHTML = "";
        return;
      }
      results.innerHTML = '<p class="re-muted">Searching sailors…</p>';
      state.teammateSearchTimer = setTimeout(async function () {
        try {
          var urls = ["/api/search?q=" + encodeURIComponent(q) + "&limit=20&hub=1"];
          if (/^\d+$/.test(q)) urls.push("/api/search?sas_id=" + encodeURIComponent(q) + "&limit=10");
          var seen = {};
          var rows = [];
          for (var i = 0; i < urls.length; i++) {
            var data = await fetchJson(urls[i]);
            var list = Array.isArray(data) ? data : data.results || [];
            list.forEach(function (r) {
              var id = String(r.sas_id || r.sa_sailing_id || r.sa_id || "").trim();
              if (!id || seen[id]) return;
              // Don't offer the entrant as their own teammate
              if (state.profile && String(state.profile.sas_id) === id) return;
              seen[id] = 1;
              rows.push(r);
            });
          }
          if (!rows.length) {
            results.innerHTML = '<p class="re-warn">No sailors found — try another spelling.</p>';
            return;
          }
          results.innerHTML =
            '<ul class="re-list re-list--compact">' +
            rows
              .slice(0, 20)
              .map(function (r) {
                return "<li>" + sailorPickHtml(r) + "</li>";
              })
              .join("") +
            "</ul>";
        } catch (err) {
          results.innerHTML = '<p class="re-warn">Search failed. Try again.</p>';
        }
      }, 220);
    });
  }

  function wireFormInteractions() {
    var role = $("#re-role");
    if (role) {
      role.addEventListener("change", function () {
        var w = $(".re-teammate-wrap");
        if (w)
          w.hidden = !(role.value === "helm_with_crew" || role.value === "crew_with_helm");
        if (w && w.hidden) clearTeammatePick();
      });
    }
    wireTeammateSearch();
    var hist = $("#re-class-history");
    if (hist) {
      hist.addEventListener("click", function (e) {
        var btn = e.target.closest(".re-class-opt[data-class-id]");
        if (!btn) return;
        var id = btn.getAttribute("data-class-id");
        var boat = (state.boats || []).find(function (b) {
          return String(b.class_id) === String(id);
        });
        setSelectedClass(
          boat || {
            class_id: id,
            class_name: btn.getAttribute("data-class-name"),
            logo_path: btn.getAttribute("data-logo"),
            sail_numbers: [],
          }
        );
      });
    }
    var search = $("#re-class-search");
    var results = $("#re-class-search-results");
    if (search && results) {
      search.addEventListener("input", function () {
        clearTimeout(state.classSearchTimer);
        var q = search.value.trim();
        if (q.length < 2) {
          results.innerHTML = "";
          return;
        }
        results.innerHTML = '<p class="re-muted">Searching classes…</p>';
        state.classSearchTimer = setTimeout(async function () {
          try {
            var data = await fetchJson(
              "/api/regatta-entry/classes?q=" +
                encodeURIComponent(q) +
                "&limit=20" +
                (state.profile && state.profile.sas_id
                  ? "&sas_id=" + encodeURIComponent(state.profile.sas_id)
                  : "")
            );
            var list = (data && data.classes) || [];
            if (!list.length) {
              results.innerHTML = '<p class="re-warn">No matching catalogue classes.</p>';
              return;
            }
            results.innerHTML = list
              .map(function (c) {
                return classRowHtml(c, state.selectedClass);
              })
              .join("");
          } catch (e) {
            results.innerHTML = '<p class="re-warn">Class search failed.</p>';
          }
        }, 220);
      });
      results.addEventListener("click", function (e) {
        var btn = e.target.closest(".re-class-opt[data-class-id]");
        if (!btn) return;
        setSelectedClass({
          class_id: btn.getAttribute("data-class-id"),
          class_name: btn.getAttribute("data-class-name"),
          logo_path: btn.getAttribute("data-logo"),
          sail_numbers: [],
        });
      });
    }
  }

  function collectForm() {
    var p = state.profile || {};
    var cls = state.selectedClass;
    if (!cls || !cls.class_name) return null;
    var sailSel = $("#re-sail");
    var sail = sailSel ? sailSel.value : "";
    var sailFree = false;
    if (sail === "__other__" || !sail) {
      sailFree = true;
      sail = ($("#re-sail-free") && $("#re-sail-free").value.trim()) || "";
    }
    return {
      regatta_id: state.regattaId,
      event_name: state.eventName,
      first_name: p.first_name || "",
      last_name: p.last_name || "",
      sas_id: p.sas_id || "",
      club: p.club || "",
      role: ($("#re-role") && $("#re-role").value) || "helm",
      teammate: ($("#re-teammate") && $("#re-teammate").value.trim()) || "",
      teammate_sas_id: ($("#re-teammate-sas") && $("#re-teammate-sas").value.trim()) || "",
      class_id: cls.class_id,
      class_name: cls.class_name,
      class_free: false,
      sail_number: sail,
      sail_free: sailFree,
      boat_name: ($("#re-boat") && $("#re-boat").value.trim()) || "",
      note: ($("#re-note") && $("#re-note").value.trim()) || "",
    };
  }

  async function submitEntry() {
    var payload = collectForm();
    if (!payload) {
      alert("Please select a class (from history or search).");
      return;
    }
    if (!payload.sail_number) {
      alert("Please choose or type a sail number.");
      return;
    }
    var role = payload.role;
    if (role === "helm_with_crew" || role === "crew_with_helm") {
      if (!payload.teammate_sas_id || !payload.teammate) {
        alert("Please search and select your teammate from the list.");
        return;
      }
    }
    setBody('<p class="re-muted">Adding you to the fleet…</p>');
    try {
      var res = await fetchJson("/api/regatta-entry/submit", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      setBody(
        '<div class="re-hero">' +
          '<p class="re-kicker">Done</p>' +
          '<h2 id="re-title" class="re-h">You\'re on the fleet</h2>' +
          '<p class="re-lead">Rank ' +
          esc(String(res.rank || "")) +
          " · " +
          esc(payload.class_name) +
          " · Sail " +
          esc(payload.sail_number) +
          "</p></div>" +
          '<div class="re-card"><p class="re-ok">Entry saved on the Open Fleet table for this event.</p></div>' +
          '<div class="re-choices">' +
          '<button type="button" class="re-btn re-btn--primary" data-re-act="add-another">Add another entry</button>' +
          '<button type="button" class="re-btn" data-re-act="reload">Show fleet table</button>' +
          '<button type="button" class="re-btn re-btn--ghost" data-re-close="1">Close</button>' +
          "</div>"
      );
      wireActions();
    } catch (e) {
      setBody(
        '<p class="re-warn">Could not add you to the fleet: ' +
          esc(e.message || "error") +
          "</p>" +
          '<button type="button" class="re-btn" data-re-act="form-draft">Back to form</button>' +
          (state.mailto
            ? '<button type="button" class="re-btn re-btn--ghost" data-re-act="email">Email the club instead</button>'
            : "")
      );
      wireActions();
    }
  }

  async function startEntry(cfg) {
    state.regattaId = cfg.regattaId || "";
    state.eventName = cfg.eventName || "";
    state.mailto = cfg.mailto || "";
    state.selectedClass = null;
    state.profile = null;
    state.boats = [];
    ensureModal();
    setBody('<p class="re-muted">Opening entry…</p>');
    openModal();
    var loggedIn = await loadSession();
    if (loggedIn) {
      try { await loadMe(); } catch (e) {}
    }
    // Always chooser so shared PCs / admin can enter other sailors repeatedly
    renderChooser();
  }

  function openFromEnterEl(a) {
    if (!a) return;
    startEntry({
      regattaId: a.getAttribute("data-regatta-id") || "",
      eventName: a.getAttribute("data-event-name") || document.title || "",
      mailto: a.getAttribute("data-mailto") || "",
    });
  }

  function bindEnterLinks() {
    document.querySelectorAll('.eis-enter[data-regatta-entry="1"]').forEach(function (a) {
      if (a.__reBound) return;
      a.__reBound = true;
      a.addEventListener("click", function (e) {
        e.preventDefault();
        e.stopPropagation();
        openFromEnterEl(a);
      });
    });
  }

  if (!window.__reEnterDelegated) {
    window.__reEnterDelegated = true;
    document.addEventListener(
      "click",
      function (e) {
        var t = e.target;
        if (!t || !t.closest) return;
        var a = t.closest('.eis-enter[data-regatta-entry="1"]');
        if (!a) return;
        e.preventDefault();
        e.stopPropagation();
        openFromEnterEl(a);
      },
      true
    );
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bindEnterLinks);
  } else {
    bindEnterLinks();
  }
  window.RegattaEntry = { open: startEntry, bind: bindEnterLinks };
})();


/* Start the West Coast Offshore tracker independently of the cached results script. */
(() => {
  const slug = '2026-11-20-rcyc-west-coast-offshore';
  if (location.pathname.replace(/\/$/, '') !== '/regatta/' + slug) return;

  const results = document.querySelector('.regatta-page');
  const lastFleet = results?.querySelector('.fleet-section[data-block-id="' + slug + ':class-c"]');
  if (!lastFleet) return;

  let panel = results.querySelector('#west-coast-gps');
  if (!panel) {
    panel = document.createElement('details');
    panel.id = 'west-coast-gps';
    panel.open = true;
    const toggle = document.createElement('summary');
    const updateLabel = () => {
      toggle.textContent = (panel.open ? 'Hide' : 'Show') + ' GPS tracking and replay';
    };
    updateLabel();
    panel.addEventListener('toggle', updateLabel);
    panel.append(toggle);
  }
  if (lastFleet.nextElementSibling !== panel) lastFleet.after(panel);

  let frame = panel.querySelector('iframe');
  if (!frame) {
    frame = document.createElement('iframe');
    frame.title = 'West Coast Offshore GPS tracking and replay';
    frame.style.cssText = 'display:block;width:100%;height:78vh;min-height:520px;border:0';
    panel.append(frame);
  }
  frame.loading = 'eager';
  const grouped = new URL('/west-coast-offshore-grouped.html?race=1&embedded=1', location.origin);
  if (!frame.getAttribute('src') || new URL(frame.src).pathname !== grouped.pathname) {
    frame.src = grouped.href;
  }
})();
