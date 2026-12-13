/**
 * Regatta Super Admin bar: Public / SA toggle, News type → POST breaking-news-meta.
 *
 * NEVER show for public visitors or logged-in users who are not site admin /
 * super_admin. Default is Public. Super Admin (edit) + News type only when the
 * toggle is on. See docs/ADMIN_CHROME_PUBLIC_LOCK.md.
 */
(function () {
  'use strict';

  function normalizeRole(role) {
    return String(role || '')
      .trim()
      .toLowerCase()
      .replace(/[\s-]+/g, '_')
      .replace(/_+/g, '_');
  }

  function sessionMaySeeAdminChrome(s) {
    if (!s || s.valid !== true) return false;
    if (s.is_super_admin === true) return true;
    var n = normalizeRole(s.role);
    if (n === 'admin' || n === 'super_admin' || n === 'superadmin') return true;
    if (String(s.sas_id || '').trim() === '21172') return true;
    return false;
  }

  function stripWrap(wrap) {
    if (!wrap) return;
    try {
      var page = wrap.closest('.regatta-page');
      if (page) page.classList.remove('regatta-page--super-admin-edit');
    } catch (ePage) {}
    try {
      wrap.classList.remove('regatta-sa-mode-wrap--ok');
    } catch (eCls) {}
    try {
      if (wrap.parentNode) wrap.parentNode.removeChild(wrap);
    } catch (eRm) {}
  }

  function bindToolbar(wrap) {
    var rid = (wrap.getAttribute('data-regatta-id') || '').trim();
    var lsKey = (wrap.getAttribute('data-ls-key') || '').trim();
    var i = document.getElementById('regattaSaEditToggle');
    var p = i && i.closest('.regatta-page');
    var hubSel = document.getElementById('regattaHubNewsType');
    if (!p || !i) {
      stripWrap(wrap);
      return;
    }

    function apply() {
      var o = i.checked;
      try {
        p.classList.toggle('regatta-page--super-admin-edit', o);
      } catch (e1) {}
      if (typeof window.__wcInitFleetAutocomplete === 'function') {
        try {
          window.__wcInitFleetAutocomplete();
        } catch (e2) {}
      }
      if (typeof window.__wcBindAllFleetSaves === 'function') {
        try {
          window.__wcBindAllFleetSaves();
        } catch (e3) {}
      }
      try {
        if (lsKey) localStorage.setItem(lsKey, o ? '1' : '0');
      } catch (e4) {}
    }

    function load() {
      try {
        var v = lsKey ? localStorage.getItem(lsKey) : null;
        i.checked = v === '1';
      } catch (e) {
        i.checked = false;
      }
      apply();
    }

    var hubPrev = hubSel ? String(hubSel.value || '') : '';

    load();
    setTimeout(function () {
      try {
        apply();
      } catch (eAp) {}
    }, 0);

    i.addEventListener('change', apply);
    window.addEventListener('pageshow', function (e) {
      if (e.persisted) load();
    });

    var mmSel = document.getElementById('regattaMmLiveFbFeed');
    var mmPrev = mmSel ? String(mmSel.value || 'OFF') : 'OFF';
    var mmSrc = document.getElementById('regattaMmFeedSource');
    var mmPage = document.getElementById('regattaMmFbPage');
    var mmUrls = document.getElementById('regattaMmClipUrls');

    function mmBody(onVal) {
      var body = { mm_live_fb_feed: onVal };
      if (mmSrc) body.feed_source = String(mmSrc.value || 'marine-megastore');
      if (mmPage) body.fb_page = String(mmPage.value || '').trim();
      if (mmUrls) {
        if (mmUrls.getAttribute('data-ready') === '1') body.clip_urls = String(mmUrls.value || '');
      }
      return body;
    }

    function saveMmFeed(v) {
      if (!rid || !mmSel) return;
      fetch('/api/super-admin/regatta/' + encodeURIComponent(rid) + '/mm-live-fb-feed', {
        method: 'PATCH',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(mmBody(v))
      })
        .then(function (r) {
          return r.text().then(function (t) {
            var j = null;
            try {
              j = t ? JSON.parse(t) : null;
            } catch (e) {}
            return { ok: r.ok, j: j, raw: t };
          });
        })
        .then(function (o) {
          if (!o.ok) {
            mmSel.value = mmPrev;
            var d = o.j && o.j.detail;
            alert(typeof d === 'string' ? d : JSON.stringify(d || o.raw || 'Save failed'));
            return;
          }
          if (o.j && Object.prototype.hasOwnProperty.call(o.j, 'mm_live_fb_feed')) {
            mmSel.value = o.j.mm_live_fb_feed ? 'ON' : 'OFF';
          }
          if (o.j && mmSrc && o.j.feed_source) mmSrc.value = o.j.feed_source;
          if (o.j && mmPage && Object.prototype.hasOwnProperty.call(o.j, 'fb_page')) mmPage.value = o.j.fb_page || '';
          if (o.j && mmUrls && Array.isArray(o.j.videos)) {
            mmUrls.value = o.j.videos.map(function (x) { return x && x.url ? x.url : ''; }).filter(Boolean).join('\n');
          }
          mmPrev = String(mmSel.value || 'OFF');
          try {
            window.location.reload();
          } catch (eRel) {}
        })
        .catch(function () {
          mmSel.value = mmPrev;
          alert('Network error.');
        });
    }

    if (mmSel && rid) {
      mmSel.addEventListener('change', function () {
        saveMmFeed(String(mmSel.value || 'OFF'));
      });
    }
    if (mmSrc && rid) {
      mmSrc.addEventListener('change', function () {
        if (mmSrc.value === 'marine-megastore' && mmPage && !String(mmPage.value || '').trim()) {
          mmPage.value = 'marin.megastoresa';
        }
        saveMmFeed(String(mmSel && mmSel.value || 'OFF'));
      });
    }
    function saveMmExtras() {
      saveMmFeed(String(mmSel && mmSel.value || 'OFF'));
    }
    if (mmPage && rid) mmPage.addEventListener('change', saveMmExtras);
    if (mmUrls && rid) {
      mmUrls.addEventListener('change', function () {
        mmUrls.setAttribute('data-ready', '1');
        saveMmExtras();
      });
    }

    if (!hubSel || !rid) return;

    hubSel.addEventListener('change', function () {
      var v = (hubSel.value || '').trim();
      fetch('/api/super-admin/regatta/' + encodeURIComponent(rid) + '/breaking-news-meta', {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ blank_hub_news_badge_label: v || null })
      })
        .then(function (r) {
          return r.text().then(function (t) {
            var j = null;
            try {
              j = t ? JSON.parse(t) : null;
            } catch (e) {}
            return { ok: r.ok, j: j, raw: t };
          });
        })
        .then(function (o) {
          if (!o.ok) {
            hubSel.value = hubPrev;
            var d = o.j && o.j.detail;
            alert(typeof d === 'string' ? d : JSON.stringify(d || o.raw || 'Save failed'));
            return;
          }
          if (o.j && Object.prototype.hasOwnProperty.call(o.j, 'blank_hub_news_badge_label')) {
            var sv = o.j.blank_hub_news_badge_label;
            sv = sv == null ? '' : String(sv);
            var opts = hubSel.options;
            var oi,
              hit = -1;
            for (oi = 0; oi < opts.length; oi++) {
              if ((opts[oi].value || '') === sv) {
                hit = oi;
                break;
              }
            }
            if (hit >= 0) hubSel.selectedIndex = hit;
          }
          hubPrev = String(hubSel.value || '');
          try {
            localStorage.setItem('sailsa_hub_news_dirty', String(Date.now()));
          } catch (e) {}
        })
        .catch(function () {
          hubSel.value = hubPrev;
          alert('Network error.');
        });
    });

    fetch('/api/regatta/' + encodeURIComponent(rid) + '/results-summary', {
      credentials: 'include',
      cache: 'no-store'
    })
      .then(function (r) {
        return r.ok ? r.json() : null;
      })
      .then(function (s) {
        if (!s) return;
        if (hubSel) {
          var lab = String(s.blank_hub_news_badge_label || '').trim();
          var opts = hubSel.options;
          var oi,
            h = -1;
          for (oi = 0; oi < opts.length; oi++) {
            if ((opts[oi].value || '') === lab) {
              h = oi;
              break;
            }
          }
          if (h >= 0) {
            hubSel.selectedIndex = h;
            hubPrev = String(hubSel.value || '');
          }
        }
        if (mmSel) {
          mmSel.value = s.mm_live_fb_feed ? 'ON' : 'OFF';
          mmPrev = String(mmSel.value || 'OFF');
        }
        if (mmSrc && s.mm_feed_source) mmSrc.value = s.mm_feed_source;
        if (mmPage && s.mm_fb_page != null) mmPage.value = String(s.mm_fb_page || '');
        if (mmUrls && Array.isArray(s.mm_clip_urls)) {
          mmUrls.value = s.mm_clip_urls.join('\n');
          mmUrls.setAttribute('data-ready', '1');
        }
      })
      .catch(function () {});
  }

  function init() {
    var wrap = document.getElementById('regattaSaModeWrap');
    if (!wrap) return;
    wrap.classList.remove('regatta-sa-mode-wrap--ok');
    fetch('/auth/session?path=' + encodeURIComponent((location.pathname || '/') + (location.search || '')), {
      credentials: 'include',
      cache: 'no-store'
    })
      .then(function (r) {
        return r.ok ? r.json() : { valid: false };
      })
      .then(function (s) {
        if (!sessionMaySeeAdminChrome(s)) {
          stripWrap(wrap);
          return;
        }
        wrap.classList.add('regatta-sa-mode-wrap--ok');
        bindToolbar(wrap);
      })
      .catch(function () {
        stripWrap(wrap);
      });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
