/* SailingSA logged-in profile editor — mirrors signup questions */
(function () {
    if (window.SSAProfileEdit) return;

    var CSS = [
        '#ssa-edit-ov{position:fixed;inset:0;z-index:1000002;background:rgba(8,24,74,.55);display:flex;align-items:flex-start;justify-content:center;overflow:auto;padding:12px 8px 24px;box-sizing:border-box}',
        '#ssa-edit-card{width:100%;max-width:420px;margin:8px auto;padding:12px;background:#fff;border:2px solid #001f3f;border-radius:12px;box-sizing:border-box}',
        '#ssa-edit-card h2{margin:0 0 8px;color:#001f3f;font-size:1.05rem;font-weight:800}',
        '#ssa-edit-card h3{margin:12px 0 4px;color:#001f3f;font-size:12px;font-weight:800;text-transform:uppercase;letter-spacing:.04em}',
        '#ssa-edit-card label{display:block;margin:8px 0 3px;color:#001f3f;font-size:12px;font-weight:700}',
        '#ssa-edit-card input,#ssa-edit-card select{width:100%;box-sizing:border-box;margin:0;padding:7px 8px;border:1px solid #94a3b8;border-radius:8px;font-size:14px}',
        '#ssa-edit-card input[readonly]{background:#e8eef4;color:#334155;cursor:not-allowed}',
        '#ssa-edit-card .ssa-edit-row{display:flex;gap:8px;margin-top:10px}',
        '#ssa-edit-card .ssa-edit-row button{flex:1;margin:0;padding:9px 8px;border-radius:8px;border:0;font-size:13px;font-weight:800;cursor:pointer}',
        '#ssa-edit-save{background:#0d9488;color:#fff}',
        '#ssa-edit-cancel{background:#e2e8f0;color:#001f3f}',
        '#ssa-edit-err{display:none;margin:6px 0 0;color:#b91c1c;font-size:12px}',
        '#ssa-edit-consent-wrap{margin-top:6px;font-size:12px;font-weight:600;color:#001f3f}',
        '#ssa-edit-pw-hint,#ssa-edit-lock,#ssa-edit-qual-hint,#ssa-edit-dob-hint{margin:3px 0 0;color:#64748b;font-size:11px;line-height:1.3}',
        '#ssa-edit-quals{display:block;margin:4px 0 0}',
        '#ssa-edit-quals .ssa-edit-qual-cat{margin:8px 0 3px;font-size:11px;font-weight:800;color:#001f3f}',
        '#ssa-edit-quals label{display:flex;align-items:center;gap:6px;margin:0 0 4px;font-size:11px;font-weight:650;line-height:1.25}',
        '#ssa-edit-quals input{width:auto;margin:0;padding:0}',
        '#ssa-edit-quals .ssa-edit-qual-exp{display:block;font-weight:600;color:#64748b;font-size:10px}',
        '#ssa-edit-quals .ssa-edit-qual-exp.is-expired{color:#b91c1c}',
        '.ssa-edit-qual-ico{display:block;width:14px;height:14px;flex:0 0 auto;margin:0;padding:0;object-fit:contain}',
        '.ssa-edit-qual-life{filter:invert(18%) sepia(95%) saturate(2800%) hue-rotate(348deg) brightness(0.95)}',
        '#ssa-edit-club-wrap{position:relative}',
        '#ssa-edit-club-list{display:none;position:absolute;left:0;right:0;top:100%;z-index:5;max-height:160px;overflow:auto;margin:2px 0 0;padding:0;list-style:none;background:#fff;border:1px solid #94a3b8;border-radius:8px}',
        '#ssa-edit-club-list li:hover{background:#e8eef4}',
        '#ssa-edit-club-now,#ssa-edit-prov-now{display:none;align-items:center;gap:8px;margin:0 0 6px;min-height:56px}',
        '#ssa-edit-club-now.is-on,#ssa-edit-prov-now.is-on{display:flex}',
        '.ssa-edit-club-ico{display:block;width:56px;height:56px;object-fit:contain;flex:0 0 auto;margin:0;padding:0}',
        '.ssa-edit-club-txt{min-width:0;display:flex;flex-direction:column;gap:1px;font-size:13px;font-weight:700;color:#001f3f;line-height:1.15}',
        '.ssa-edit-club-code{font-weight:800;font-size:16px;line-height:1.1}',
        '.ssa-edit-club-name{font-weight:650;font-size:12px}',
        '.ssa-edit-prov-pin{position:relative;flex:0 0 auto;width:56px;height:56px;margin:0;padding:0;line-height:1}',
        '.ssa-edit-prov-ico{display:block;width:56px;height:56px;margin:0;padding:0}',
        '.ssa-edit-prov-abbr{position:absolute;left:0;top:13px;display:block;width:56px;height:24px;line-height:24px;text-align:center;font-family:Arial,Helvetica,sans-serif;font-weight:900;font-size:14px;letter-spacing:.15px;pointer-events:none}',
        '.ssa-edit-prov-name{min-width:0;font-size:14px;font-weight:800;color:#001f3f;line-height:1.15}',
        '#ssa-edit-club-list li{display:flex;align-items:center;gap:8px;padding:6px 8px;font-size:12px;cursor:pointer;color:#001f3f}',
        '#ssa-edit-club-list .ssa-edit-club-ico{width:28px;height:28px}',
        '#ssa-edit-skipper{margin:8px 0 0;padding:8px;border:1px solid #cbd5e1;border-radius:8px}',
        '#ssa-edit-skipper label{display:flex;align-items:flex-start;gap:6px;margin:0}',
        '#ssa-edit-skipper input[type=checkbox]{width:auto;margin:2px 0 0;padding:0}',
        '#ssa-edit-skipper a{font-size:11px}',
        '#ssa-edit-skipper-drop{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;margin:6px 0 0;padding:10px 8px;min-height:56px;border:1px dashed #64748b;border-radius:8px;background:#f8fafc;cursor:pointer;text-align:center;box-sizing:border-box}',
        '#ssa-edit-skipper-drop.is-over{border-color:#0d9488;background:#ecfdf5}',
        '#ssa-edit-skipper-drop p{margin:0;font-size:11px;line-height:1.3;color:#334155;font-weight:700}',
        '#ssa-edit-skipper-fname{margin:2px 0 0;font-size:10px;font-weight:650;color:#0d9488}',
        '#ssa-edit-skipper-file{position:absolute;width:0;height:0;opacity:0;overflow:hidden}',
        '#ssa-edit-skipper-remove{margin:6px 0 0;padding:6px 8px;border:0;border-radius:8px;background:#e2e8f0;color:#001f3f;font-size:11px;font-weight:800;cursor:pointer}'
    ].join('');

    function injectCss() {
        var st = document.getElementById('ssa-edit-css');
        if (!st) {
            st = document.createElement('style');
            st.id = 'ssa-edit-css';
            document.head.appendChild(st);
        }
        st.textContent = CSS;
    }

    function esc(s) {
        return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');
    }

    function qualHtmlFrom(list) {
        var rows = Array.isArray(list) ? list : [];
        if (!rows.length) {
            return '<p id="ssa-edit-qual-hint">No SAS qualifications on file. You cannot add SAS quals here. Skippers (Rescue) from SAMSA Certification can be added below with a certificate.</p>';
        }
        var cats = [];
        var by = {};
        rows.forEach(function (q) {
            var c = q.category || 'Other';
            if (!by[c]) { by[c] = []; cats.push(c); }
            by[c].push(q);
        });
        return '<p id="ssa-edit-qual-hint">From your SAS record. Untick to un-confirm. You cannot add SAS quals you do not have — except Skippers (Rescue) from SAMSA Certification, below.</p>' +
            cats.map(function (c) {
                return '<div class="ssa-edit-qual-cat">' + esc(c) + '</div>' + by[c].map(function (q) {
                    var on = q.confirmed !== false ? ' checked' : '';
                    var extra = q.source === 'sailor_samsa_upload' ? ' — SAMSA Certification' : '';
                    var exp = q.expires ? ('<span class="ssa-edit-qual-exp' + (q.expired ? ' is-expired' : '') + '">' + (q.expired ? 'Expired ' : 'Expires ') + esc(q.expires) + '</span>') : '';
                    var id = String(q.id || '');
                    var isSkip = id.indexOf('SKIPPER') === 0 || /skipper/i.test(String(q.label || ''));
                    var rescueOn = (id === 'SKIPPER_RESCUE' || /rescue/i.test(String(q.label || ''))) && q.confirmed !== false;
                    var ship = isSkip ? '<img class="ssa-edit-qual-ico" src="/icons/assets/remix/ship-fill.svg" alt="Ship Fill">' : '';
                    var life = isSkip ? '<img class="ssa-edit-qual-ico ssa-edit-qual-life" src="/icons/assets/phosphor/regular/lifebuoy.svg" alt="Lifebuoy"' + (rescueOn ? '' : ' hidden') + '>' : '';
                    return '<label><input type="checkbox" class="ssa-edit-qual" value="' + esc(q.id) + '"' + on + '>' + ship + '<span>' + esc(q.label) + extra + exp + '</span>' + life + '</label>';
                }).join('');
            }).join('');
    }

    function skipperHtmlFrom(data, asAdmin) {
        var url = data.skipper_cert_url || '';
        var has = !!(url || data.has_samsa_skipper);
        var link = url ? '<a href="' + esc(url) + '" target="_blank" rel="noopener">View skipper certificate</a>' : '';
        var body = '';
        if (has) {
            body += '<p id="ssa-edit-skipper-hint">SAMSA Skippers on file.' + (link ? ' ' + link : '') + '</p>';
        } else {
            body += '<p id="ssa-edit-skipper-hint">Upload a photo or PDF if Skippers was issued by SAMSA Certification.</p>';
        }
        body += '<input id="ssa-edit-skipper-file" type="file" accept="image/jpeg,image/png,application/pdf">'
            + '<div id="ssa-edit-skipper-drop" tabindex="0" role="button">'
            + '<p>Drop certificate here or click to choose</p>'
            + '<p id="ssa-edit-skipper-fname">JPEG, PNG, or PDF</p></div>';
        if (asAdmin && has) {
            body += '<button type="button" id="ssa-edit-skipper-remove">Remove skipper file</button>';
        }
        return '<div id="ssa-edit-skipper"><h3>Optional</h3>' + body + '</div>';
    }

    function skipperFileOk(file) {
        if (!file) return false;
        var t = String(file.type || '').toLowerCase();
        if (t === 'image/jpeg' || t === 'image/png' || t === 'application/pdf') return true;
        return /\.(jpe?g|png|pdf)$/i.test(file.name || '');
    }

    function setSkipperFile(file) {
        var inp = document.getElementById('ssa-edit-skipper-file');
        var nameEl = document.getElementById('ssa-edit-skipper-fname');
        if (!inp || !file) return;
        if (!skipperFileOk(file)) {
            if (nameEl) nameEl.textContent = 'Use a JPEG, PNG, or PDF';
            return;
        }
        try {
            var dt = new DataTransfer();
            dt.items.add(file);
            inp.files = dt.files;
        } catch (e) {}
        if (nameEl) nameEl.textContent = file.name || 'File selected';
    }

    function wireSkipperDrop() {
        var drop = document.getElementById('ssa-edit-skipper-drop');
        var inp = document.getElementById('ssa-edit-skipper-file');
        if (!drop || !inp) return;
        drop.addEventListener('click', function () { inp.click(); });
        drop.addEventListener('keydown', function (e) {
            if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); inp.click(); }
        });
        inp.addEventListener('change', function () {
            if (inp.files && inp.files[0]) setSkipperFile(inp.files[0]);
        });
        ;['dragenter', 'dragover'].forEach(function (ev) {
            drop.addEventListener(ev, function (e) {
                e.preventDefault();
                e.stopPropagation();
                if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy';
                drop.classList.add('is-over');
            });
        });
        ;['dragleave', 'dragend'].forEach(function (ev) {
            drop.addEventListener(ev, function () { drop.classList.remove('is-over'); });
        });
        drop.addEventListener('drop', function (e) {
            e.preventDefault();
            e.stopPropagation();
            drop.classList.remove('is-over');
            var f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
            if (f) setSkipperFile(f);
        });
    }

    function hay(c) {
        return ((c.code || '') + ' ' + (c.name || '') + ' ' + (c.province || '')).toLowerCase();
    }

    function clubLogoSrc(code) {
        return code ? '/api/club-logo/' + encodeURIComponent(String(code).toUpperCase()) : '';
    }

    function clubBitsHtml(c) {
        var code = (c && c.code) || '';
        var name = (c && c.name) || '';
        if (name && code && name.toLowerCase() === code.toLowerCase()) name = '';
        var ico = code ? '<img class="ssa-edit-club-ico" src="' + esc(clubLogoSrc(code)) + '" alt="" onerror="this.style.display=\'none\'">' : '';
        var txt = '<span class="ssa-edit-club-txt"><span class="ssa-edit-club-code">' + esc(code) + '</span>' + (name ? '<span class="ssa-edit-club-name">' + esc(name) + '</span>' : '') + '</span>';
        return ico + txt;
    }

    function paintClubNow(el, c) {
        if (!el) return;
        if (!c || !c.code) { el.className = ''; el.innerHTML = ''; return; }
        el.innerHTML = clubBitsHtml(c);
        el.className = 'is-on';
    }

    function provColor(provinces, name) {
        var n = String(name || '').trim().toLowerCase();
        if (!n) return '#00467f';
        for (var i = 0; i < (provinces || []).length; i++) {
            var p = provinces[i] || {};
            if (String(p.name || '').toLowerCase() === n || String(p.code || '').toLowerCase() === n) return p.color || '#00467f';
        }
        return '#00467f';
    }

    function paintProvNow(el, name, provinces) {
        if (!el) return;
        var n = String(name || '').trim();
        if (!n) { el.className = ''; el.innerHTML = ''; return; }
        var meta = { color: '#00467f', code: '', name: n };
        var nl = n.toLowerCase();
        for (var i = 0; i < (provinces || []).length; i++) {
            var p = provinces[i] || {};
            if (String(p.name || '').toLowerCase() === nl || String(p.code || '').toLowerCase() === nl) {
                meta.color = p.color || '#00467f';
                meta.code = String(p.code || '').trim();
                meta.name = String(p.name || n).trim() || n;
                break;
            }
        }
        var abbr = meta.code || (n.length <= 3 ? n.toUpperCase() : n.slice(0, 2).toUpperCase());
        var col = esc(meta.color);
        var fs = abbr.length >= 3 ? '12px' : '14px';
        el.innerHTML =
            '<div class="ssa-edit-prov-pin">'
            + '<svg class="ssa-edit-prov-ico" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="56" height="56" aria-hidden="true">'
            + '<path fill="' + col + '" d="M17.6569 15.6569L12 21.3137L6.34315 15.6569C3.21895 12.5327 3.21895 7.46734 6.34315 4.34315C9.46734 1.21895 14.5327 1.21895 17.6569 4.34315C20.781 7.46734 20.781 12.5327 17.6569 15.6569Z"/>'
            + '<rect x="5" y="22.75" width="14" height="0.5" fill="' + col + '"/>'
            + '</svg>'
            + '<span class="ssa-edit-prov-abbr" style="font-size:' + fs + ';color:#fff">' + esc(abbr) + '</span>'
            + '</div><span class="ssa-edit-prov-name">' + esc(meta.name) + '</span>';
        el.className = 'is-on';
    }

    function wireClubFuzzy(clubEl, provEl, listEl, clubNowEl, provNowEl, provinces) {
        var clubs = [];
        var chosen = null;
        fetch('/api/clubs', { credentials: 'same-origin' }).then(function (r) { return r.json(); }).then(function (rows) {
            clubs = Array.isArray(rows) ? rows : [];
            var start = (clubEl.value || '').trim().toLowerCase();
            if (start) {
                for (var i = 0; i < clubs.length; i++) {
                    var c = clubs[i];
                    if ((c.code || '').toLowerCase() === start || (c.name || '').toLowerCase() === start) {
                        pick(c, false);
                        break;
                    }
                }
            }
        }).catch(function () {});
        function pick(c, fillInput) {
            chosen = c;
            if (fillInput !== false) clubEl.value = c.code || '';
            provEl.value = c.province || '';
            paintClubNow(clubNowEl, c);
            paintProvNow(provNowEl, c.province || '', provinces);
            listEl.style.display = 'none';
        }
        function show(q) {
            var n = (q || '').trim().toLowerCase();
            if (n.length < 1) { listEl.style.display = 'none'; return; }
            var hits = clubs.filter(function (c) { return hay(c).indexOf(n) >= 0; }).slice(0, 12);
            if (!hits.length) { listEl.style.display = 'none'; return; }
            listEl.innerHTML = hits.map(function (c) {
                return '<li data-code="' + esc(c.code || '') + '">' + clubBitsHtml(c) + '</li>';
            }).join('');
            listEl.style.display = 'block';
        }
        clubEl.addEventListener('input', function () {
            chosen = null;
            show(clubEl.value);
        });
        clubEl.addEventListener('focus', function () { show(clubEl.value); });
        listEl.addEventListener('mousedown', function (e) {
            var li = e.target && e.target.closest ? e.target.closest('li') : null;
            if (!li) return;
            e.preventDefault();
            var code = li.getAttribute('data-code') || '';
            for (var i = 0; i < clubs.length; i++) {
                if ((clubs[i].code || '') === code) { pick(clubs[i], true); return; }
            }
        });
        clubEl.addEventListener('blur', function () {
            setTimeout(function () { listEl.style.display = 'none'; }, 150);
        });
    }

    function close() {
        var ov = document.getElementById('ssa-edit-ov');
        if (ov && ov.parentNode) ov.parentNode.removeChild(ov);
    }

    async function open(opts) {
        opts = opts || {};
        var asAdmin = !!opts.asAdmin;
        var targetSas = String(opts.targetSas || '').trim();
        injectCss();
        close();
        var accountGet = asAdmin && targetSas ? '/api/admin/user/' + encodeURIComponent(targetSas) : '/api/me/account';
        var res = await fetch(accountGet, { credentials: 'include' });
        var data = await res.json().catch(function () { return {}; });
        if (!res.ok || data.error) {
            injectCss();
            var msg = data.error || ('Could not load profile (' + res.status + ')');
            if (res.status === 401 && !asAdmin) msg = 'Session expired. Refresh the page and sign in again.';
            if (res.status === 403) msg = 'Super admin required to edit this sailor.';
            var ovErr = document.createElement('div');
            ovErr.id = 'ssa-edit-ov';
            ovErr.innerHTML = '<form id="ssa-edit-card"><h2>Edit profile</h2><div id="ssa-edit-err" style="display:block"></div><div class="ssa-edit-row"><button type="button" id="ssa-edit-cancel">Close</button></div></form>';
            document.body.appendChild(ovErr);
            document.getElementById('ssa-edit-err').textContent = msg;
            document.getElementById('ssa-edit-cancel').addEventListener('click', close);
            ovErr.addEventListener('click', function (e) { if (e.target === ovErr) close(); });
            return;
        }
        var editSas = targetSas || data.sas_id || '';
        var accountPost = asAdmin && editSas ? '/api/admin/user/' + encodeURIComponent(editSas) : '/api/me/account';
        var avatarPost = asAdmin && editSas ? '/api/admin/user/' + encodeURIComponent(editSas) + '/avatar' : '/api/me/avatar';
        var skipperPost = asAdmin && editSas ? '/api/admin/user/' + encodeURIComponent(editSas) + '/skipper-cert' : '/api/me/skipper-cert';
        var skipperDel = asAdmin && editSas ? '/api/admin/user/' + encodeURIComponent(editSas) + '/skipper-cert' : '/api/me/skipper-cert';
        var avatarDel = asAdmin && editSas ? '/api/admin/user/' + encodeURIComponent(editSas) + '/avatar' : '/api/me/avatar';
        var socials = data.socials || {};
        var ov = document.createElement('div');
        ov.id = 'ssa-edit-ov';
        ov.innerHTML =
            '<form id="ssa-edit-card" autocomplete="off">' +
            '<h2>Edit your profile</h2>' +
            '<label>Name</label><input id="ssa-edit-name" readonly tabindex="-1" autocomplete="off">' +
            '<label>SAS ID</label><input id="ssa-edit-sas" readonly tabindex="-1" autocomplete="off">' +
            '<p id="ssa-edit-lock">Name and SAS ID come from SAS records and cannot be changed here.</p>' +
            '<label>Club</label>' +
            '<div id="ssa-edit-club-now"></div>' +
            '<div id="ssa-edit-club-wrap"><input id="ssa-edit-club" autocomplete="off" placeholder="Type club code or name to change"><ul id="ssa-edit-club-list"></ul></div>' +
            '<label>Province</label>' +
            '<div id="ssa-edit-prov-now"></div>' +
            '<input id="ssa-edit-prov" type="hidden">' +
            '<label>Email Address</label><input id="ssa-edit-email" type="email"' + (asAdmin ? '' : ' required') + '>' +
            '<label>WhatsApp Number</label><input id="ssa-edit-wa" inputmode="numeric" placeholder="082 123 4567">' +
            '<label>Date of birth' + (asAdmin ? '' : ' <span style="color:#b91c1c">*</span>') + '</label><input id="ssa-edit-dob" type="date"' + (asAdmin ? '' : ' required') + '>' +
            '<p id="ssa-edit-dob-hint"></p>' +
            '<label>Relationship</label>' +
            '<select id="ssa-edit-rel">' +
            '<option value="self">This is me</option>' +
            '<option value="parent">Parent / Guardian</option>' +
            '<option value="child">Child</option>' +
            '<option value="sibling">Sibling</option>' +
            '<option value="grandparent">Grandparent</option>' +
            '<option value="other">Other</option>' +
            '</select>' +
            '<label id="ssa-edit-consent-wrap"><input type="checkbox" id="ssa-edit-consent"> I have consent to manage this profile</label>' +
            '<h3>Socials</h3>' +
            '<label>Facebook URL</label><input id="ssa-edit-fb" type="url" placeholder="https://facebook.com/…">' +
            '<label>Instagram URL</label><input id="ssa-edit-ig" type="url" placeholder="https://instagram.com/…">' +
            '<label>TikTok URL</label><input id="ssa-edit-tt" type="url" placeholder="https://tiktok.com/@…">' +
            '<label>YouTube URL</label><input id="ssa-edit-yt" type="url" placeholder="https://youtube.com/…">' +
            '<label>Website URL</label><input id="ssa-edit-web" type="url" placeholder="https://">' +
            '<h3>Qualifications</h3>' +
            '<div id="ssa-edit-quals">' + qualHtmlFrom(data.qualifications) + '</div>' +
            (asAdmin ? '' : ('<div id="ssa-edit-pw-block"><h3>Password</h3>' +
            '<label>Current password</label><input id="ssa-edit-pw-old" type="password" autocomplete="current-password">' +
            '<label>New password <span style="font-weight:600;color:#64748b">(leave blank to keep)</span></label>' +
            '<input id="ssa-edit-pw" type="password" autocomplete="new-password">' +
            '<p id="ssa-edit-pw-hint">To change: enter current password, then new (7+ chars, one capital, one number, one special).</p>' +
            '<label>Confirm new password</label><input id="ssa-edit-pw2" type="password" autocomplete="new-password"></div>')) +
            '<label>Profile photo</label><div id="ssa-edit-av"></div>' +
            skipperHtmlFrom(data, asAdmin) +
            '<div id="ssa-edit-err"></div>' +
            '<div class="ssa-edit-row"><button type="button" id="ssa-edit-cancel">Cancel</button>' +
            '<button type="submit" id="ssa-edit-save">Save</button></div>' +
            '</form>';
        document.body.appendChild(ov);
        document.getElementById('ssa-edit-name').value = data.full_name || '';
        document.getElementById('ssa-edit-sas').value = data.sas_id || '';
        document.getElementById('ssa-edit-email').value = data.email || '';
        document.getElementById('ssa-edit-wa').value = data.whatsapp || '';
        document.getElementById('ssa-edit-fb').value = socials.facebook || '';
        document.getElementById('ssa-edit-ig').value = socials.instagram || '';
        document.getElementById('ssa-edit-tt').value = socials.tiktok || '';
        document.getElementById('ssa-edit-yt').value = socials.youtube || '';
        document.getElementById('ssa-edit-web').value = socials.website || '';
        document.getElementById('ssa-edit-club').value = data.club || '';
        document.getElementById('ssa-edit-prov').value = data.province || '';
        var provinces = [];
        try {
            var pRes = await fetch('/api/provinces', { credentials: 'same-origin' });
            var pRows = await pRes.json();
            provinces = Array.isArray(pRows) ? pRows : [];
        } catch (e) { provinces = []; }
        paintClubNow(document.getElementById('ssa-edit-club-now'), { code: data.club || '', name: data.club_name || '' });
        paintProvNow(document.getElementById('ssa-edit-prov-now'), data.province || '', provinces);
        wireClubFuzzy(
            document.getElementById('ssa-edit-club'),
            document.getElementById('ssa-edit-prov'),
            document.getElementById('ssa-edit-club-list'),
            document.getElementById('ssa-edit-club-now'),
            document.getElementById('ssa-edit-prov-now'),
            provinces
        );
        var dobEl = document.getElementById('ssa-edit-dob');
        var dobHint = document.getElementById('ssa-edit-dob-hint');
        if (data.date_of_birth) dobEl.value = data.date_of_birth;
        if (data.year_of_birth && !data.date_of_birth) {
            dobHint.textContent = 'Year of birth on file: ' + data.year_of_birth + '. Add the full date if you know it.';
        } else {
            dobHint.textContent = 'Used for age groups and youth rankings.';
        }
        var rel = data.relationship || 'self';
        document.getElementById('ssa-edit-rel').value = rel;
        document.getElementById('ssa-edit-consent').checked = !!data.consent_ok;
        function syncConsent() {
            var r = document.getElementById('ssa-edit-rel').value;
            document.getElementById('ssa-edit-consent-wrap').style.display = r === 'self' ? 'none' : 'block';
        }
        syncConsent();
        document.getElementById('ssa-edit-rel').addEventListener('change', syncConsent);
        var crop = null;
        if (window.SSAAvatarCrop) {
            crop = window.SSAAvatarCrop.mount(document.getElementById('ssa-edit-av'), {
                defaultSrc: '/assets/avatars/default-youth.png'
            });
            if (data.avatar_url) crop.setSrc(data.avatar_url, !!data.has_custom_avatar);
        }
        wireSkipperDrop();
        ov.querySelectorAll('.ssa-edit-qual').forEach(function (el) {
            if (String(el.value || '').indexOf('SKIPPER') !== 0) return;
            el.addEventListener('change', function () {
                var life = el.parentNode && el.parentNode.querySelector('.ssa-edit-qual-life');
                if (life) life.hidden = !(el.checked && el.value === 'SKIPPER_RESCUE');
            });
        });
        ov.addEventListener('click', function (e) { if (e.target === ov) close(); });
        document.getElementById('ssa-edit-cancel').addEventListener('click', close);
        document.getElementById('ssa-edit-card').addEventListener('submit', async function (e) {
            e.preventDefault();
            var err = document.getElementById('ssa-edit-err');
            err.style.display = 'none';
            var email = document.getElementById('ssa-edit-email').value.trim();
            var wa = document.getElementById('ssa-edit-wa').value.replace(/\D/g, '');
            var pwOldEl = document.getElementById('ssa-edit-pw-old');
            var pwEl = document.getElementById('ssa-edit-pw');
            var pw2El = document.getElementById('ssa-edit-pw2');
            var pwOld = pwOldEl ? pwOldEl.value : '';
            var pw = pwEl ? pwEl.value : '';
            var pw2 = pw2El ? pw2El.value : '';
            var relationship = document.getElementById('ssa-edit-rel').value;
            var consent = document.getElementById('ssa-edit-consent').checked;
            var dob = document.getElementById('ssa-edit-dob').value || '';
            if (!asAdmin && (!email || email.indexOf('@') < 0)) { err.textContent = 'Please enter a valid email address'; err.style.display = 'block'; return; }
            if (asAdmin && email && email.indexOf('@') < 0) { err.textContent = 'Please enter a valid email address'; err.style.display = 'block'; return; }
            if (wa && wa.length !== 10) { err.textContent = 'WhatsApp number must be 10 digits'; err.style.display = 'block'; return; }
            if (!asAdmin && !dob) { err.textContent = 'Date of birth is required'; err.style.display = 'block'; return; }
            if (pw) {
                if (!pwOld && data.has_password !== false) {
                    err.textContent = 'Enter your current password to set a new one'; err.style.display = 'block'; return;
                }
                if (pw.length < 7 || !/[A-Z]/.test(pw) || !/[0-9]/.test(pw) || !/[#@!$%^&*()_+\-=[\]{};':"\\|,.<>/?]/.test(pw)) {
                    err.textContent = 'New password does not meet requirements'; err.style.display = 'block'; return;
                }
                if (pw !== pw2) { err.textContent = 'New passwords do not match'; err.style.display = 'block'; return; }
            }
            if (relationship !== 'self' && !consent) {
                err.textContent = 'Consent is required to manage this profile'; err.style.display = 'block'; return;
            }
            var picked = [];
            ov.querySelectorAll('.ssa-edit-qual:checked').forEach(function (el) { picked.push(el.value); });
            var skipFile = document.getElementById('ssa-edit-skipper-file');
            if (skipFile && skipFile.files && skipFile.files[0]) {
                var sfd = new FormData();
                sfd.append('file', skipFile.files[0], skipFile.files[0].name || 'skipper-cert');
                var skipRes = await fetch(skipperPost, { method: 'POST', credentials: 'include', body: sfd });
                var skipData = await skipRes.json().catch(function () { return {}; });
                if (!skipRes.ok || skipData.error) {
                    err.textContent = skipData.error || 'Could not upload skipper certificate';
                    err.style.display = 'block';
                    return;
                }
            }
            var saveRes = await fetch(accountPost, {
                method: 'POST',
                    credentials: 'include',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    first_name: data.first_name || '',
                    last_name: data.last_name || '',
                    email: email,
                    whatsapp: wa,
                    current_password: pwOld || '',
                    password: pw || '',
                    relationship: relationship,
                    consent_ok: consent,
                    date_of_birth: dob,
                    club: document.getElementById('ssa-edit-club').value.trim(),
                    socials: {
                        facebook: document.getElementById('ssa-edit-fb').value.trim(),
                        instagram: document.getElementById('ssa-edit-ig').value.trim(),
                        tiktok: document.getElementById('ssa-edit-tt').value.trim(),
                        youtube: document.getElementById('ssa-edit-yt').value.trim(),
                        website: document.getElementById('ssa-edit-web').value.trim()
                    },
                    qualifications: picked
                })
            });
            var saveData = await saveRes.json().catch(function () { return {}; });
            if (!saveRes.ok || saveData.error) {
                err.textContent = saveData.error || 'Could not save';
                err.style.display = 'block';
                return;
            }
            if (crop && crop.hasCustom()) {
                var blob = await crop.getBlob();
                if (blob) {
                    var fd = new FormData();
                    fd.append('file', blob, 'avatar.png');
                    var avRes = await fetch(avatarPost, { method: 'POST', credentials: 'include', body: fd });
                    var avData = await avRes.json().catch(function () { return {}; });
                    if (!avRes.ok || avData.error) {
                        err.textContent = avData.error || 'Saved details, but photo failed';
                        err.style.display = 'block';
                        return;
                    }
                }
            } else if (crop && data.has_custom_avatar && !crop.hasCustom()) {
                await fetch(avatarDel, { method: 'DELETE', credentials: 'include' });
            }
            close();
            window.location.reload();
        });
        var skipRm = document.getElementById('ssa-edit-skipper-remove');
        if (skipRm) {
            skipRm.addEventListener('click', async function () {
                var r = await fetch(skipperDel, { method: 'DELETE', credentials: 'include' });
                var d = await r.json().catch(function () { return {}; });
                if (!r.ok || d.error) {
                    var err = document.getElementById('ssa-edit-err');
                    err.textContent = d.error || 'Could not remove skipper file';
                    err.style.display = 'block';
                    return;
                }
                close();
                window.location.reload();
            });
        }
    }

    window.SSAProfileEdit = { open: open, close: close };
})();
