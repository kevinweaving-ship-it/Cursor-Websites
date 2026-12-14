
        (function() {
            function esc(s) { if (s == null || s === undefined) return ''; try { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'); } catch (e) { return ''; } }
            function fmtDate(iso) { if (iso == null || iso === undefined) return ''; var d = new Date(iso); return isNaN(d.getTime()) ? '' : d.toLocaleDateString('en-ZA', { timeZone: 'Africa/Johannesburg', year: 'numeric', month: 'short', day: 'numeric' }); }
            var placeholderThumb = 'data:image/svg+xml,' + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="120" height="68" viewBox="0 0 120 68"><rect fill="#e5e7eb" width="120" height="68"/><text x="60" y="36" text-anchor="middle" fill="#94a3b8" font-size="10" font-family="sans-serif">News</text></svg>');
            function renderCompactList(items, allowNoImage) {
                var h = '<div class="news-feed-compact-list">';
                for (var i = 0; i < items.length; i++) {
                    var it = items[i];
                    var image = (it && it.image) ? String(it.image).trim() : '';
                    if (!image && !allowNoImage) continue;
                    if (!image) image = placeholderThumb;
                    var rawUrl = (it && it.url) ? String(it.url).trim() : '';
                    var url = rawUrl && rawUrl.indexOf('http') === 0 ? esc(rawUrl) : '#';
                    var title = esc(it && it.title != null ? it.title : '');
                    var excerpt = esc(it && it.excerpt != null ? it.excerpt : '');
                    var source = esc(it && it.source != null ? it.source : 'News');
                    var meta = source + (it && it.published_at ? ' \u00B7 ' + (typeof it.published_at === 'string' && it.published_at.length > 10 ? fmtDate(it.published_at) : it.published_at) : '');
                    var imgSrc = (image && image.indexOf('data:') === 0) ? image : esc(image);
                    var thumb = '<div class="news-feed-compact__thumb-wrap"><img src="' + imgSrc + '" alt="" loading="lazy" onerror="this.parentElement&&(this.parentElement.innerHTML=\'\');"></div>';
                    h += '<a class="news-feed-compact-item" href="' + url + '" target="_blank" rel="noopener">' + thumb + '<div class="news-feed-compact__body"><span class="news-feed-compact__headline">' + title + '</span>' + (excerpt ? '<p class="news-feed-compact__excerpt">' + excerpt + '</p>' : '') + '<p class="news-feed-compact__meta">' + meta + '</p></div></a>';
                }
                return h + '</div>';
            }
            function loadLandingNews() {
                var el = document.getElementById('landing-news-list');
                if (!el) return;
                var apiBase = window.location.origin;
                var html = '';
                function renderRest() {
                    fetch(apiBase + '/api/news/latest').then(function(r) { return r.ok ? r.json() : []; }).then(function(data) {
                        var items = Array.isArray(data) ? data : (data && data.items) ? data.items : [];
                        var local = items.filter(function(i) { return i.category === 'local'; });
                        var intl = items.filter(function(i) { return i.category === 'international'; });
                        if (local.length > 0) html += '<h2 class="news-feed-section-header">Local News</h2>' + renderCompactList(local, false);
                        if (intl.length > 0) html += '<h2 class="news-feed-section-header">International News</h2>' + renderCompactList(intl, false);
                        el.innerHTML = html || '<p class="news-feed-empty">No news at the moment.</p>';
                        _dbg('[news] items rendered');
                    }).catch(function() { el.innerHTML = html || '<p class="news-feed-empty">No news at the moment.</p>'; });
                }
                fetch(apiBase + '/api/news/sailing-magazine').then(function(r) { return r.ok ? r.json() : []; }).then(function(data) {
                    var sailingMag = Array.isArray(data) ? data : [];
                    if (sailingMag.length > 0) {
                        html += '<h2 class="news-feed-section-header">Sailing Magazine</h2>' + renderCompactList(sailingMag, true);
                    }
                    renderRest();
                }).catch(function() { renderRest(); });
            }
            if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', loadLandingNews); else loadLandingNews();
        })();
    