
        (function() {
            var rawPath = (window.location.pathname || '/').replace(/\/+$/, '') || '/';
            var pl = rawPath.toLowerCase();
            if (pl === '/index.html' || pl === '/index' || pl === '/home') {
                window.location.replace(window.location.origin + '/' + (window.location.search || '') + (window.location.hash || ''));
                return;
            }
            var h = (window.location.hostname || '').toLowerCase();
            if (h === 'sailingsa.org.za' || h === 'www.sailingsa.org.za') {
                window.location.replace('https://sailingsa.co.za' + (window.location.pathname || '/') + (window.location.search || '') + (window.location.hash || ''));
                return;
            }
            if (window.location.protocol === 'http:' && (h === 'sailingsa.co.za' || h === 'www.sailingsa.co.za')) {
                window.location.replace('https://sailingsa.co.za' + (window.location.pathname || '/') + (window.location.search || '') + (window.location.hash || ''));
            }
        })();
        console.log("LIVE VERSION MARKER 123");
        window.SAILINGSA_HOME_URL = (function(){ var h = window.location.hostname; if (h === 'sailingsa.co.za' || h === 'www.sailingsa.co.za') return 'https://sailingsa.co.za/'; return window.location.origin + '/'; })();
        (function() {
            function purgeLandingModals() {
                try {
                    var sel = '#regatta-entry-modal,.re-modal,#regattaChoiceModal,#regattaResultSheetModal,#sailorStatsModal,#expandedViewModal';
                    document.querySelectorAll(sel).forEach(function(el) { try { el.remove(); } catch (_) {} });
                    try { document.body && document.body.classList && document.body.classList.remove('re-lock'); } catch (_) {}
                } catch (_) {}
            }
            purgeLandingModals();
            document.addEventListener('DOMContentLoaded', purgeLandingModals);
            try {
                var obs = new MutationObserver(function(muts) {
                    for (var i = 0; i < muts.length; i++) {
                        var m = muts[i];
                        if (!m.addedNodes) continue;
                        for (var j = 0; j < m.addedNodes.length; j++) {
                            var n = m.addedNodes[j];
                            if (!n || n.nodeType !== 1) continue;
                            var id = (n.id || '');
                            var cls = (n.className || '').toString();
                            if (id === 'regatta-entry-modal' || id === 'regattaChoiceModal' || id === 'regattaResultSheetModal' || id === 'sailorStatsModal' || id === 'expandedViewModal' || cls.indexOf('re-modal') !== -1) {
                                try { n.remove(); } catch (_) {}
                            }
                        }
                    }
                });
                obs.observe(document.documentElement, { childList: true, subtree: true });
            } catch (_) {}
        })();
        document.addEventListener('DOMContentLoaded', function() {
            var home = window.SAILINGSA_HOME_URL;
            var logo = document.getElementById('headerLogoLink');
            if (logo) logo.setAttribute('href', home);
            document.addEventListener('click', function(e) {
                var a = e.target && e.target.closest && e.target.closest('a.js-go-home');
                if (a) { e.preventDefault(); window.location.replace(home); }
            }, false);
        });
    