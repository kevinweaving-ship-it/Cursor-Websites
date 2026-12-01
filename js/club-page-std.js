/**
 * All /club/{slug} pages: same chrome as the homepage.
 * - Main navy header (logo left, Sign In / Sign Up + menu right)
 * - Remove Back to Search
 * - No outer page card / body inset so inner cards can use full MP width
 * Does not change js/blank-landing-header.js.
 */
(function () {
  'use strict';
  if (window.__SSA_CLUB_PAGE_STD__) return;
  window.__SSA_CLUB_PAGE_STD__ = true;

  var CSS_ID = 'club-page-std-css';
  var JS_VER = 'clubstd2';

  function isClubUrl() {
    var path = String((window.location && window.location.pathname) || '')
      .replace(/\/+$/, '')
      .toLowerCase();
    return /^\/club\/[^/]+$/.test(path);
  }

  function injectCss() {
    if (document.getElementById(CSS_ID)) return;
    var s = document.createElement('style');
    s.id = CSS_ID;
    s.textContent =
      'html,body{margin:0!important;padding:0;}' +
      'body.admin-dashboard-v10{background:#f0f4f8;}' +
      '.club-page{width:100%!important;max-width:none!important;margin:0!important;padding:0 0 1.5rem;box-sizing:border-box;border:none!important;background:transparent!important;box-shadow:none!important;}' +
      '.club-page a.back-to-home,.club-page .back-to-home{display:none!important;}' +
      '.club-page .header.club-page-header,.club-page .club-page-header,.club-page .header.club-story-header{' +
      'border:none!important;box-shadow:none!important;background:transparent!important;' +
      'padding:0!important;margin:0!important;border-radius:0!important;max-width:none!important;}' +
      '.club-page .club-story-inner{width:100%;box-sizing:border-box;}' +
      '.club-page .club-live-media{padding:0;border:0;background:transparent;box-shadow:none;}' +
      '@media (max-width:767px){' +
      '.club-page{padding:0 0 1rem;}' +
      '.club-page .club-story-inner{max-width:100%!important;padding:0!important;margin:0!important;}' +
      '.club-page .club-story-panel{width:100%;box-sizing:border-box;}' +
      '}';
    document.head.appendChild(s);
  }

  function isBackToSearch(el) {
    if (!el) return false;
    if (el.classList && (el.classList.contains('back-to-home') || el.classList.contains('back-to-search'))) {
      return true;
    }
    var t = String(el.textContent || '').replace(/\s+/g, ' ').trim().toLowerCase();
    return t.indexOf('back to search') !== -1;
  }

  function removeBackToSearch() {
    var nodes = document.querySelectorAll('a.back-to-home, .back-to-home, a.back-to-search, .back-to-search');
    var i;
    for (i = 0; i < nodes.length; i++) {
      if (nodes[i] && nodes[i].parentNode) nodes[i].parentNode.removeChild(nodes[i]);
    }
    var links = document.querySelectorAll('a');
    for (i = 0; i < links.length; i++) {
      if (isBackToSearch(links[i]) && links[i].parentNode) {
        links[i].parentNode.removeChild(links[i]);
      }
    }
  }

  function ensureClubPageClass() {
    var page = document.querySelector('.club-page');
    if (page) return page;
    if (!document.body) return null;
    document.body.classList.add('club-page');
    return document.body;
  }

  function headerHtml() {
    return (
      '<div class="admin-v10-second-header" aria-label="Site header">' +
      '<div class="admin-v10-second-header__inner">' +
      '<div class="admin-v10-second-header__top-row">' +
      '<div class="admin-v10-second-header__brand-block">' +
      '<a href="/" class="admin-v10-second-header__brand-link js-go-home" id="headerLogoLink" title="Home – SailingSA" aria-label="Home – SailingSA">' +
      '<span class="admin-v10-second-header__brand-slice admin-v10-second-header__brand-slice--word" aria-hidden="true"></span>' +
      '<span class="admin-v10-second-header__brand-slice admin-v10-second-header__brand-slice--flags" aria-hidden="true"></span>' +
      '</a></div>' +
      '<div class="admin-v10-second-header__right">' +
      '<div class="header-auth admin-v10-second-header__auth" id="headerAuth">' +
      '<div id="loginBox" style="display: none;"></div>' +
      '<div class="admin-v10-header-auth-sr-only" aria-hidden="true">' +
      '<div id="loggedInStatus" style="display: none;">' +
      '<img id="userAvatarImg" alt="Avatar" style="width:28px;height:28px;border-radius:50%;object-fit:cover;display:none;">' +
      '<div class="user-info"><span class="user-name" id="userNameDisplay"></span>' +
      '<span class="user-sas-id" id="userSasIdDisplay"></span></div></div></div></div>' +
      '<div class="admin-v10-second-header__user" id="adminV10SecondHeaderUser" hidden>' +
      '<div class="admin-v10-second-header__user-text">' +
      '<span class="admin-v10-second-header__name" id="adminV10SecondHeaderName"></span>' +
      '<span class="admin-v10-second-header__sas" id="adminV10SecondHeaderSas"></span></div>' +
      '<img class="admin-v10-second-header__avatar" id="adminV10SecondHeaderAvatar" alt="" width="72" height="72" decoding="async">' +
      '<button type="button" class="btn-logout admin-v10-second-header__logout" id="adminV10SecondHeaderLogoutBtn">Logout</button>' +
      '</div>' +
      '<button type="button" class="menu-btn" id="menuBtn" aria-label="Open menu"><span class="menu-icon"></span></button>' +
      '</div></div></div>' +
      '<nav id="navMenuOverlay" class="nav-menu-overlay" aria-hidden="true" style="display:none;">' +
      '<a href="/">Sailor</a><a href="/" data-mode="regatta">Regatta</a><a href="/about">About</a>' +
      '</nav></div>'
    );
  }

  function loadScript(src) {
    return new Promise(function (resolve) {
      var base = src.split('?')[0];
      if (document.querySelector('script[src*="' + base + '"]')) {
        resolve();
        return;
      }
      var s = document.createElement('script');
      s.src = src;
      s.async = false;
      s.onload = function () {
        resolve();
      };
      s.onerror = function () {
        resolve();
      };
      document.head.appendChild(s);
    });
  }

  function ensureHeader() {
    if (document.body) document.body.classList.add('admin-dashboard-v10');
    if (document.querySelector('.admin-v10-second-header')) {
      return Promise.resolve();
    }
    if (document.body) document.body.insertAdjacentHTML('afterbegin', headerHtml());
    return loadScript('/js/api.js')
      .then(function () {
        return loadScript('/js/session.js');
      })
      .then(function () {
        return loadScript('/js/blank-landing-header.js?v=' + JS_VER);
      });
  }

  function boot() {
    try { loadScript("/js/card-left-logo.js?v=cll1"); } catch (e) {}
    if (!isClubUrl()) return;
    injectCss();
    ensureClubPageClass();
    removeBackToSearch();
    ensureHeader();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
/**
 * Fill empty left Event / class logo slots on landing and club cards.
 * Prior-year Event Logo first (Easter Regatta and 9 Hour → HMYC 6&9 Hour),
 * then class logo from the title. Never paints a club burgee in this slot.
 */
(function () {
  'use strict';
  if (window.__SSA_CARD_LEFT_LOGO__) return;
  window.__SSA_CARD_LEFT_LOGO__ = true;

  var EVENT_NEEDLES = [
    ['easter regatta and 9 hour', '/artwork/Event Logo/HMYC-6hr-9hr-Race.png'],
    ['easter regatta and 9', '/artwork/Event Logo/HMYC-6hr-9hr-Race.png'],
    ['9/6 hour', '/artwork/Event Logo/HMYC-6hr-9hr-Race.png'],
    ['6/9 hour', '/artwork/Event Logo/HMYC-6hr-9hr-Race.png'],
    ['6&9 hour', '/artwork/Event Logo/HMYC-6hr-9hr-Race.png'],
    ['6 & 9 hour', '/artwork/Event Logo/HMYC-6hr-9hr-Race.png'],
    ['9 hour endurance', '/artwork/Event Logo/HMYC-6hr-9hr-Race.png'],
    ['6hr 9hr', '/artwork/Event Logo/HMYC-6hr-9hr-Race.png'],
    ['9hr endurance', '/artwork/Event Logo/HMYC-9hr.png'],
    ['hmyc 9hr', '/artwork/Event Logo/HMYC-9hr.png'],
    ['hmyc 9 hr', '/artwork/Event Logo/HMYC-9hr.png'],
    ['tsc 9hr', '/artwork/Event Logo/TSC-9hr.png'],
    ['tsc 9 hr', '/artwork/Event Logo/TSC-9hr.png'],
    ['9 hour', '/artwork/Event Logo/HMYC-6hr-9hr-Race.png'],
    ['grandslam', '/artwork/Event Logo/HMYC-Grand-Slam.png'],
    ['hmyc grand slam', '/artwork/Event Logo/HMYC-Grand-Slam.png'],
    ['kzn grand slam', '/artwork/Event Logo/KZN-Grand-Slam.png'],
    ['sasnr grand slam', '/artwork/Event Logo/KZN-Grand-Slam.png'],
    ['saskzn grand slam', '/artwork/Event Logo/KZN-Grand-Slam.png'],
    ['grand slam', '/artwork/Event Logo/KZN-Grand-Slam.png'],
    ['ussa', '/artwork/Event Logo/TSL-Team-Sailing.png'],
    ['team sailing league', '/artwork/Event Logo/TSL-Team-Sailing.png'],
    ['team sailing', '/artwork/Event Logo/TSL-Team-Sailing.png'],
    ['intervarsity', '/artwork/Event Logo/TSL-Team-Sailing.png'],
    ['inter varsity', '/artwork/Event Logo/TSL-Team-Sailing.png']
  ];

  var CLASS_NEEDLES = [
    ['hunter', '/artwork/Class Logo/Hunter-19-Class-Logo.png'],
    ['dart 18', '/artwork/Class Logo/Dart-18-Class-Logo.png'],
    ['flying 15', '/artwork/Class Logo/Flying-Fifteen-Class-Logo.png'],
    ['flying fifteen', '/artwork/Class Logo/Flying-Fifteen-Class-Logo.png'],
    ['soling', '/artwork/Class Logo/Soling-Class-Logo.png'],
    ['dabchick', '/artwork/Class Logo/Dabchick-Class-Logo.png'],
    ['optimist', '/artwork/Class Logo/Optimist-Class-Logo.png'],
    ['ilca', '/artwork/Class Logo/ILCA-Class-Logo.png'],
    ['505', '/artwork/Class Logo/505-Class-Logo.png']
  ];

  function hayOf(card) {
    var titleEl = card.querySelector('.sa-home-regatta-title');
    var title = titleEl ? String(titleEl.textContent || '') : '';
    var search = String(card.getAttribute('data-search') || '');
    var raw = (title + ' ' + search).toLowerCase().replace(/\s+/g, ' ').trim();
    var flex = raw.replace(/[-/&]/g, ' ').replace(/\s+/g, ' ').trim();
    return [raw, flex];
  }

  function best(hay, flex, rules) {
    var src = '';
    var nlen = -1;
    for (var i = 0; i < rules.length; i++) {
      var needle = rules[i][0];
      if ((hay.indexOf(needle) !== -1 || flex.indexOf(needle) !== -1) && needle.length > nlen) {
        src = rules[i][1];
        nlen = needle.length;
      }
    }
    return src;
  }

  function resolve(card) {
    var parts = hayOf(card);
    return best(parts[0], parts[1], EVENT_NEEDLES) || best(parts[0], parts[1], CLASS_NEEDLES);
  }

  function slotEmpty(link) {
    if (!link) return true;
    var img = link.querySelector('img.sa-home-regatta-event-logo, img');
    if (!img) return true;
    var src = String(img.getAttribute('src') || '').trim();
    if (!src) return true;
    if (img.style && img.style.display === 'none') return true;
    return false;
  }

  function paint(link, src) {
    if (!link || !src) return;
    var img = link.querySelector('img.sa-home-regatta-event-logo');
    if (!img) {
      img = document.createElement('img');
      img.className = 'sa-home-regatta-event-logo';
      img.alt = '';
      img.loading = 'lazy';
      img.decoding = 'async';
      link.appendChild(img);
    }
    img.onerror = function () {
      img.style.display = 'none';
    };
    img.src = src;
    img.style.display = '';
  }

  function fill(root) {
    var scope = root && root.querySelectorAll ? root : document;
    var cards = scope.querySelectorAll('.sa-home-regatta-card');
    for (var i = 0; i < cards.length; i++) {
      var card = cards[i];
      var link = card.querySelector('.sa-home-regatta-event-logo-link');
      if (!slotEmpty(link)) continue;
      var src = resolve(card);
      if (src) paint(link, src);
    }
  }

  function boot() {
    fill(document);
    if (typeof MutationObserver === 'undefined') return;
    var obs = new MutationObserver(function (muts) {
      for (var i = 0; i < muts.length; i++) {
        if (muts[i].addedNodes && muts[i].addedNodes.length) {
          fill(document);
          return;
        }
      }
    });
    obs.observe(document.body || document.documentElement, { childList: true, subtree: true });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }

  window.ssaFillCardLeftLogos = fill;
})();

