/**
 * MAC Rietvlei club cam.
 * Play only the SailingSA HLS proxy. Never fetch cape-town.at from the browser
 * (no CORS on their playlist).
 */
(function () {
  'use strict';
  if (window.__SSA_MAC_CLUB_CAM__) return;
  window.__SSA_MAC_CLUB_CAM__ = true;

  var PLAY = '/api/club-cam/mac/live';
  var STATUS = '/api/club-cam/mac';
  var HLS_SRC = 'https://cdn.jsdelivr.net/npm/hls.js@1.5.20/dist/hls.min.js';
  var CSS_ID = 'mac-club-cam-css';
  var hlsWait = null;

  function root() {
    return document.getElementById('mac-club-cam') || document.querySelector('[data-mac-club-cam]');
  }

  function injectCss() {
    if (document.getElementById(CSS_ID)) return;
    var s = document.createElement('style');
    s.id = CSS_ID;
    s.textContent =
      '.club-mac-cam,.club-live-cam.club-mac-cam{width:100%;max-width:100%;margin-top:10px;padding:0;overflow:hidden}' +
      '.club-mac-cam .cam-shot,.club-mac-cam .cam-cell{position:relative;aspect-ratio:16/9;width:100%;background:#000;overflow:hidden}' +
      '.club-mac-cam video{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;background:#000}' +
      '.club-mac-cam .cam-cap{position:absolute;left:8px;top:8px;z-index:2;color:#fff;font:700 12px Arial,Helvetica,sans-serif;text-shadow:0 1px 2px #000}' +
      '.club-mac-cam .mac-cam-stamp{position:absolute;right:8px;top:8px;z-index:2;display:flex;align-items:center;gap:6px;color:#fff;font:700 12px Arial,Helvetica,sans-serif;text-shadow:0 1px 2px #000}' +
      '.club-mac-cam .mac-cam-stamp-dot{width:8px;height:8px;border-radius:50%;background:#ef4444}' +
      '.club-mac-cam .mac-cam-stamp--off .mac-cam-stamp-dot{background:#9ca3af}' +
      '.club-mac-cam[hidden]{display:none!important}';
    document.head.appendChild(s);
  }

  function withHls(cb) {
    if (window.Hls) {
      cb(window.Hls);
      return;
    }
    if (hlsWait) {
      hlsWait.push(cb);
      return;
    }
    hlsWait = [cb];
    var s = document.createElement('script');
    s.src = HLS_SRC;
    s.async = true;
    s.onload = function () {
      var q = hlsWait;
      hlsWait = null;
      var i;
      for (i = 0; i < q.length; i++) q[i](window.Hls);
    };
    s.onerror = function () {
      var q = hlsWait;
      hlsWait = null;
      var i;
      for (i = 0; i < q.length; i++) q[i](null);
    };
    document.head.appendChild(s);
  }

  function playUrl() {
    return PLAY + '?t=' + Date.now() + '&fresh=1';
  }

  function setStamp(box, live) {
    var stamp = box.querySelector('[data-mac-cam-stamp]');
    if (!stamp) {
      stamp = document.createElement('div');
      stamp.className = 'mac-cam-stamp';
      stamp.setAttribute('data-mac-cam-stamp', '');
      stamp.innerHTML =
        '<span class="mac-cam-stamp-dot" aria-hidden="true"></span>' +
        '<span data-mac-cam-stamp-label>LIVE</span>';
      var cell = box.querySelector('.cam-shot, .cam-cell') || box;
      cell.appendChild(stamp);
    }
    stamp.classList.toggle('mac-cam-stamp--off', !live);
    var label = stamp.querySelector('[data-mac-cam-stamp-label]');
    if (label) label.textContent = live ? 'LIVE' : 'Offline';
  }

  function pollStatus(box) {
    function tick() {
      fetch(STATUS + '?_=' + Date.now(), { credentials: 'same-origin', cache: 'no-store' })
        .then(function (r) {
          return r && r.ok ? r.json() : null;
        })
        .then(function (data) {
          setStamp(box, !!(data && data.live));
        })
        .catch(function () {
          setStamp(box, false);
        });
    }
    tick();
    window.setInterval(function () {
      if (!document.hidden) tick();
    }, 20000);
  }

  function start() {
    var box = root();
    if (!box || box.getAttribute('data-mac-started') === '1') return;
    box.setAttribute('data-mac-started', '1');
    injectCss();
    var cell = box.querySelector('.cam-shot, .cam-cell');
    if (!cell) {
      cell = document.createElement('div');
      cell.className = 'cam-shot cam-cell';
      box.appendChild(cell);
    }
    var video = box.querySelector('video');
    if (!video) {
      video = document.createElement('video');
      cell.appendChild(video);
    }
    video.muted = true;
    video.defaultMuted = true;
    video.playsInline = true;
    video.setAttribute('muted', '');
    video.setAttribute('playsinline', '');
    video.setAttribute('webkit-playsinline', '');
    video.controls = false;
    video.removeAttribute('controls');
    var src = playUrl();
    function goPlay() {
      var p = video.play();
      if (p && p.catch) p.catch(function () {});
    }
    if (video.canPlayType && video.canPlayType('application/vnd.apple.mpegurl')) {
      video.src = src;
      goPlay();
    } else {
      withHls(function (Hls) {
        if (!Hls || !Hls.isSupported) return;
        var hls = new Hls({ enableWorker: true, lowLatencyMode: true });
        box._macHls = hls;
        hls.loadSource(src);
        hls.attachMedia(video);
        hls.on(Hls.Events.MANIFEST_PARSED, goPlay);
      });
    }
    pollStatus(box);
  }

  window.SSAMacClubCam = { start: start, playUrl: PLAY, statusUrl: STATUS };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', start);
  } else {
    start();
  }
})();
