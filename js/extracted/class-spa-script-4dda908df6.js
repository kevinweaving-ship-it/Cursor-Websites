
        window.DEBUG_MODE = false;
        function _dbg() { if (window.DEBUG_MODE) console.log.apply(console, arguments); }
        // Set API_BASE before loading other scripts
        _dbg('[DEBUG] index.html: Setting API_BASE...');
        const currentHost = window.location.hostname;
        const currentProtocol = window.location.protocol;
        
        // README: API and frontend on same host:port (8081). Use origin.
        window.API_BASE = window.location.origin;
        
        _dbg('[DEBUG] index.html: API_BASE set to:', window.API_BASE);
        
        window.AGE_REFERENCE_YEAR = 2025;
        
        // Check for session token or sas_id in URL
        const urlParams = new URLSearchParams(window.location.search);
        const sessionToken = urlParams.get('session');
        const urlSasId = urlParams.get('sas_id') || urlParams.get('sas-id');
        
        if (sessionToken) {
            _dbg('[DEBUG] index.html: Session token found in URL, storing...');
            // Store session token in cookie and localStorage
            document.cookie = `session=${sessionToken}; path=/; max-age=${30 * 24 * 60 * 60}; SameSite=Lax`;
            localStorage.setItem('session', sessionToken);
            // Remove from URL
            window.history.replaceState({}, document.title, window.location.pathname);
            _dbg('[DEBUG] index.html: Session stored, URL cleaned');
        }
        /** SEO: canonical + title for /class/{slug} */
        function setClassPageSEO(pathname, classData) {
            var base = (window.location.origin || '').replace(/\/$/, '');
            if (!base || !pathname) return;
            var canon = base + pathname;
            var linkCanon = document.querySelector('link[rel="canonical"]');
            if (linkCanon) linkCanon.setAttribute('href', canon);
            var name = (classData && classData.class_name) ? String(classData.class_name).trim() : '';
            if (name) document.title = (name + ' – Class | SailingSA').replace(/^[^a-zA-Z0-9]+/, '');
        }
        /** SEO: set title, meta description, canonical and JSON-LD for a sailor page (client-side; SSR would be better). */
        function setSailorPageSEO(name, sas_id, slug, canonical_url) {
            if (!name) return;
            var base = (window.location.origin || '').replace(/\/$/, '');
            var canon = canonical_url || (base ? base + '/sailor/' + (slug || '') : '');
            document.title = (name + ' – Sailing Results & Regatta History | SailingSA').replace(/^[^a-zA-Z0-9]+/, '');
            var desc = document.querySelector('meta[name="description"]');
            if (desc) desc.setAttribute('content', 'Results, regattas, classes and performance history for ' + name + ' (South Africa).');
            var linkCanon = document.querySelector('link[rel="canonical"]');
            if (linkCanon && canon) linkCanon.setAttribute('href', canon);
            var ogTitle = document.querySelector('meta[property="og:title"]');
            if (ogTitle) ogTitle.setAttribute('content', document.title);
            var ogUrl = document.querySelector('meta[property="og:url"]');
            if (ogUrl && canon) ogUrl.setAttribute('content', canon);
            var existing = document.getElementById('sailor-jsonld');
            if (existing) existing.remove();
            var script = document.createElement('script');
            script.id = 'sailor-jsonld';
            script.type = 'application/ld+json';
            script.textContent = JSON.stringify({
                '@context': 'https://schema.org',
                '@type': 'Person',
                'name': name,
                'identifier': (sas_id ? 'SAS ID ' + sas_id : ''),
                'url': canon || (base + '/sailor/' + (slug || ''))
            });
            document.head.appendChild(script);
        }
        /** True when URL is /sailor/{slug} — that sailor owns the page; session must not replace it. */
        function sailingsaIsSailorProfilePath(pathname) {
            var p = (pathname || (typeof window !== 'undefined' && window.location && window.location.pathname) || '').replace(/\/+$/, '') || '/';
            return /^\/sailor\/[^/]+/.test(p);
        }
        function sailingsaSailorSlugFromPath(pathname) {
            var p = (pathname || (typeof window !== 'undefined' && window.location && window.location.pathname) || '').replace(/\/+$/, '') || '/';
            var m = p.match(/^\/sailor\/([^/]+)/);
            return m ? decodeURIComponent(m[1]) : '';
        }
        function sailingsaSidMatchesUrlSlug(sid, urlSlug) {
            if (!urlSlug) return true;
            var s = String(sid || '').trim();
            if (!s) return false;
            var slug = urlSlug.toLowerCase();
            if (s.toUpperCase().startsWith('NAME:')) return s.slice(5).toLowerCase() === slug;
            if (/^[a-z0-9]+(?:-[a-z0-9]+)+$/i.test(s) && !/^\d+$/.test(s)) return s.toLowerCase() === slug;
            return false;
        }
        async function loadSailorProfileFromPathSlug(slug) {
            if (!slug || typeof window.showSailorProfileFromResult !== 'function') return;
            window.sailingsaUrlLockedSlug = slug;
            var API = window.API_BASE || '';
            var res = await fetch(API + '/api/sailor/resolve?slug=' + encodeURIComponent(slug)).then(function(r) { return r.ok ? r.json() : null; }).catch(function() { return null; });
            if (res && res.sas_id) {
                window.showSailorProfileFromResult(res.sas_id, res.name || '', '', '');
                if (typeof setSailorPageSEO === 'function') setSailorPageSEO(res.name, res.sas_id, res.slug, res.canonical_url);
            }
        }
        window.loadSailorProfileRoute = loadSailorProfileFromPathSlug;
    