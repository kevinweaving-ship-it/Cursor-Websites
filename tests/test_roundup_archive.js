"use strict";

var path = require("path");
var archive = require(path.join(__dirname, "..", "js", "roundup-archive.js"));

function assert(cond, msg) {
  if (!cond) throw new Error(msg || "assertion failed");
}

assert(archive.isPlaceholderItem({ headline: "The leader wins Mirror Nationals at LDYC" }), "leader headline");
assert(archive.isPlaceholderItem({ headline: "USSA", excerpt: "The leader · USSA · 1 entries" }), "1 entries");
assert(!archive.isPlaceholderItem({ headline: "HYC Club Racing and MAC TSL and 2026 VLC Regatta" }), "real headline");

assert(archive.realImageUrl({ image: "" }) === "", "empty image");
assert(
  archive.realImageUrl({
    image: "https://sailingsa.co.za/sailing-roundup/issues/2026-12-07/media/2026-12-05-hyc-club-racing-hero.jpg",
  }).indexOf("hyc-club-racing-hero.jpg") !== -1,
  "real hero"
);
assert(archive.realImageUrl({ image: "https://example.com/placeholder.png" }) === "", "placeholder url");

assert(
  archive.issuePath({ url: "https://sailingsa.co.za/sailing-roundup/issues/2026-12-07/" }) ===
    "/sailing-roundup/issues/2026-12-07/",
  "issue path"
);
assert(archive.issuePath({ published_at: "2026-11-16" }) === "/sailing-roundup/issues/2026-11-16/", "from date");

var vis = archive.visibleItems([
  { headline: "The leader wins Mirror Nationals", image: "https://x/a.jpg" },
  {
    headline: "HYC Club Racing",
    published_at: "2026-12-07",
    url: "https://sailingsa.co.za/sailing-roundup/issues/2026-12-07/",
    image: "https://sailingsa.co.za/sailing-roundup/issues/2026-12-07/media/2026-12-05-hyc-club-racing-hero.jpg",
  },
]);
assert(vis.length === 1 && vis[0].headline === "HYC Club Racing", "drops placeholder keeps real");

console.log("roundup-archive tests passed");
