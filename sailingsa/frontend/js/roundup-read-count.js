(function () {
  var match = location.pathname.match(/\/sailing-roundup\/issues\/(\d{4}-\d{2}-\d{2})/);
  if (!match) return;
  var style = document.createElement("style");
  style.textContent = ".weekly-roundup-edition .edition-lead .roundup-read-count{display:block;margin-top:4px;font:500 10px/1.2 Arial,sans-serif;letter-spacing:.04em;text-transform:none;color:#e5c394}";
  document.head.appendChild(style);
  fetch("/api/roundup-read-counts", { cache: "no-store" })
    .then(function (r) { return r.json(); })
    .then(function (data) {
      if (!data || !data.by_date) return;
      var reads = data.by_date[match[1]];
      if (reads == null) return;
      var deck = document.querySelector(".edition-lead .deck");
      if (!deck || deck.querySelector(".roundup-read-count")) return;
      var node = document.createElement("span");
      node.className = "roundup-read-count";
      node.textContent = reads + " reads";
      deck.appendChild(node);
    })
    .catch(function () {});
})();

(function () {
  if (document.querySelector('script[src*="roundup-reactions.js"]')) return;
  var s = document.createElement("script");
  s.src = "/js/roundup-reactions.js?v=dockside26";
  s.defer = true;
  document.head.appendChild(s);
})();

