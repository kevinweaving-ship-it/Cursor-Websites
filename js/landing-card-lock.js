/**
 * Keep landing upcoming cards on the compact YN shell.
 * Rehome any card that left #temp-landing-hero-image. Do not clone list cards.
 */
(function () {
  "use strict";
  if (window.__ssaLandingCardLock) return;
  window.__ssaLandingCardLock = true;

  function col() {
    return document.getElementById("temp-landing-hero-image");
  }

  function lockImg(img, w, h) {
    if (!img || !img.style) return;
    img.style.setProperty("width", w + "px", "important");
    img.style.setProperty("height", h + "px", "important");
    img.style.setProperty("max-width", w + "px", "important");
    img.style.setProperty("max-height", h + "px", "important");
    img.style.setProperty("object-fit", "contain", "important");
    img.style.setProperty("display", "block", "important");
  }

  function lockCard(card) {
    if (!card || !card.querySelectorAll) return;
    Array.prototype.forEach.call(card.querySelectorAll(".sa-home-regatta-event-logo-link"), function (link) {
      link.style.setProperty("width", "78px", "important");
      link.style.setProperty("height", "58px", "important");
      link.style.setProperty("max-width", "78px", "important");
      link.style.setProperty("max-height", "58px", "important");
      link.style.setProperty("overflow", "hidden", "important");
      link.style.setProperty("min-width", "0", "important");
      link.style.setProperty("min-height", "0", "important");
    });
    Array.prototype.forEach.call(card.querySelectorAll(".sa-home-regatta-event-logo, .sa-home-regatta-event-logo-link img"), function (img) {
      lockImg(img, 78, 58);
    });
    Array.prototype.forEach.call(card.querySelectorAll(".sa-home-regatta-host-logo"), function (img) {
      lockImg(img, 76, 36);
    });
    Array.prototype.forEach.call(card.querySelectorAll("a.sa-home-regatta-host, a.sa-home-regatta-host-code, a.sa-home-regatta-host-name"), function (a) {
      a.style.setProperty("color", "inherit", "important");
      a.style.setProperty("text-decoration", "none", "important");
    });
  }

  function run() {
    var root = col();
    if (!root) return;
    var inner = root.querySelector(".landing-events-fit") || root;
    Array.prototype.forEach.call(document.querySelectorAll("article.landing-event-card"), function (card) {
      if (card.getAttribute("data-sa-live-clone") === "1") {
        if (card.parentNode) card.parentNode.removeChild(card);
        return;
      }
      if (!root.contains(card) && inner) inner.appendChild(card);
      lockCard(card);
    });
  }

  run();
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", run);
  window.addEventListener("load", run);
  var t = 0;
  function queue() {
    if (t) return;
    t = 1;
    requestAnimationFrame(function () {
      t = 0;
      run();
    });
  }
  var root = col();
  if (window.MutationObserver) {
    var obs = new MutationObserver(queue);
    if (root) obs.observe(root, { childList: true, subtree: true, attributes: true });
    if (document.body) obs.observe(document.body, { childList: true, subtree: false });
  }
})();
