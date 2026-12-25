/* HMYC joint Nationals: host-only entry form; existing fuzzy sailor search. */
(() => {
  "use strict";
  const form = document.getElementById("hmyc-nationals-entry");
  if (!form) return;
  const rid = "2026-11-14-hmyc-flying-fifteen-soling-nationals";
  const endpoint = "/api/club/hmyc-joint-nationals/entries";
  const message = form.querySelector("[role=status]");
  const fleet = form.elements.class_id;
  const sail = form.elements.sail_number;
  const edit = form.elements.entry_id;
  const extra = form.querySelector("[data-crew2]");
  const submit = form.querySelector('button[type="submit"]');
  const byName = new Intl.Collator("en-ZA", { sensitivity: "base", numeric: true });
  const entries = new Map();
  const people = new Map();
  const pickers = Array.from(form.querySelectorAll("[data-picker]")).map((box) => {
    const key = box.dataset.picker;
    const input = box.querySelector("input");
    const select = box.querySelector("select");
    const status = box.querySelector("[data-match-status]");
    const addName = box.querySelector("[data-add-name]");
    let timer, controller, unmatched = "";
    const reset = (label) => select.replaceChildren(new Option(label, ""));
    const clearSearch = () => {
      clearTimeout(timer);
      if (controller) controller.abort();
      unmatched = "";
      addName.hidden = true;
      status.textContent = "";
    };
    const set = (id, name) => {
      clearSearch();
      people.delete(key);
      input.value = name || "";
      reset("Type at least two letters");
      if (!name) return;
      if (id) {
        select.add(new Option(name + " · SAS " + id, String(id), true, true));
        people.set(key, { id: String(id) });
      } else {
        people.set(key, { name });
        status.textContent = "Non-SAS name";
      }
    };
    input.addEventListener("input", () => {
      clearSearch();
      people.delete(key);
      const q = input.value.trim();
      reset(q.length >= 2 ? "Searching…" : "Type at least two letters");
      if (q.length < 2) return;
      timer = setTimeout(async () => {
        controller = new AbortController();
        try {
          const url = "/api/search?" + new URLSearchParams({ q, limit: "30", hub: "1" });
          const res = await fetch(url, { credentials: "same-origin", signal: controller.signal });
          if (!res.ok) throw Error("Search unavailable");
          const data = await res.json();
          if (!Array.isArray(data)) throw Error("Search unavailable");
          if (input.value.trim() !== q) return;
          const seen = new Map();
          for (const row of data) {
            const id = String(row.sas_id || "").trim();
            if (!/^\d+$/.test(id) || seen.has(id)) continue;
            const name = [row.first_names, row.surname].filter(Boolean).join(" ").trim();
            if (name) seen.set(id, { id, name, club: row.club, surname: row.surname || name });
          }
          const found = [...seen.values()].sort((a, b) =>
            byName.compare(a.surname, b.surname) || byName.compare(a.name, b.name) || byName.compare(a.id, b.id));
          reset(found.length ? "Select a sailor" : "No match");
          for (const r of found) select.add(new Option(r.name + (r.club ? " · " + r.club : "") + " · SAS " + r.id, r.id));
          if (!found.length) {
            unmatched = q;
            status.textContent = "No matching SAS sailor";
            addName.hidden = false;
          }
        } catch (err) {
          if (err.name !== "AbortError" && input.value.trim() === q) reset("Search unavailable — type to retry");
        }
      }, 220);
    });
    select.addEventListener("change", () => {
      if (select.value) people.set(key, { id: select.value });
      else people.delete(key);
    });
    addName.addEventListener("click", () => {
      if (unmatched && unmatched === input.value.trim()) set(null, unmatched);
    });
    return { box, key, input, set };
  });
  const names = { sas_id: "helm_name", crew_sas_id: "crew_name", crew2_sas_id: "crew2_name" };
  const sync = () => { extra.hidden = fleet.value !== "69"; };
  fleet.addEventListener("change", sync);
  sync();
  fetch(endpoint, { credentials: "same-origin", cache: "no-store" })
    .then(async (r) => { if (!r.ok) throw Error(); return r.json(); })
    .then((data) => {
      for (const row of data.entries || []) {
        const id = String(row.result_id);
        entries.set(id, row);
        edit.add(new Option((Number(row.class_id) === 69 ? "Soling" : "Flying 15") + " · " + row.sail_number + " · " + row.helm_name, id));
      }
    })
    .catch(() => { message.textContent = "Saved entry list unavailable. Reload to retry."; });
  edit.addEventListener("change", () => {
    const row = entries.get(edit.value);
    fleet.disabled = sail.readOnly = !!row;
    if (row) fleet.value = String(row.class_id);
    sail.value = row ? row.sail_number : "";
    for (const p of pickers) p.set(row && row[p.key], row && row[names[p.key]]);
    submit.textContent = row ? "Save names" : "Add entry";
    message.textContent = "";
    sync();
  });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (submit.disabled) return;
    if (!sail.value.trim() || !people.has("sas_id")) {
      message.textContent = "Enter a sail number and select or add a helm.";
      return;
    }
    const body = { class_id: Number(fleet.value), sail_number: sail.value.trim() };
    for (const p of pickers) {
      if (p.box.hidden) continue;
      const person = people.get(p.key);
      if (p.input.value.trim() && !person) {
        message.textContent = "Select each named sailor, or use Add name if there is no match.";
        return;
      }
      if (person) body[person.id ? p.key : names[p.key]] = person.id || person.name;
    }
    submit.disabled = edit.disabled = true;
    message.textContent = "Saving entry…";
    try {
      const response = await fetch(edit.value ? endpoint + "/" + encodeURIComponent(edit.value) : "/api/club/regattas/" + rid + "/entries", {
        method: edit.value ? "PATCH" : "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json" }, body: JSON.stringify(body)
      });
      const data = await response.json();
      if (!response.ok || !data.ok) throw Error(typeof data.detail === "string" ? data.detail : "Entry could not be saved.");
      message.textContent = "Entry saved.";
      window.location.reload();
    } catch (err) {
      message.textContent = err.message || "Entry could not be saved.";
      submit.disabled = edit.disabled = false;
    }
  });
})();
