/* Super Admin /users: stay on this page, show stored password, allow reset.
   Header layout is not touched. Compact fields match .ssa-uf on the users card. */
(function () {
    'use strict';
    if (window.__ssaUsersAdminWired) return;
    if (!/^\/users\/?$/.test(location.pathname || '')) return;
    window.__ssaUsersAdminWired = true;

    if (!document.getElementById('ssa-users-admin-css')) {
        var st = document.createElement('style');
        st.id = 'ssa-users-admin-css';
        st.textContent =
            '.ssa-user-resetpw{margin:6px 8px 0 0;padding:7px 10px;border:0;border-radius:8px;background:#001f3f;color:#fff;font-size:12px;font-weight:800;cursor:pointer}' +
            '.ssa-user-line{cursor:pointer}' +
            '.ssa-user-sess{margin:6px 0 0;padding-top:4px;border-top:1px solid #e2e8f0}' +
            '.ssa-sess{margin:4px 0 0;padding:4px 0 0;border-top:1px solid #f1f5f9}' +
            '.ssa-sess-h{color:#001f3f;font-size:11px;font-weight:700}' +
            '.ssa-sess-p{color:#475569;font-size:10px;line-height:1.3;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}';
        document.documentElement.appendChild(st);
    }

    function esc(s) {
        return String(s == null ? '' : s)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;');
    }

    function passwordBlock(data) {
        var stored = String((data && data.stored_password) || '').trim();
        var shown = '<input data-k="stored_password" readonly value="' + esc(stored) + '">';
        return (
            '<div class="ssa-user-pw">' +
            '<div class="ssa-uf"><span class="k">Password</span>' + shown + '</div>' +
            '<div class="ssa-uf"><span class="k">New password</span>' +
            '<input data-k="new_password" type="text" autocomplete="off"></div>' +
            '<button type="button" class="ssa-user-resetpw">Reset password</button>' +
            '</div>'
        );
    }

    function enhanceCard(card, data) {
        if (!card || card.querySelector('.ssa-user-pw') || card.querySelector('.ssa-user-resetpw')) return;
        var save = card.querySelector('.ssa-user-save');
        var html = passwordBlock(data || {});
        if (save) save.insertAdjacentHTML('beforebegin', html);
        else card.insertAdjacentHTML('beforeend', html);
    }

    document.addEventListener(
        'click',
        function (e) {
            var a = e.target && e.target.closest ? e.target.closest('a.ssa-user-name, a.ssa-user-av-wrap') : null;
            if (!a || !a.closest('.ssa-user')) return;
            e.preventDefault();
            e.stopPropagation();
            var row = a.closest('.ssa-user');
            var btn = row && row.querySelector('.ssa-user-arrow');
            if (btn) btn.click();
        },
        true
    );

    document.addEventListener('click', async function (e) {
        var btn = e.target && e.target.closest ? e.target.closest('.ssa-user-resetpw') : null;
        if (!btn) return;
        e.preventDefault();
        e.stopPropagation();
        var row = btn.closest('.ssa-user');
        var card = row && row.querySelector('.ssa-user-card');
        if (!row || !card) return;
        var err = card.querySelector('.ssa-user-err');
        if (err) err.style.display = 'none';
        var inp = card.querySelector('[data-k="new_password"]');
        var pw = inp ? String(inp.value || '') : '';
        if (pw.length < 7) {
            if (err) {
                err.textContent = 'Password must be at least 7 characters';
                err.style.display = 'block';
            }
            return;
        }
        var res = await fetch('/api/admin/user/' + encodeURIComponent(row.getAttribute('data-sas')) + '/reset-password', {
            method: 'POST',
            credentials: 'include',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ password: pw }),
        });
        var data = await res.json().catch(function () {
            return {};
        });
        if (!res.ok || data.error) {
            if (err) {
                err.textContent = data.error || 'Could not reset password';
                err.style.display = 'block';
            }
            return;
        }
        var vis = card.querySelector('[data-k="stored_password"]');
        if (vis) vis.value = pw;
        else {
            var v = card.querySelector('.ssa-user-pw .v');
            if (v && v.parentNode) {
                v.parentNode.innerHTML =
                    '<span class="k">Password</span><input data-k="stored_password" readonly value="' + esc(pw) + '">';
            }
        }
        if (inp) inp.value = '';
        btn.textContent = 'Password reset';
        setTimeout(function () {
            btn.textContent = 'Reset password';
        }, 1200);
    }, true);

    function watch(root) {
        if (!root) return;
        var obs = new MutationObserver(function (muts) {
            muts.forEach(function (m) {
                var card = m.target;
                if (!card || !card.classList || !card.classList.contains('ssa-user-card')) return;
                if (!card.querySelector('.ssa-user-save')) return;
                if (card.querySelector('.ssa-user-resetpw') || card.querySelector('.ssa-user-pw')) return;
                var row = card.closest('.ssa-user');
                var sas = row && row.getAttribute('data-sas');
                if (!sas || card.getAttribute('data-pw-wired') === sas) return;
                card.setAttribute('data-pw-wired', sas);
                fetch('/api/admin/user/' + encodeURIComponent(sas), { credentials: 'include' })
                    .then(function (r) {
                        return r.json().catch(function () {
                            return {};
                        });
                    })
                    .then(function (data) {
                        enhanceCard(card, data && !data.error ? data : {});
                    })
                    .catch(function () {
                        enhanceCard(card, {});
                    });
            });
        });
        obs.observe(root, { childList: true, subtree: true });
    }

    function start() {
        watch(document.getElementById('ssa-users-list') || document.querySelector('.ssa-users') || document.body);
    }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
    else start();
})();
