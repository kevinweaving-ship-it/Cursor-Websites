
/* ================================================================
   USER REQ: Header + its 12px gap STICKY, UNCOVERABLE, NEVER
   overlayed / covered / scrolled over.  Everything scrolls UNDER.

   PROBLEM FOUND IN REAL BROWSER PROOF TEST V39:
     CSS rule [class*=overlay i] + body>div[style*="position: fixed"]
     { z-index:2147483646 !important } LOSES against an inline-style
     <div style="position:fixed !important; z-index:2147483647 !important">
     injected by any 3rd-party script.  Specificity: inline !important
     > selector-based !important in a stylesheet.  Result: malicious/
     accidental inline overlay COULD cover header.  BAD.

   FIX: SCRIPT-LEVEL ENFORCER (impossible to win specificity against):
     - On DOMContentLoaded, find every element matching any
       modal/overlay/popup/dialog selector + every element whose
       inline style declares position:fixed / position:sticky / z-index
       >= 2147483646 and OVERLAPS the top 0-92px (header + 12px gap
       region).  FORCE inline `z-index:2147483646 !important;` via
       el.style.setProperty(...,'important') on those elements, and
       FORCE any inline header rule that would LOWER header's z-index
       back UP to header's MAX z-index:2147483647 !important.  Write
       inline → specificity HIGHEST (can't be beaten by stylesheets).
     - Add MutationObserver watching for ANY new nodes / attribute
       changes / inline style changes.  If any node arrives with
       fixed/sticky/relative+z >= 2147483646 and overlaps header
       zone 0..92 → instantly demote its inline z to 2147483646.
       If anyone tries to LOWER the header's z / position / top →
       instantly restore them inline.  Runs before next paint (microtask).
       This closes the "3rd party script injected overlay inline
       !important" escape hatch the CSS rule couldn't stop.
================================================================ */
(function(){
    var HDR_MAX_Z = 2147483647;
    var OVERLAY_MAX_Z = HDR_MAX_Z - 1;
    var HDR_HEIGHT_PX = 80;
    var GAP_PX = 12;
    var PROTECTED_TOP_PX = HDR_HEIGHT_PX + GAP_PX; // 92 → header + gap zone
    var hdrSel = 'header.site-header, .site-header, header[class*="site-header"]';

    function forEachMatch(fn) {
        // NEVER querySelectorAll('*') — freezes large pages (events-logos).
        try {
            var sel = 'header.site-header, .site-header, [style*="position"], [class*="modal" i], [class*="overlay" i], [class*="popup" i], [role="dialog" i], #popup, .popup, .modal, .overlay';
            var nodes = document.querySelectorAll(sel);
            for (var i=0; i<nodes.length; i++) fn(nodes[i]);
        } catch(_) {}
    }
    function isFixedOrStacking(el) {
        if (!el || el.nodeType !== 1) return false;
        var cs = null;
        try { cs = getComputedStyle(el); } catch(_) { return false; }
        if (!cs) return false;
        var pos = cs.position || 'static';
        var zRaw = cs.zIndex || 'auto';
        var z = (zRaw === 'auto') ? NaN : parseInt(zRaw,10);
        var hasInlineFixedSticky = false;
        try {
            var s = el.getAttribute && el.getAttribute('style');
            if (s && /position\s*:\s*(fixed|sticky)/i.test(''+s)) hasInlineFixedSticky = true;
        } catch(_) {}
        if (pos === 'fixed' || pos === 'sticky' || hasInlineFixedSticky) return true;
        if (pos === 'absolute' || pos === 'relative') {
            if (!isNaN(z) && z >= OVERLAY_MAX_Z) return true;
        }
        return false;
    }
    function overlapsProtectedTop(el) {
        if (!el) return false;
        try {
            var r = el.getBoundingClientRect();
            if (!r || (r.width === 0 && r.height === 0)) return false;
            return r.top < PROTECTED_TOP_PX && r.bottom > 0;
        } catch(_) { return false; }
    }
    function enforceHeader(el) {
        try {
            if (!el || el.nodeType !== 1) return;
            var nm = (el.nodeName||'').toLowerCase();
            var cl = (el.className && typeof el.className === 'string') ? el.className : '';
            if (nm !== 'header' && !/\bsite-header\b/i.test(cl)) return;
            el.style.setProperty('position','fixed','important');
            el.style.setProperty('top','0px','important');
            el.style.setProperty('left','0px','important');
            el.style.setProperty('right','0px','important');
            el.style.setProperty('width','100%','important');
            el.style.setProperty('z-index', ''+HDR_MAX_Z, 'important');
            el.style.setProperty('height', HDR_HEIGHT_PX+'px', 'important');
            el.style.setProperty('min-height', HDR_HEIGHT_PX+'px', 'important');
            el.style.setProperty('max-height', HDR_HEIGHT_PX+'px', 'important');
        } catch(_) {}
    }
    function demoteIfOverlap(el) {
        try {
            if (!el || el.nodeType !== 1) return;
            // Never demote the header or anything inside it.
            if (el.closest && el.closest(hdrSel)) return;
            var nm = (el.nodeName||'').toLowerCase();
            var cl = (el.className && typeof el.className === 'string') ? el.className : '';
            if (nm === 'header' || /\bsite-header\b/i.test(cl)) return;
            if (!isFixedOrStacking(el)) return;
            if (!overlapsProtectedTop(el)) return;
            // FORCE inline z-index OVERLAY_MAX_Z !important.  Inline
            // setProperty(...,'important') cannot be beaten by any
            // stylesheet rule (specificity order: inline !important wins).
            el.style.setProperty('z-index', ''+OVERLAY_MAX_Z, 'important');
        } catch(_) {}
    }
    function enforceAll() {
        // 1. Protect header inline
        var headers = document.querySelectorAll(hdrSel);
        for (var i=0; i<headers.length; i++) enforceHeader(headers[i]);
        // 2. Demote any overlay/popup/modal/dialog/fixed that overlaps top 0..92
        forEachMatch(demoteIfOverlap);
        // 3. Extra targeted selectors (class=modal/overlay/popup/role=dialog)
        try {
            var targets = document.querySelectorAll('[class*="modal" i], [class*="overlay" i], [class*="popup" i], [role="dialog" i], #popup, .popup, .modal, .overlay');
            for (var j=0; j<targets.length; j++) demoteIfOverlap(targets[j]);
        } catch(_) {}
    }
    var queued = false;
    function schedule() {
        if (queued) return;
        queued = true;
        Promise.resolve().then(function(){ queued=false; enforceAll(); })
            .catch(function(){ queued=false; try{enforceAll();}catch(_){} });
    }
    // boot
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', schedule, { once:true });
    } else {
        schedule();
    }
    window.addEventListener('load', schedule, { once:true, passive:true });
    window.addEventListener('scroll', schedule, { passive:true });
    window.addEventListener('resize', schedule, { passive:true });
    // Watch DOM mutations (new nodes / style / class / id changes) → re-enforce instantly
    try {
        if (typeof MutationObserver === 'function') {
            var mo = new MutationObserver(function(muts){
                schedule();
            });
            mo.observe(document.documentElement, {
                childList: true,
                subtree: true,
                attributes: true,
                attributeFilter: ['style','class','id','role']
            });
        }
    } catch(_) {}
    // MutationObserver + load/scroll/resize only — no 250ms poll.
})();
