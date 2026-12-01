(function () {
  var MOUNT_ID = 'hubMp4Mount';
  var MANIFEST = '/static/video/loader-manifest.json';
  /** JSON array of paths left to play this cycle (each manifest clip once before repeat). */
  var LS_PENDING = 'sailingsa_hub_mp4_pending';
  var FALLBACK = '/static/video/sailing-loop-1.mp4';

  function settings(j) {
    var min = 2000;
    var max = 8000;
    var phMin = 1500;
    var phMax = 2000;
    var ftMin = 1000;
    var ftMax = 2000;
    var videos = [{ path: FALLBACK }];
    if (j && typeof j === 'object') {
      if (j.loader_min_time_ms != null) min = +j.loader_min_time_ms;
      if (j.loader_max_time_ms != null) max = +j.loader_max_time_ms;
      if (j.after_first_card_hold_ms_min != null) phMin = +j.after_first_card_hold_ms_min;
      if (j.after_first_card_hold_ms_max != null) phMax = +j.after_first_card_hold_ms_max;
      if (j.post_hold_fade_ms_min != null) ftMin = +j.post_hold_fade_ms_min;
      if (j.post_hold_fade_ms_max != null) ftMax = +j.post_hold_fade_ms_max;
      if (Array.isArray(j.videos) && j.videos.length) videos = j.videos;
    }
    if (max < min) max = min;
    if (phMax < phMin) phMax = phMin;
    if (ftMax < ftMin) ftMax = ftMin;
    return {
      min_ms: min,
      max_ms: max,
      videos: videos,
      post_hold_min_ms: phMin,
      post_hold_max_ms: phMax,
      fade_tail_min_ms: ftMin,
      fade_tail_max_ms: ftMax
    };
  }

  function bnRootDone(section) {
    var root = section && section.querySelector('[data-bncard-root]');
    if (!root) return false;
    var emptyEl = root.querySelector('[data-bncard-empty]');
    var def = root.querySelector('[data-bncard-deferred]');
    return (emptyEl && emptyEl.hidden === false) || (def && def.hidden === false);
  }

  /** First hub column only (Breaking News): empty or deferred visible. */
  function breakingFirstCardReady() {
    var br = document.querySelector('[data-blank-bn-card][data-bn-slot="breaking"]');
    if (!br || br.hidden) return false;
    return bnRootDone(br);
  }

  function textTrim(el) {
    return el ? String(el.textContent || '').replace(/\s+/g, ' ').trim() : '';
  }

  /**
   * Top News column: empty state, or regatta title + host/detail line visible (no podium/media required).
   * Matches early `setLoading(false)` in breaking-news-card after name/host paint.
   */
  function topSlotMetaReady() {
    var top = document.querySelector('[data-blank-bn-card][data-bn-slot="top"]');
    if (!top) return true;
    if (top.hidden) return false;
    var root = top.querySelector('[data-bncard-root]');
    if (!root) return false;
    var emptyEl = root.querySelector('[data-bncard-empty]');
    if (emptyEl && emptyEl.hidden === false) return true;
    var titleEl = root.querySelector('[data-bncard-title-line]');
    var detailEl = root.querySelector('[data-bncard-detail-line]');
    if (!titleEl || !detailEl) return false;
    if (titleEl.hidden || detailEl.hidden) return false;
    var t = textTrim(titleEl);
    var d = textTrim(detailEl);
    return t.length > 0 && d.length >= 3;
  }

  function hubDismissReady() {
    return breakingFirstCardReady() && topSlotMetaReady();
  }

  function pathKey(p) {
    if (!p || typeof p !== 'string') return '';
    var q = p.indexOf('?');
    return q >= 0 ? p.slice(0, q) : p;
  }

  function randomIntInclusive(lo, hi) {
    if (hi <= lo) return lo;
    var span = hi - lo + 1;
    if (window.crypto && crypto.getRandomValues) {
      var u = new Uint32Array(1);
      crypto.getRandomValues(u);
      return lo + (u[0] % span);
    }
    return lo + Math.floor(Math.random() * span);
  }

  function shuffleInPlace(arr) {
    for (var i = arr.length - 1; i > 0; i--) {
      var j = randomIntInclusive(0, i);
      var t = arr[i];
      arr[i] = arr[j];
      arr[j] = t;
    }
    return arr;
  }

  function pickPath(videos) {
    var seen = {};
    var paths = [];
    (videos || []).forEach(function (v) {
      if (!v || !v.path) return;
      var k = pathKey(v.path);
      if (seen[k]) return;
      seen[k] = true;
      paths.push(k);
    });
    if (!paths.length) paths = [pathKey(FALLBACK)];

    var setM = {};
    paths.forEach(function (p) {
      setM[p] = true;
    });

    var pending = [];
    try {
      var raw = localStorage.getItem(LS_PENDING);
      if (raw) pending = JSON.parse(raw);
    } catch (e1) {
      pending = [];
    }

    var pendingOk =
      Array.isArray(pending) &&
      pending.length > 0 &&
      pending.every(function (p) {
        return typeof p === 'string' && setM[pathKey(p)];
      });

    if (!pendingOk) {
      pending = shuffleInPlace(paths.slice());
    }

    var chosen = pathKey(pending.shift());
    try {
      localStorage.setItem(LS_PENDING, JSON.stringify(pending));
    } catch (e2) {}

    return chosen;
  }

  function layoutMount(mount) {
    var hdr = document.querySelector('.admin-v10-second-header');
    if (!hdr) return function () {};
    function sync() {
      var r = hdr.getBoundingClientRect();
      /* Flush under header border box — do not add margin-bottom (would gap below the bar). */
      var topPx = r.bottom;
      mount.style.position = 'fixed';
      mount.style.left = '0';
      mount.style.right = '0';
      mount.style.top = topPx + 'px';
      mount.style.height = Math.max(120, window.innerHeight - topPx) + 'px';
    }
    sync();
    window.addEventListener('resize', sync);
    window.addEventListener('orientationchange', sync);
    return sync;
  }

  function teardown(mount, layer, syncFn) {
    layer.classList.add('hub-mp4-out');
    window.setTimeout(function () {
      window.removeEventListener('resize', syncFn);
      window.removeEventListener('orientationchange', syncFn);
      document.body.classList.remove('hub-mp4-lock');
      mount.classList.remove('hub-mp4-mount--prep');
      mount.innerHTML = '';
      mount.hidden = true;
      mount.style.top = '';
      mount.style.height = '';
      mount.style.left = '';
      mount.style.right = '';
      mount.style.position = '';
    }, 400);
  }

  function run(cfg) {
    var mount = document.getElementById(MOUNT_ID);
    if (!mount) {
      try {
        var app0 = document.getElementById('blankApp');
        if (app0) app0.classList.remove('blank-hub-cards-boot');
      } catch (eNoMount) { /* ignore */ }
      return;
    }

    var path = pickPath(cfg.videos);
    var syncFn = layoutMount(mount);
    document.body.classList.add('hub-mp4-lock');
    mount.hidden = false;
    mount.innerHTML = '';

    var layer = document.createElement('div');
    layer.className = 'hub-mp4-layer';
    var video = document.createElement('video');
    video.className = 'hub-mp4-video';
    video.muted = true;
    video.defaultMuted = true;
    video.loop = true;
    video.autoplay = true;
    video.setAttribute('autoplay', '');
    video.setAttribute('playsinline', '');
    video.setAttribute('webkit-playsinline', '');
    video.preload = 'auto';
    video.setAttribute('preload', 'auto');
    layer.appendChild(video);

    /* Top-right: seconds until hub overlay dismisses (1 s UI ticks; ring uses fractional time). */
    var RING_R = 30;
    var RING_C = 2 * Math.PI * RING_R;
    var cd = document.createElement('div');
    cd.className = 'hub-mp4-countdown';
    cd.setAttribute('role', 'timer');
    cd.setAttribute('aria-live', 'polite');
    cd.setAttribute('aria-atomic', 'true');
    cd.innerHTML =
      '<svg class="hub-mp4-countdown__ring" viewBox="0 0 72 72" aria-hidden="true">' +
      '<circle class="hub-mp4-countdown__track" cx="36" cy="36" r="' +
      RING_R +
      '" />' +
      '<circle class="hub-mp4-countdown__arc" cx="36" cy="36" r="' +
      RING_R +
      '" stroke-dasharray="' +
      RING_C +
      '" stroke-dashoffset="0" />' +
      '</svg>' +
      '<span class="hub-mp4-countdown__num" aria-hidden="true">—</span>' +
      '<span class="hub-mp4-countdown__sr"></span>';
    layer.appendChild(cd);
    var cdNum = cd.querySelector('.hub-mp4-countdown__num');
    var cdArc = cd.querySelector('.hub-mp4-countdown__arc');
    var cdSr = cd.querySelector('.hub-mp4-countdown__sr');

    mount.appendChild(layer);

    var canShowVideo = false;
    mount.classList.add('hub-mp4-mount--prep');
    video.style.opacity = '0';

    function revealHubCardsUnderLoader() {
      try {
        var app = document.getElementById('blankApp');
        if (app) app.classList.remove('blank-hub-cards-boot');
      } catch (eApp) { /* ignore */ }
    }

    function revealVideo() {
      if (canShowVideo) return;
      canShowVideo = true;
      mount.classList.remove('hub-mp4-mount--prep');
      video.style.opacity = '1';
      /* Do NOT reveal hub cards here — user must not see cards until after SA + real 2s countdown (see finish()). */
    }

    var q = path.indexOf('?') >= 0 ? '&' : '?';
    video.src = path + q + 't=' + Date.now();
    try {
      video.load();
    } catch (eL) {}
    function tryPlay() {
      video.play().catch(function () {});
    }
    tryPlay();
    video.addEventListener('loadeddata', tryPlay);
    video.addEventListener('canplay', tryPlay);
    video.addEventListener('canplaythrough', tryPlay);
    video.addEventListener('playing', revealVideo, { once: true });
    window.setTimeout(function () {
      if (!canShowVideo) revealVideo();
    }, 10000);
    video.onerror = function () {
      console.error('hub-mp4 failed:', video.src, video.error);
      revealVideo();
    };

    var t0 = Date.now();
    var timer = null;
    var obs = null;
    var finished = false;
    /** When first card is confirmed (maybeHide); overlay cannot finish before this + UI_COUNTDOWN_MS. */
    var firstReadyAt = null;
    var uiCountdownStartedAt = null;
    var UI_COUNTDOWN_MS = 2000;
    var countdownIv = null;

    function refreshCountdownUi() {
      if (finished || !cdNum || !cdArc || !cd) return;
      var now = Date.now();
      if (!hubDismissReady()) {
        cd.classList.add('hub-mp4-countdown--brand');
        cdNum.textContent = 'SA';
        if (cdSr) {
          cdSr.textContent =
            'Sailing South Africa. Waiting for the first hub card to load.';
        }
        return;
      }
      cd.classList.remove('hub-mp4-countdown--brand');
      cdArc.setAttribute('stroke-dasharray', String(RING_C));
      var anchor = uiCountdownStartedAt;
      var msLeft = anchor == null ? UI_COUNTDOWN_MS : Math.max(0, UI_COUNTDOWN_MS - (now - anchor));
      var progress = UI_COUNTDOWN_MS > 0 ? Math.min(1, Math.max(0, msLeft / UI_COUNTDOWN_MS)) : 0;
      var sec = Math.max(0, Math.ceil(msLeft / 1000));
      cdNum.textContent = String(sec);
      cdArc.setAttribute('stroke-dashoffset', String(RING_C * (1 - progress)));
      if (cdSr) {
        if (sec <= 0) {
          cdSr.textContent = 'Hub loading, finishing.';
        } else if (sec === 1) {
          cdSr.textContent = '1 second until the hub appears.';
        } else {
          cdSr.textContent = '2 seconds until the hub appears.';
        }
      }
    }

    function startCountdownTicks() {
      refreshCountdownUi();
      if (countdownIv) clearInterval(countdownIv);
      countdownIv = window.setInterval(refreshCountdownUi, 1000);
    }

    function updatePostHoldFade(now, dt) {
      if (!canShowVideo) {
        layer.style.transition = 'none';
        layer.style.opacity = '1';
        layer.style.pointerEvents = '';
        video.style.opacity = '0';
        return;
      }
      video.style.opacity = '1';
      /* Stay fully opaque until finish() — no fade during 2s countdown (would show hub through overlay). */
      layer.style.transition = 'none';
      layer.style.opacity = '1';
      layer.style.pointerEvents = '';
    }

    function maybeHide() {
      if (finished) return;
      var now = Date.now();
      var dt = now - t0;
      if (dt >= cfg.max_ms) return finish();
      if (!hubDismissReady()) {
        firstReadyAt = null;
        uiCountdownStartedAt = null;
        layer.style.opacity = '1';
        layer.style.pointerEvents = '';
        layer.style.transition = 'none';
        if (canShowVideo) video.style.opacity = '1';
        return;
      }
      if (firstReadyAt == null) {
        firstReadyAt = now;
        uiCountdownStartedAt = now;
      }
      updatePostHoldFade(now, dt);
      if (dt < cfg.min_ms) return;
      if (now - uiCountdownStartedAt < UI_COUNTDOWN_MS) return;
      finish();
    }

    function finish() {
      if (finished) return;
      finished = true;
      revealHubCardsUnderLoader();
      if (timer) clearInterval(timer);
      if (countdownIv) clearInterval(countdownIv);
      if (obs) try { obs.disconnect(); } catch (e) {}
      timer = null;
      countdownIv = null;
      obs = null;
      teardown(mount, layer, syncFn);
    }

    window.setTimeout(function hubMp4BootFallbackReveal() {
      try {
        var appF = document.getElementById('blankApp');
        if (appF && appF.classList.contains('blank-hub-cards-boot')) appF.classList.remove('blank-hub-cards-boot');
      } catch (eFb) { /* ignore */ }
    }, 16000);

    timer = setInterval(maybeHide, 80);
    startCountdownTicks();
    var app = document.getElementById('blankApp');
    if (app && window.MutationObserver) {
      obs = new MutationObserver(maybeHide);
      obs.observe(app, {
        subtree: true,
        childList: true,
        characterData: true,
        attributes: true,
        attributeFilter: ['hidden']
      });
    }
  }

  function start() {
    fetch(MANIFEST + '?t=' + Date.now(), { cache: 'no-store', credentials: 'same-origin' })
      .then(function (r) {
        return r.ok ? r.json() : {};
      })
      .catch(function () {
        return {};
      })
      .then(function (j) {
        run(settings(j));
      });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', start, { once: true });
  } else {
    start();
  }
})();
