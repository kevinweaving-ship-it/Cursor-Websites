/* SailingSA avatar circle cropper — signup + profile edit */
(function () {
    if (window.SSAAvatarCrop) return;

    var CSS = [
        '.ssa-avcrop{margin:0 0 10px;padding:0;text-align:center}',
        '.ssa-avcrop-stage{position:relative;width:168px;height:168px;margin:0 auto 8px;padding:0;border-radius:999px;overflow:hidden;background:#eef4fb;border:2px solid #001f3f;touch-action:none;cursor:grab;box-sizing:border-box}',
        '.ssa-avcrop-stage.is-drag{cursor:grabbing}',
        '.ssa-avcrop-stage img{position:absolute;left:0;top:0;margin:0;padding:0;max-width:none;border:0;user-select:none;pointer-events:none;transform-origin:0 0}',
        '.ssa-avcrop-hint{margin:0 0 6px;padding:0;color:#475569;font-size:11px;line-height:1.3}',
        '.ssa-avcrop-actions{display:flex;flex-wrap:wrap;justify-content:center;gap:6px;margin:0}',
        '.ssa-avcrop-actions button,.ssa-avcrop-actions label{margin:0;padding:6px 10px;border:1px solid #001f3f;border-radius:8px;background:#fff;color:#001f3f;font-size:12px;font-weight:700;cursor:pointer;line-height:1.2}',
        '.ssa-avcrop-actions input[type=file]{position:absolute;width:0;height:0;opacity:0;overflow:hidden}'
    ].join('');

    function injectCss() {
        if (document.getElementById('ssa-avcrop-css')) return;
        var st = document.createElement('style');
        st.id = 'ssa-avcrop-css';
        st.textContent = CSS;
        document.head.appendChild(st);
    }

    function clampCover(nw, nh, s, tx, ty, box) {
        var w = nw * s, h = nh * s;
        if (w < box) { s = box / nw; w = box; h = nh * s; }
        if (h < box) { s = box / nh; w = nw * s; h = box; }
        if (tx > 0) tx = 0;
        if (ty > 0) ty = 0;
        if (tx + w < box) tx = box - w;
        if (ty + h < box) ty = box - h;
        return { s: s, tx: tx, ty: ty };
    }

    window.SSAAvatarCrop = {
        mount: function (root, opts) {
            opts = opts || {};
            injectCss();
            var box = 168;
            var defaultSrc = opts.defaultSrc || '/assets/avatars/default-youth.png';
            root.innerHTML =
                '<div class="ssa-avcrop">' +
                '<div class="ssa-avcrop-stage" tabindex="0"><img alt="Avatar preview" draggable="false"></div>' +
                '<p class="ssa-avcrop-hint">Optional. Leave default, or add a photo — drag to move, pinch/scroll to zoom. Circle is the saved crop.</p>' +
                '<div class="ssa-avcrop-actions">' +
                '<label>Choose photo<input type="file" accept="image/*"></label>' +
                '<button type="button" data-av-default>Use default</button>' +
                '</div></div>';
            var stage = root.querySelector('.ssa-avcrop-stage');
            var img = stage.querySelector('img');
            var fileInp = root.querySelector('input[type=file]');
            var st = { s: 1, tx: 0, ty: 0, custom: false, nw: 1, nh: 1, src: defaultSrc };

            function apply() {
                img.style.transform = 'translate(' + st.tx + 'px,' + st.ty + 'px) scale(' + st.s + ')';
            }
            function fitCover() {
                st.nw = img.naturalWidth || 1;
                st.nh = img.naturalHeight || 1;
                st.s = Math.max(box / st.nw, box / st.nh);
                st.tx = (box - st.nw * st.s) / 2;
                st.ty = (box - st.nh * st.s) / 2;
                var c = clampCover(st.nw, st.nh, st.s, st.tx, st.ty, box);
                st.s = c.s; st.tx = c.tx; st.ty = c.ty;
                apply();
            }
            function setSrc(url, isCustom) {
                st.custom = !!isCustom;
                st.src = url;
                img.onload = fitCover;
                img.src = url;
            }
            function loadFile(file) {
                if (!file || !file.type || file.type.indexOf('image/') !== 0) return;
                var url = URL.createObjectURL(file);
                setSrc(url, true);
            }

            setSrc(defaultSrc, false);

            fileInp.addEventListener('change', function () {
                if (fileInp.files && fileInp.files[0]) loadFile(fileInp.files[0]);
                fileInp.value = '';
            });
            root.querySelector('[data-av-default]').addEventListener('click', function () {
                setSrc(defaultSrc, false);
            });

            ;['dragenter', 'dragover'].forEach(function (ev) {
                stage.addEventListener(ev, function (e) { e.preventDefault(); e.dataTransfer.dropEffect = 'copy'; });
            });
            stage.addEventListener('drop', function (e) {
                e.preventDefault();
                var f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
                if (f) loadFile(f);
            });

            var drag = null;
            stage.addEventListener('pointerdown', function (e) {
                if (!st.custom && e.pointerType === 'mouse' && e.button !== 0) return;
                drag = { x: e.clientX, y: e.clientY, tx: st.tx, ty: st.ty };
                stage.classList.add('is-drag');
                try { stage.setPointerCapture(e.pointerId); } catch (_) {}
            });
            stage.addEventListener('pointermove', function (e) {
                if (!drag) return;
                var nx = drag.tx + (e.clientX - drag.x);
                var ny = drag.ty + (e.clientY - drag.y);
                var c = clampCover(st.nw, st.nh, st.s, nx, ny, box);
                st.tx = c.tx; st.ty = c.ty; st.s = c.s;
                apply();
            });
            function endDrag() { drag = null; stage.classList.remove('is-drag'); }
            stage.addEventListener('pointerup', endDrag);
            stage.addEventListener('pointercancel', endDrag);

            stage.addEventListener('wheel', function (e) {
                e.preventDefault();
                var factor = e.deltaY < 0 ? 1.08 : 0.92;
                var ns = st.s * factor;
                var cx = box / 2, cy = box / 2;
                var tx2 = cx - (cx - st.tx) * (ns / st.s);
                var ty2 = cy - (cy - st.ty) * (ns / st.s);
                var c = clampCover(st.nw, st.nh, ns, tx2, ty2, box);
                st.s = c.s; st.tx = c.tx; st.ty = c.ty;
                if (st.src && st.src !== defaultSrc) st.custom = true;
                apply();
            }, { passive: false });

            var pinch = null;
            stage.addEventListener('touchstart', function (e) {
                if (e.touches.length === 2) {
                    var a = e.touches[0], b = e.touches[1];
                    var dist = Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY);
                    pinch = { dist: dist, s: st.s, tx: st.tx, ty: st.ty };
                }
            }, { passive: true });
            stage.addEventListener('touchmove', function (e) {
                if (!pinch || e.touches.length !== 2) return;
                e.preventDefault();
                var a = e.touches[0], b = e.touches[1];
                var dist = Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY);
                var ns = pinch.s * (dist / (pinch.dist || 1));
                var cx = box / 2, cy = box / 2;
                var tx2 = cx - (cx - pinch.tx) * (ns / pinch.s);
                var ty2 = cy - (cy - pinch.ty) * (ns / pinch.s);
                var c = clampCover(st.nw, st.nh, ns, tx2, ty2, box);
                st.s = c.s; st.tx = c.tx; st.ty = c.ty;
                st.custom = true;
                apply();
            }, { passive: false });
            stage.addEventListener('touchend', function () { pinch = null; });

            return {
                hasCustom: function () { return !!st.custom; },
                setSrc: setSrc,
                loadFile: loadFile,
                resetDefault: function () { setSrc(defaultSrc, false); },
                getBlob: function () {
                    return new Promise(function (resolve) {
                        var out = 400;
                        var r = out / box;
                        var c = document.createElement('canvas');
                        c.width = out; c.height = out;
                        var ctx = c.getContext('2d');
                        ctx.fillStyle = '#eef4fb';
                        ctx.fillRect(0, 0, out, out);
                        ctx.setTransform(st.s * r, 0, 0, st.s * r, st.tx * r, st.ty * r);
                        ctx.drawImage(img, 0, 0);
                        c.toBlob(function (blob) { resolve(blob); }, 'image/png');
                    });
                }
            };
        }
    };
})();
