/**
 * Club-page venue weather + camera.
 * Live feeds come from js/live-cam-sources.js (how / where / why).
 * HYC uses source hyc-club as a permanent club-page card, not the MM reel.
 * The same source id can be an MM event-card video via SSALiveCam.mmVideo.
 * Super Admin show/hide decides if the public sees a live pass-through.
 * HMYC is a JPEG card only (hmyccam1.nwsza.net/latest.jpg). Never the ZVYC reel.
 */
(function () {
  'use strict';
  if (window.__SSA_CLUB_LIVE_MEDIA__) return;
  window.__SSA_CLUB_LIVE_MEDIA__ = true;

  var HOST_ID = 'club-live-media';
  var WX_ID = 'ssa-regatta-slot-card';
  var MM_ID = 'mmLiptonReels';
  var CSS_ID = 'club-live-media-css';
  var JS_VER = 'macwx1';
  var HYC_CAM_ID = 'hyc-club-cam';
  var HMYC_CAM_ID = 'hmyc-club-cam';
  var TSC_CAM_ID = 'tsc-club-cam';
  var ZVYC_CAM_ID = 'zvyc-club-cam';
  var MAC_CAM_ID = 'mac-club-cam';
  var HYC_LIVE_CAM = 'hyc-club';
  var ZVYC_HLS_PLAY = '/api/regatta/2026-09-13-zvyc-cape-classic/zvyc-live-cam';
  var ZVYC_HLS_STATUS = '/api/regatta/2026-09-13-zvyc-cape-classic/zvyc-live-cam-status';
  var TSC_HLS_PLAY = '/api/regatta/2026-11-28-tsc-cape-classic/tsc-live-cam';
  var TSC_HLS_STATUS = '/api/regatta/2026-11-28-tsc-cape-classic/tsc-live-cam-status';
  var MAC_HLS_PLAY = '/api/club-cam/mac/live';
  var MAC_HLS_STATUS = '/api/club-cam/mac';

  var AGRO_CAM = 'https://hmyccam1.nwsza.net/latest.jpg';
  var AGRO_PAGE = 'https://agromet.ukzn.ac.za/midmar/index.html#canvas_container';

  var CLUBS = {
    mac: {
      code: 'MAC',
      weatherClub: 'MAC',
      weatherStation: 'w2s-mac-3',
      weatherRole: 'venue',
      cam: 'hls',
      hlsPlay: MAC_HLS_PLAY,
      camStatusApi: MAC_HLS_STATUS,
      camHref: 'https://wind2speed.africa/widgetPage/3',
      camLabel: 'MAC club cam',
      weatherHref: 'https://wind2speed.africa/widgetPage/3',
    },
    tsc: {
      code: 'TSC', weatherClub: 'TSC', weatherRole: 'venue', weatherStation: 'w2s-theewater',
      camLabel: 'Theewater Sports Club live camera',
      cam: 'hls',
      hlsPlay: TSC_HLS_PLAY,
      camStatusApi: TSC_HLS_STATUS,
    },
    zvyc: {
      code: 'ZVYC',
      weatherClub: 'ZVYC',
      weatherRole: 'venue',
      cam: 'hls',
      hlsPlay: ZVYC_HLS_PLAY,
      camStatusApi: ZVYC_HLS_STATUS,
      camHref: 'https://zvyc.co.za/',
      camLabel: 'ZVYC club cam',
      logo: '/artwork/Club Logo/ZVYC.png',
      logoHref: 'https://zvyc.co.za/',
      logoAlt: 'ZVYC',
    },
    hyc: {
      code: 'HYC',
      weatherClub: 'HYC',
      weatherStation: 'pws-iovers2',
      weatherRole: 'venue',
      cam: 'live',
      livePass: true,
      liveCam: HYC_LIVE_CAM,
      stream: 'https://sailingsa.co.za:8443/api/ws?src=hyc',
      camHref: 'https://www.hyc.co.za/',
      camLabel: 'HYC club cam',
      camStatusApi: '/api/club-cam/hyc',
      logo: '/artwork/Club Logo/HYC.png',
      logoHref: 'https://www.hyc.co.za/',
      logoAlt: 'HYC',
      weatherHref: 'https://www.wunderground.com/dashboard/pws/IOVERS2',
    },
    hmyc: {
      code: 'HMYC',
      weatherClub: 'HMYC',
      weatherStation: 'agromet-midmar',
      weatherRole: 'venue',
      cam: 'still',
      still: AGRO_CAM,
      stillIntervalMs: 60000,
      camHref: AGRO_PAGE,
      camLabel: 'HMYC club cam',
      camStatusApi: '/api/club-cam/hmyc',
      logo: '/artwork/Club Logo/HMYC.png',
      logoHref: AGRO_PAGE,
      logoAlt: 'HMYC',
      weatherHref: AGRO_PAGE,
    },
  };

  function clubSlug() {
    var path = String((window.location && window.location.pathname) || '')
      .replace(/\/+$/, '')
      .toLowerCase();
    var m = path.match(/^\/club\/([^/]+)$/);
    var venue = document.querySelector('[data-venue-club]');
    return m ? decodeURIComponent(m[1]) : (venue ? venue.dataset.venueClub : '');
  }

  function cfg() {
    return CLUBS[clubSlug()] || null;
  }

  function injectCss() {
    if (document.getElementById(CSS_ID)) return;
    var s = document.createElement('style');
    s.id = CSS_ID;
    s.textContent =
      '.club-page{max-width:1100px;margin:0 auto;padding:1.25rem 1rem 2rem;box-sizing:border-box;}' +
      ':is(.club-page,.regatta-page) .club-live-media{width:100%;box-sizing:border-box;display:flex;flex-direction:column;gap:0;padding:0;border:0;background:transparent;box-shadow:none;}' +
      ':is(.club-page,.regatta-page) .club-live-media .ssa-regatta-slot-card{order:0!important;margin-top:0;width:100%;max-width:100%;padding:0!important;}' +
      ':is(.club-page,.regatta-page) .club-live-media .mm-lipton-reels,' +
      ':is(.club-page,.regatta-page) .club-live-media .club-hyc-cam,' +
      ':is(.club-page,.regatta-page) .club-live-media .club-hmyc-cam,' +
      ':is(.club-page,.regatta-page) .club-live-media .club-tsc-cam,' +
      ':is(.club-page,.regatta-page) .club-live-media .club-zvyc-cam,' +
      ':is(.club-page,.regatta-page) .club-live-media .club-mac-cam,' +
      ':is(.club-page,.regatta-page) .club-live-media .club-live-cam{order:1!important;margin-top:10px;width:100%;}' +
      '.club-page .club-story-inner > .club-live-media{max-width:100%;}' +
      '.mm-lipton-reels[data-mm-snapshot] .mm-lipton-reels-brand{display:none!important}' +
      '.mm-lipton-reels[data-mm-snapshot] .mm-lipton-reels-clip-chrome{display:none!important}' +
      '.mm-lipton-reels[data-mm-live-pass] .mm-lipton-reels-brand{display:none!important}' +
      '.mm-lipton-reels[data-mm-live-pass] .mm-lipton-reels-clip-chrome{display:none!important}' +
      '.mm-lipton-reels[data-mm-live-pass] .mm-lipton-reels-play{display:none!important}' +
      '.club-live-media .club-cam-sa-toggle{display:none;margin:8px 0 0;min-height:44px;min-width:44px;padding:10px 14px;border:1.5px solid #1a2750;border-radius:8px;background:#fff;color:#1a2750;font:700 14px/1.2 Arial,Helvetica,sans-serif;cursor:pointer;}' +
      '.club-live-media.club-live-media--sa .club-cam-sa-toggle{display:inline-flex;align-items:center;justify-content:center;}' +
      '.club-page .club-live-media.club-live-media--cam-off:not(.club-live-media--sa) .mm-lipton-reels,' +
      '.club-live-media.club-live-media--cam-off:not(.club-live-media--sa) .club-hyc-cam,' +
      '.club-live-media.club-live-media--cam-off:not(.club-live-media--sa) .club-live-cam{display:none!important}' +
      '.club-hyc-cam,.club-live-cam{width:100%;max-width:100%;margin-top:10px;padding:0;overflow:hidden}' +
      '.club-hyc-cam .cam-cell,.club-live-cam .cam-cell,.club-hyc-cam-cell,.club-live-cam-cell{position:relative;aspect-ratio:16/9;width:100%;background:#000;overflow:hidden}' +
      '.club-hyc-cam .cam-cell video-stream,.club-live-cam .cam-cell video-stream,.club-hyc-cam-cell video-stream,.club-live-cam-cell video-stream{width:100%;height:100%;display:block}' +
      '.club-hyc-cam video-stream .mode,.club-live-cam video-stream .mode,.club-hyc-cam-cell video-stream .mode,.club-live-cam-cell video-stream .mode{display:none!important}' +
      '.club-hyc-cam .cam-cell video,.club-live-cam .cam-cell video,.club-hyc-cam-cell video,.club-live-cam-cell video{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;background:#000}' +
      '.club-hyc-cam .club-cam-sa-toggle,.club-live-cam .club-cam-sa-toggle{width:100%;box-sizing:border-box;margin:8px 0 0}' +
      '.club-hyc-cam .cam-cap,.club-live-cam .cam-cap{position:absolute;left:8px;top:8px;z-index:2;color:#fff;font:700 12px Arial,Helvetica,sans-serif;text-shadow:0 1px 2px #000}' +
      '.club-hmyc-cam .cam-shot{position:relative;aspect-ratio:16/9;width:100%;background:#000;overflow:hidden}' +
      '.club-hmyc-cam .cam-shot img{display:block;width:100%;height:118%;margin-top:-10%;object-fit:cover;object-position:center bottom;background:#000}' +
      '.club-hmyc-cam[hidden]{display:none!important}' +
      '.club-tsc-cam .cam-shot,.club-tsc-cam .cam-cell{position:relative;aspect-ratio:16/9;width:100%;background:#000;overflow:hidden}' +
      '.club-tsc-cam video{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;background:#000}' +
      '.club-tsc-cam[hidden]{display:none!important}' +
      '.club-zvyc-cam .cam-shot,.club-zvyc-cam .cam-cell{position:relative;aspect-ratio:16/9;width:100%;background:#000;overflow:hidden}' +
      '.club-zvyc-cam video{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;background:#000}' +
      '.club-mac-cam .cam-shot,.club-mac-cam .cam-cell{position:relative;aspect-ratio:16/9;width:100%;background:#000;overflow:hidden}' +
      '.club-mac-cam video{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;background:#000}' +
      '/* HMYC_CAM_VALID_HIDE_v1 */';
    document.head.appendChild(s);
  }

  function ensureCssLink() {
    var href = '/css/mm-lipton-reels.css?v=' + JS_VER;
    if (document.querySelector('link[href*="mm-lipton-reels.css"]')) return;
    var l = document.createElement('link');
    l.rel = 'stylesheet';
    l.href = href;
    document.head.appendChild(l);
  }

  function mmInnerHtml(club) {
    var brand = club.still || club.livePass
      ? ''
      : '<a class="mm-lipton-reels-brand" href="' +
        club.logoHref +
        '" target="_blank" rel="noopener noreferrer">' +
        '<img src="' +
        club.logo +
        '" alt="' +
        club.logoAlt +
        '" width="320" height="213" loading="lazy" decoding="async">' +
        '</a>';
    return (
      '<div class="mm-lipton-reels-compact">' +
      brand +
      '<div class="mm-lipton-reels-rail-wrap">' +
      '<button type="button" class="mm-lipton-reels-rail-btn mm-lipton-reels-rail-btn--prev" data-mm-rail-prev aria-label="Previous clips" hidden>‹</button>' +
      '<div class="mm-lipton-reels-rail" data-mm-compact></div>' +
      '<button type="button" class="mm-lipton-reels-rail-btn mm-lipton-reels-rail-btn--next" data-mm-rail-next aria-label="Next clips" hidden>›</button>' +
      '</div></div>'
    );
  }

  function liveCamSource(club) {
    var id = (club && club.liveCam) || '';
    if (window.SSALiveCam) {
      if (id && window.SSALiveCam.get(id)) return window.SSALiveCam.get(id);
      if (club && club.code) return window.SSALiveCam.forClub(String(club.code).toLowerCase());
    }
    return null;
  }

  function livePassVideo(club) {
    if (!club.livePass) return [];
    var src = liveCamSource(club);
    if (src && window.SSALiveCam && typeof window.SSALiveCam.mmVideo === 'function') {
      var video = window.SSALiveCam.mmVideo(src.id);
      if (video) return [video];
    }
    return [
      {
        id: String(club.code || 'club').toLowerCase() + '-club-cam',
        kind: 'webcam',
        live_pass: true,
        live_cam: club.liveCam || HYC_LIVE_CAM,
        title: club.camLabel || 'Club cam',
        stream_url: club.stream || 'https://sailingsa.co.za:8443/api/ws?src=hyc',
        stream_kind: 'webrtc',
        url: club.camHref || '',
        status_api: club.camStatusApi || '',
        aspect: '16 / 9',
        width: 16,
        height: 9,
      },
    ];
  }

  function snapshotVideo(club) {
    if (club.livePass) return livePassVideo(club);
    if (!club.still) return [];
    return [
      {
        id: String(club.code || 'club').toLowerCase() + '-club-cam',
        kind: 'webcam',
        snapshot: true,
        live_still: !!club.liveStill,
        title: club.camLabel || 'Club cam',
        thumb: club.still,
        live_snap: club.still,
        url: club.camHref || '',
        status_api: club.camStatusApi || '',
        aspect: '16 / 9',
        width: 16,
        height: 9,
      },
    ];
  }

  function makeWx(club) {
    var wx = document.getElementById(WX_ID);
    if (!wx) {
      wx = document.createElement('section');
      wx.id = WX_ID;
      wx.className = 'card ssa-wx-card ssa-regatta-slot-card';
    }
    wx.setAttribute('data-weather-club', club.weatherClub);
    wx.setAttribute('data-weather-role', club.weatherRole || 'venue');
    if (club.weatherStation) wx.setAttribute('data-weather-station', club.weatherStation);
    wx.setAttribute('aria-label', club.code + ' venue wind');
    return wx;
  }

  function camEl() {
    return (
      document.getElementById(HYC_CAM_ID) ||
      document.getElementById(HMYC_CAM_ID) ||
      document.getElementById(TSC_CAM_ID) ||
      document.getElementById(ZVYC_CAM_ID) ||
      document.getElementById(MAC_CAM_ID) ||
      document.getElementById(MM_ID)
    );
  }

  function makeZvycCam(club) {
    var el = document.getElementById(ZVYC_CAM_ID);
    if (!el) {
      el = document.createElement('section');
      el.id = ZVYC_CAM_ID;
    }
    el.className = 'card club-live-cam club-zvyc-cam';
    el.setAttribute('data-zvyc-club-cam', '');
    el.setAttribute('aria-label', (club && club.camLabel) || 'ZVYC club cam');
    el.setAttribute('data-mm-cam-status', (club && club.camStatusApi) || ZVYC_HLS_STATUS);
    if (!el.querySelector('.cam-shot, .cam-cell')) {
      el.innerHTML =
        '<div class="cam-shot cam-cell" data-cam="zvyc">' +
        '<span class="cam-cap">ZVYC</span>' +
        '<video muted playsinline poster="/assets/adverts/mm-cape-classic/zvyc-live-cam.jpg"></video>' +
        '</div>';
    }
    return el;
  }

  function makeHmycCam(club) {
    var el = document.getElementById(HMYC_CAM_ID);
    if (!el) {
      el = document.createElement('section');
      el.id = HMYC_CAM_ID;
    }
    el.className = 'card club-live-cam club-hmyc-cam';
    el.setAttribute('aria-label', (club && club.camLabel) || 'HMYC club cam');
    if (club.camStatusApi) el.setAttribute('data-mm-cam-status', club.camStatusApi);
    el.setAttribute('hidden', '');
    if (!el.querySelector('img')) {
      el.innerHTML = '<div class="cam-shot"><img alt="HMYC club cam" width="1600" height="900" decoding="async"></div>';
    }
    var image = el.querySelector('img');
    image.alt = club.camLabel;
    return el;
  }

  function makeMacCam(club) {
    var el = document.getElementById(MAC_CAM_ID);
    if (!el) {
      el = document.createElement('section');
      el.id = MAC_CAM_ID;
    }
    el.className = 'card club-live-cam club-mac-cam';
    el.setAttribute('data-mac-club-cam', '');
    el.setAttribute('aria-label', (club && club.camLabel) || 'MAC club cam');
    el.setAttribute('data-mm-cam-status', (club && club.camStatusApi) || MAC_HLS_STATUS);
    el.removeAttribute('hidden');
    if (!el.querySelector('.cam-shot, .cam-cell')) {
      el.innerHTML =
        '<div class="cam-shot cam-cell" data-cam="mac">' +
        '<span class="cam-cap">MAC</span>' +
        '<video muted playsinline></video>' +
        '</div>';
    }
    return el;
  }

  function makeTscCam(club) {
    var el = document.getElementById(TSC_CAM_ID);
    if (!el) {
      el = document.createElement('section');
      el.id = TSC_CAM_ID;
    }
    el.className = 'card club-live-cam club-tsc-cam';
    el.setAttribute('data-tsc-club-cam', '');
    el.setAttribute('aria-label', (club && club.camLabel) || 'TSC live camera');
    el.setAttribute('data-mm-cam-status', (club && club.camStatusApi) || TSC_HLS_STATUS);
    el.removeAttribute('hidden');
    if (!el.querySelector('.cam-shot, .cam-cell')) {
      el.innerHTML =
        '<div class="cam-shot cam-cell" data-cam="tsc">' +
        '<span class="cam-cap">TSC</span>' +
        '<video muted playsinline></video>' +
        '</div>';
    }
    return el;
  }

  function stillCamId() {
    var club = cfg();
    if (club && club.code === 'TSC') return TSC_CAM_ID;
    return HMYC_CAM_ID;
  }

  function setHmycCamVisible(ok) {
    var el = document.getElementById(stillCamId());
    if (!el) return;
    if (ok) el.removeAttribute('hidden');
    else el.setAttribute('hidden', '');
  }

  function paintHmycStill() {
    var img = document.querySelector('#' + stillCamId() + ' img');
    if (!img) return;
    img.onload = function () {
      setHmycCamVisible(img.naturalWidth >= 32 && img.naturalHeight >= 16);
    };
    img.onerror = function () {
      setHmycCamVisible(false);
    };
    var url = new URL(cfg().still);
    url.searchParams.set('t', Date.now());
    img.src = url.href;
  }

  function checkHmycStill() {
    if (!cfg().camStatusApi) return paintHmycStill();
    return fetch(cfg().camStatusApi + '?_=' + Date.now(), {
      cache: 'no-store',
      credentials: 'same-origin',
    })
      .then(function (r) {
        return r && r.ok ? r.json() : null;
      })
      .then(function (data) {
        if (data && data.valid === true) paintHmycStill();
        else setHmycCamVisible(false);
      })
      .catch(function () {
        setHmycCamVisible(false);
      });
  }

  function startHmycStill() {
    setHmycCamVisible(false);
    checkHmycStill();
    if (window.__SSA_HMYC_STILL_TIMER__) return;
    window.__SSA_HMYC_STILL_TIMER__ = window.setInterval(function () {
      if (!document.hidden) checkHmycStill();
    }, (cfg() && cfg().stillIntervalMs) || 60000);
  }

  function makeHycCam(club) {
    var src = liveCamSource(club);
    var camId = (src && src.clubCardId) || HYC_CAM_ID;
    var streamName = (src && src.src) || 'hyc';
    var liveId = (src && src.id) || club.liveCam || HYC_LIVE_CAM;
    var el = document.getElementById(camId) || document.getElementById(HYC_CAM_ID);
    if (!el) {
      el = document.createElement('section');
      el.id = camId;
      el.className = 'card club-live-cam club-hyc-cam';
    }
    el.id = camId;
    el.classList.add('card', 'club-live-cam', 'club-hyc-cam');
    el.setAttribute('aria-label', (src && src.label) || club.camLabel || 'HYC club cam');
    el.setAttribute('data-live-cam', liveId);
    el.setAttribute('data-mm-cam-status', (src && src.statusApi) || club.camStatusApi || '/api/club-cam/hyc');
    if (!el.querySelector('.cam-cell, [data-cam]')) {
      el.innerHTML =
        '<div class="cam-cell" data-cam="hyc"><span class="cam-cap">HYC</span></div>' +
        '<button type="button" class="club-cam-sa-toggle" data-club-cam-sa hidden>' +
        'Hide live cam from public</button>';
    }
    return el;
  }

  function startHycGo2rtc() {
    var box = document.getElementById(HYC_CAM_ID);
    if (!box) return;
    if (window.SSALiveCam && typeof window.SSALiveCam.start === 'function') {
      window.SSALiveCam.start(box);
      return;
    }
    var CAM = 'https://sailingsa.co.za:8443/';
    import(CAM + 'video-stream.js')
      .then(function () {
        box.querySelectorAll('.cam-cell, [data-cam]').forEach(function (cell) {
          if (cell.querySelector('video-stream')) return;
          var name = cell.getAttribute('data-cam') || 'hyc';
          var el = document.createElement('video-stream');
          el.mode = 'webrtc,mse';
          el.background = false;
          el.src = new URL('api/ws?src=' + name, CAM);
          cell.appendChild(el);
          var v0 = el.video || el.querySelector('video');
          if (v0) {
            v0.controls = false;
            v0.removeAttribute('controls');
          }
        });
      })
      .catch(function () {});
  }

  function makeMmCam(club) {
    var mm = document.getElementById(MM_ID);
    if (!mm) {
      mm = document.createElement('section');
      mm.id = MM_ID;
      mm.className = 'card mm-lipton-reels mm-lipton-reels--compact';
    }
    if (club.regattaId) mm.setAttribute('data-regatta-id', club.regattaId);
    else mm.removeAttribute('data-regatta-id');
    if (club.regattaId) mm.setAttribute('data-mm-poll', '1');
    else mm.removeAttribute('data-mm-poll');
    mm.setAttribute('data-mm-club-page', '1');
    if (club.livePass) {
      mm.removeAttribute('data-mm-club-logo');
      mm.removeAttribute('data-mm-club-href');
      mm.removeAttribute('data-mm-club-alt');
      mm.removeAttribute('data-mm-brand-soon');
      mm.removeAttribute('data-mm-brand-live');
      mm.removeAttribute('data-mm-snapshot');
      mm.removeAttribute('data-mm-live-still');
      mm.setAttribute('data-mm-live-pass', '1');
      mm.setAttribute('data-mm-cam-status', club.camStatusApi || '/api/club-cam/hyc');
    } else if (club.still) {
      mm.removeAttribute('data-mm-club-logo');
      mm.removeAttribute('data-mm-club-href');
      mm.removeAttribute('data-mm-club-alt');
      mm.removeAttribute('data-mm-brand-soon');
      mm.removeAttribute('data-mm-brand-live');
      mm.setAttribute('data-mm-snapshot', '1');
      mm.removeAttribute('data-mm-live-still');
      mm.removeAttribute('data-mm-live-pass');
      mm.setAttribute('data-mm-cam-status', club.camStatusApi || '/api/club-cam/hmyc');
    } else {
      mm.setAttribute('data-mm-club-logo', club.logo);
      mm.setAttribute('data-mm-club-href', club.logoHref);
      mm.setAttribute('data-mm-club-alt', club.logoAlt);
      mm.setAttribute('data-mm-brand-soon', club.logo);
      mm.setAttribute('data-mm-brand-live', club.logo);
      mm.removeAttribute('data-mm-snapshot');
      mm.removeAttribute('data-mm-live-pass');
      mm.removeAttribute('data-mm-cam-status');
    }
    mm.setAttribute(
      'data-mm-initial',
      JSON.stringify({
        enabled: true,
        feed_source: 'club',
        videos: snapshotVideo(club),
      })
    );
    mm.innerHTML = mmInnerHtml(club);
    return mm;
  }

  function fillHost(host, club) {
    if (host.getAttribute('data-club-live-ready') === '1') {
      return orderCards(host);
    }
    var eventWx = !!document.getElementById(WX_ID);
    if (!eventWx) host.appendChild(makeWx(club));
    else makeWx(club);
    if (club.livePass) {
      if (!document.getElementById(HYC_CAM_ID)) host.appendChild(makeHycCam(club));
    } else if (club.code === 'MAC' && club.hlsPlay) {
      if (!document.getElementById(MAC_CAM_ID)) host.appendChild(makeMacCam(club));
    } else if (club.code === 'TSC' && club.hlsPlay) {
      if (!document.getElementById(TSC_CAM_ID)) host.appendChild(makeTscCam(club));
    } else if (club.still) {
      if (!document.getElementById(HMYC_CAM_ID)) host.appendChild(makeHmycCam(club));
    } else if (club.hlsPlay) {
      if (!document.getElementById(ZVYC_CAM_ID)) host.appendChild(makeZvycCam(club));
    } else if (!eventWx) {
      host.appendChild(makeMmCam(club));
    }
    host.setAttribute('data-club-live-ready', '1');
    mountSaCamToggle(host, club);
    if (club.livePass) startHycGo2rtc();
    if (club.still) startHmycStill();
    if (club.code === 'MAC' && club.hlsPlay && window.SSAMacClubCam && typeof window.SSAMacClubCam.start === 'function') {
      window.SSAMacClubCam.start();
    } else if (club.code === 'TSC' && club.hlsPlay && window.SSATscClubCam && typeof window.SSATscClubCam.start === 'function') {
      window.SSATscClubCam.start();
    } else if (club.hlsPlay && window.SSAZvycClubCam && typeof window.SSAZvycClubCam.start === 'function') {
      window.SSAZvycClubCam.start();
    }
    return orderCards(host);
  }

  function orderCards(host) {
    if (host && host.querySelector('#midmar-mm-row, .midmar-mm-row')) return host;
    var wx = document.getElementById(WX_ID);
    var cam = camEl();
    if (host && wx && cam && wx.parentNode === host && cam.parentNode === host && wx.nextSibling !== cam) {
      host.insertBefore(wx, cam);
    }
    return host;
  }

  function placeHost(club) {
    var existing = document.getElementById(HOST_ID) || document.getElementById('club-zvyc-live-media') || document.querySelector('.regatta-page .midmar-live-media[data-venue-club]');
    if (existing) {
      if (!existing.id) existing.id = HOST_ID;
      return fillHost(existing, club);
    }

    var host = document.createElement('div');
    host.id = HOST_ID;
    host.className = 'club-live-media';
    host.setAttribute('aria-label', 'Venue weather and club camera');

    var ident = document.querySelector('.club-story-identity');
    if (ident && ident.parentNode) {
      ident.parentNode.insertBefore(host, ident.nextSibling);
      return fillHost(host, club);
    }

    var about = document.querySelector('.club-story-about');
    var aboutPanel = about && (about.closest('.club-story-panel') || about);
    if (aboutPanel && aboutPanel.parentNode) {
      aboutPanel.parentNode.insertBefore(host, aboutPanel);
      return fillHost(host, club);
    }

    var inner = document.querySelector('.club-story-inner');
    if (inner) {
      var firstBlock = inner.querySelector('.club-story-block');
      if (firstBlock) {
        inner.insertBefore(host, firstBlock);
        return fillHost(host, club);
      }
      inner.appendChild(host);
      return fillHost(host, club);
    }

    var header = document.querySelector('.club-page .header, .club-page-header, .club-story-header');
    if (header && header.parentNode) {
      header.parentNode.insertBefore(host, header.nextSibling);
      return fillHost(host, club);
    }

    var page = document.querySelector('.club-page');
    if (page) {
      page.insertBefore(host, page.firstChild);
      return fillHost(host, club);
    }
    return null;
  }

  function saToggleHtml() {
    return (
      '<button type="button" class="club-cam-sa-toggle" data-club-cam-sa hidden>' +
      'Hide live cam from public</button>'
    );
  }

  function paintSaToggle(btn, visible) {
    if (!btn) return;
    btn.hidden = false;
    btn.textContent = visible ? 'Hide live cam from public' : 'Show live cam to public';
    btn.setAttribute('aria-pressed', visible ? 'true' : 'false');
  }

  function isSaSession(session) {
    if (typeof window.sailingSessionIsSuperAdmin === 'function') {
      return !!window.sailingSessionIsSuperAdmin(session);
    }
    if (!session || session.valid !== true) return false;
    if (session.is_super_admin === true) return true;
    var r = session.role;
    if ((r == null || r === '') && session.user) r = session.user.role;
    var n = String(r || '')
      .trim()
      .toLowerCase()
      .replace(/[\s\-]+/g, '_');
    return n === 'super_admin' || n === 'superadmin';
  }

  function applyCamPublic(host, data, sa) {
    if (!host) return;
    var visible = !(data && data.visible === false);
    var can = !!(sa || (data && data.can_toggle));
    host.classList.toggle('club-live-media--sa', can);
    host.classList.toggle('club-live-media--cam-off', !visible);
    var cam = camEl();
    if (cam) {
      if (!visible && !can) {
        cam.setAttribute('hidden', '');
        cam.querySelectorAll('video-stream').forEach(function (el) {
          el.remove();
        });
        var cell = cam.querySelector('[data-cam]');
        if (cell) cell.removeAttribute('data-hyc-loading');
      } else {
        cam.removeAttribute('hidden');
        if (document.getElementById(HYC_CAM_ID)) startHycGo2rtc();
      }
    }
    var btn = host.querySelector('[data-club-cam-sa]');
    if (can) paintSaToggle(btn, visible);
    else if (btn) btn.hidden = true;
    if (typeof window.dispatchEvent === 'function') window.dispatchEvent(new Event('resize'));
  }

  function fetchCamStatus(club) {
    var src = liveCamSource(club);
    var api = (src && src.statusApi) || (club && club.camStatusApi) || '/api/club-cam/hyc';
    return fetch(api + (api.indexOf('?') >= 0 ? '&' : '?') + '_=' + Date.now(), {
      credentials: 'include',
      cache: 'no-store',
    }).then(function (r) {
      return r && r.ok ? r.json() : null;
    });
  }

  function mountSaCamToggle(host, club) {
    if (!host || !club || !club.livePass) return;
    var btn = host.querySelector('[data-club-cam-sa]');
    if (!btn) {
      host.insertAdjacentHTML('beforeend', saToggleHtml());
      btn = host.querySelector('[data-club-cam-sa]');
    }
    if (!btn || btn.getAttribute('data-wired') === '1') return;
    btn.setAttribute('data-wired', '1');

    function refresh() {
      return Promise.all([
        fetchCamStatus(club),
        fetch('/auth/session?path=' + encodeURIComponent((window.location && window.location.pathname) || '/'), {
          credentials: 'include',
          cache: 'no-store',
        })
          .then(function (r) {
            return r && r.ok ? r.json() : null;
          })
          .catch(function () {
            return null;
          }),
      ]).then(function (pair) {
        var data = pair[0];
        var sa = !!(data && data.can_toggle) || isSaSession(pair[1]);
        applyCamPublic(host, data, sa);
        return data;
      });
    }

    btn.addEventListener('click', function () {
      var next = btn.getAttribute('aria-pressed') !== 'true';
      var src = liveCamSource(club);
      var patch = (src && src.saPatch) || '/api/super-admin/club-cam/hyc';
      btn.disabled = true;
      fetch(patch, {
        method: 'PATCH',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ visible: next }),
      })
        .then(function (r) {
          return r && r.ok ? r.json() : null;
        })
        .then(function (out) {
          applyCamPublic(host, out, true);
        })
        .finally(function () {
          btn.disabled = false;
        });
    });
    refresh().catch(function () {});
    window.setInterval(function () {
      refresh().catch(function () {});
    }, 20000);
  }

  function loadScript(src) {
    return new Promise(function (resolve) {
      var base = src.split('?')[0];
      if (base.indexOf('live-cam-sources.js') >= 0 && window.SSALiveCam) {
        resolve();
        return;
      }
      var found = document.querySelector('script[src*="' + base + '"]');
      if (found) {
        if (
          found.getAttribute('data-loaded') === '1' ||
          found.readyState === 'complete' ||
          found.readyState === 'loaded' ||
          document.readyState !== 'loading'
        ) {
          resolve();
          return;
        }
        found.addEventListener('load', function () {
          resolve();
        });
        found.addEventListener('error', function () {
          resolve();
        });
        return;
      }
      var s = document.createElement('script');
      s.src = src;
      s.async = false;
      s.onload = function () {
        s.setAttribute('data-loaded', '1');
        resolve();
      };
      s.onerror = function () {
        resolve();
      };
      document.head.appendChild(s);
    });
  }

  function boot() {
    var club = cfg();
    if (!club) return;
    injectCss();
    if (!club.livePass && !club.still && !club.hlsPlay) ensureCssLink();
    if (!placeHost(club)) return;
    loadScript('/js/regatta-slot-card.js?v=' + JS_VER)
      .then(function () {
        if (club.livePass) {
          if (window.SSALiveCam) startHycGo2rtc();
          else {
            return loadScript('/js/live-cam-sources.js?v=' + JS_VER).then(function () {
              startHycGo2rtc();
            });
          }
          return;
        }
        if (club.still) {
          startHmycStill();
          return;
        }
        if (club.hlsPlay) {
          var camJs =
            club.code === 'MAC'
              ? '/js/mac-club-cam.js?v=' + JS_VER
              : club.code === 'TSC'
              ? '/js/tsc-club-cam.js?v=' + JS_VER
              : '/js/zvyc-club-cam.js?v=' + JS_VER;
          return loadScript(camJs).then(function () {
            if (club.code === 'MAC') {
              if (window.SSAMacClubCam && typeof window.SSAMacClubCam.start === 'function') {
                window.SSAMacClubCam.start();
              }
              return;
            }
            if (club.code === 'TSC') {
              if (window.SSATscClubCam && typeof window.SSATscClubCam.start === 'function') {
                window.SSATscClubCam.start();
              }
              return;
            }
            if (window.SSAZvycClubCam && typeof window.SSAZvycClubCam.start === 'function') {
              window.SSAZvycClubCam.start();
            }
          });
        }
        return loadScript('/js/mm-lipton-reels-card.js?v=' + JS_VER);
      })
      .catch(function () {});
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
