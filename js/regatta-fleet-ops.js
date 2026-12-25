(function () {
  function isSaEdit() {
    var p = document.querySelector(".regatta-page");
    return !!(p && p.classList.contains("regatta-page--super-admin-edit"));
  }

  function applyFleetHtml(html, bid) {
    var ok = false;
    try {
      if (window.wcApplyFleetSectionHtml && bid && html) {
        ok = !!window.wcApplyFleetSectionHtml(String(html), String(bid), "", null);
      }
    } catch (e) {
      ok = false;
      try {
        console.error("[fleet-ops] apply failed", e);
      } catch (z) {}
    }
    if (ok) return true;
    // Last resort so SA never sits on a stale grid after a successful save.
    try {
      location.reload();
    } catch (z2) {}
    return false;
  }

  async function patchOps(rid, body) {
    var r = await fetch(
      "/api/super-admin/regatta/" + encodeURIComponent(rid) + "/fleet-block-ops",
      {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify(body),
      }
    );
    var j = {};
    try {
      j = await r.json();
    } catch (e) {}
    if (!r.ok) {
      alert((j && j.detail) || "Save failed " + r.status);
      return null;
    }
    return j;
  }

  var _racesBusy = false;
  var _racesLast = "";

  async function saveRacesInput(t) {
    if (!t || !isSaEdit() || _racesBusy) return;
    var rid = t.getAttribute("data-regatta-id") || "";
    var bid = t.getAttribute("data-block-id") || "";
    var n = parseInt(t.value, 10);
    if (isNaN(n) || n < 0 || n > 99) {
      alert("Races must be 0–99");
      return;
    }
    var key = rid + "|" + bid + "|" + n;
    if (key === _racesLast) return;
    _racesBusy = true;
    t.disabled = true;
    try {
      var j = await patchOps(rid, { block_id: bid, races_sailed: n });
      if (j && j.fleet_section_html) {
        _racesLast = key;
        applyFleetHtml(j.fleet_section_html, j.block_id || bid);
      } else if (j) {
        location.reload();
      }
    } finally {
      _racesBusy = false;
      // Input may have been replaced by applyFleetHtml.
      try {
        t.disabled = false;
      } catch (z) {}
    }
  }

  document.addEventListener(
    "change",
    async function (e) {
      var t = e.target;
      if (!t || !t.closest) return;
      if (!isSaEdit()) return;
      if (t.classList && t.classList.contains("fleet-entries-closed")) {
        var rid = t.getAttribute("data-regatta-id") || "";
        var bid = t.getAttribute("data-block-id") || "";
        var j = await patchOps(rid, {
          block_id: bid,
          entries_closed: !!t.checked,
        });
        if (j && j.fleet_section_html) {
          applyFleetHtml(j.fleet_section_html, j.block_id || bid);
        } else if (j) {
          location.reload();
        }
        return;
      }
      if (t.classList && t.classList.contains("fleet-races-input")) {
        await saveRacesInput(t);
      }
    },
    true
  );

  // Click-out of Races box must save + refresh (change alone is unreliable on some browsers).
  document.addEventListener(
    "blur",
    function (e) {
      var t = e.target;
      if (!t || !t.classList || !t.classList.contains("fleet-races-input")) return;
      if (!isSaEdit()) return;
      setTimeout(function () {
        saveRacesInput(t);
      }, 30);
    },
    true
  );

  document.addEventListener(
    "keydown",
    function (e) {
      var t = e.target;
      if (!t || !t.classList || !t.classList.contains("fleet-races-input")) return;
      if (!isSaEdit()) return;
      if (e.key !== "Enter") return;
      e.preventDefault();
      t.blur();
    },
    true
  );

  document.addEventListener(
    "click",
    async function (e) {
      var btn = e.target && e.target.closest && e.target.closest(".fleet-entry-del");
      if (!btn) return;
      e.preventDefault();
      e.stopPropagation();
      if (!isSaEdit()) return;
      var rid = btn.getAttribute("data-result-id");
      if (!rid) return;
      if (!confirm("Delete / clear this entry line?")) return;
      var r = await fetch(
        "/api/super-admin/result/" + encodeURIComponent(rid) + "/clear-entry",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          credentials: "include",
          body: JSON.stringify({ ui_context: "regatta" }),
        }
      );
      var j = {};
      try {
        j = await r.json();
      } catch (e2) {}
      if (!r.ok) {
        alert((j && j.detail) || "Delete failed " + r.status);
        return;
      }
      if (j.fleet_section_html && j.block_id) {
        applyFleetHtml(j.fleet_section_html, j.block_id);
      } else {
        location.reload();
      }
    },
    true
  );
})();
