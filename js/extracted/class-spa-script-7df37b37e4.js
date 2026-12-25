
(function () {
    function _srgSafeRm(el) { try { if (el && el.parentNode) el.parentNode.removeChild(el); } catch (_) {} }
    function _srgShowPopup() {
        return new Promise(function (resolve) {
            var host = document.body || document.documentElement;
            if (!host) { resolve(false); return; }
            var olds = host.querySelectorAll('#_srgAutoLoginOverlay, #autoLoginPopupOverlay, [data-srg-popup="1"]');
            for (var i = 0; i < olds.length; i++) _srgSafeRm(olds[i]);
            var ov = document.createElement('div');
            ov.id = '_srgAutoLoginOverlay';
            ov.setAttribute('data-srg-popup', '1');
            ov.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,0.6);display:flex;align-items:center;justify-content:center;';
            try { ov.style.setProperty('z-index', '99999999', 'important'); } catch (_) { ov.style.zIndex = '99999999'; }
            var box = document.createElement('div');
            box.setAttribute('data-srg-popup', '1');
            box.style.cssText = 'background:#fff;border-radius:12px;padding:22px 22px 18px;min-width:230px;max-width:300px;text-align:center;box-shadow:0 12px 40px rgba(0,0,0,0.28);font-family:system-ui,-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;';
            var t = document.createElement('div');
            t.textContent = 'Auto Login';
            t.style.cssText = 'font-size:17px;font-weight:700;color:#1a365d;margin-bottom:8px;';
            var q = document.createElement('div');
            q.textContent = 'Sign in automatically next time?';
            q.style.cssText = 'font-size:14px;color:#2d3748;margin-bottom:16px;line-height:1.45;';
            var row = document.createElement('div');
            row.style.cssText = 'display:flex;gap:12px;justify-content:center;';
            function mk(txt, bg, fg) {
                var b = document.createElement('button');
                b.type = 'button'; b.textContent = txt;
                b.style.cssText = 'padding:9px 22px;background:' + bg + ';color:' + fg + ';border:none;border-radius:7px;font-size:14px;font-weight:600;cursor:pointer;min-width:88px;';
                return b;
            }
            var y = mk('Yes', '#1a365d', '#ffffff');
            var n = mk('No', '#e2e8f0', '#1a365d');
            function done(v) { _srgSafeRm(ov); resolve(v); }
            y.addEventListener('click', function () { done(true); }, { once: true });
            n.addEventListener('click', function () { done(false); }, { once: true });
            ov.addEventListener('click', function (e) { if (e && e.target === ov) done(false); }, { once: true });
            try {
                document.addEventListener('keydown', function esc(ev) {
                    if (!ev || ev.key !== 'Escape') return;
                    document.removeEventListener('keydown', esc, true);
                    done(false);
                }, true);
            } catch (_) {}
            row.appendChild(y); row.appendChild(n);
            box.appendChild(t); box.appendChild(q); box.appendChild(row);
            ov.appendChild(box);
            host.appendChild(ov);
        });
    }
    async function _srgRunLogoutAfterChoice(enableAutoLogin) {
        try {
            var li = document.getElementById('loggedInStatus');
            if (li) li.style.display = 'none';
        } catch (_) {}
        try {
            var apiBase = (window.API_BASE || (window.location && window.location.origin) || '').replace(/\/$/, '');
            var isAdmin = !!(window.location && window.location.pathname && window.location.pathname.indexOf('/admin/') === 0);
            var path = isAdmin ? '/admin/api/logout' : '/auth/logout';
            try { await fetch(apiBase + path, { method: 'POST', credentials: 'include' }); } catch (_) {}
        } catch (_) {}
        try {
            document.cookie = 'session=; path=/; expires=Thu, 01 Jan 1970 00:00:00 GMT;';
            document.cookie = 'session_token=; path=/; expires=Thu, 01 Jan 1970 00:00:00 GMT;';
            try { localStorage.removeItem('session'); } catch (_) {}
            try { localStorage.removeItem('sailing_session'); } catch (_) {}
            try { if (typeof window.clearSession === 'function') window.clearSession(); } catch (_) {}
        } catch (_) {}
        if (!enableAutoLogin) {
            try { sessionStorage.setItem('disable_auto_login_once', 'true'); } catch (_) {}
            try { localStorage.removeItem('saved_username'); } catch (_) {}
            try { localStorage.removeItem('saved_password'); } catch (_) {}
            try { localStorage.removeItem('remember_credentials'); } catch (_) {}
        } else {
            try { sessionStorage.removeItem('disable_auto_login_once'); } catch (_) {}
        }
        try {
            window.location.href = (window.location.protocol + '//' + window.location.host + '/');
        } catch (_) { try { window.location.reload(); } catch (__) {} }
    }
    function _srgIsLogoutPill(el) {
        if (!el) return false;
        if (typeof el.closest === 'function') {
            var c = el.closest('#authBtn, .btn-logout, [id="authBtn"], [data-logout="1"]');
            if (c) {
                var txt = (c.textContent || '').trim().toLowerCase();
                if (txt.indexOf('logout') === 0 || txt === 'logout') return c;
            }
        }
        var x = el;
        for (var k = 0; x && k < 6; k++) {
            var id = (x.id || '').toLowerCase();
            var cls = (x.className || '').toString().toLowerCase();
            var tx = (x.textContent || '').trim().toLowerCase();
            if (id === 'authbtn' || cls.indexOf('btn-logout') >= 0 || tx === 'logout') {
                if (tx === 'logout' || tx.indexOf('logout') === 0) return x;
            }
            x = x.parentNode;
        }
        return null;
    }
    if (document && document.addEventListener) {
        document.addEventListener('click', function (ev) {
            var pill = _srgIsLogoutPill(ev && ev.target);
            if (!pill) return;
            ev.preventDefault();
            ev.stopImmediatePropagation();
            var host = document.body || document.documentElement;
            var olds = host.querySelectorAll('#_srgAutoLoginOverlay, #autoLoginPopupOverlay, [data-srg-popup="1"]');
            for (var i = 0; i < olds.length; i++) _srgSafeRm(olds[i]);
            (async function () {
                var choose = false;
                try { choose = await _srgShowPopup(); } catch (_) { choose = false; }
                await _srgRunLogoutAfterChoice(choose);
            })();
        }, true);
        window._srgShowAutoLoginPopup = _srgShowPopup;
        window._srgForceLogoutWithPopup = function () {
            return (async function () {
                var choose = false;
                try { choose = await _srgShowPopup(); } catch (_) { choose = false; }
                await _srgRunLogoutAfterChoice(choose);
            })();
        };
    }
})();
