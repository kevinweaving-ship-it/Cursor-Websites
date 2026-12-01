
/* Rewire header button callbacks WITHOUT editing the package code:
     define window.__GOLD_HEADER_CFG ANYWHERE BEFORE this block
     (or override after load; last-writer-wins for each key):

       window.__GOLD_HEADER_CFG = {
         // Button clicks — return a promise for async or sync return
         onLogout:   async function(){  },
         onSignIn:   function(){  },
         onSignUp:   function(){  },
         // Left logo link overrides (applied when DOM ready; or set directly on #headerLogoLink)
         logoHref:   '/',                  // <a href= for logo
         logoTitle:  'Home – clear search and return to sailingsa.co.za'  // <a title= for logo
       };
     (session.js reads window.__GOLD_HEADER_CALL.fireLogout/fireSignIn/fireSignUp
      which are defined below and respect cfg.)
*/
(function(){
  var DEFAULTS = {
    onLogout: async function(){
      if (typeof handleLogout === 'function') { try { await handleLogout(); return; } catch(_e){} }
      try { window.location.reload(); } catch(_){}
    },
    onSignIn: function(){
      if (typeof showPopup === 'function') { try { showPopup(); return; } catch(_e){} }
      if (window.location && window.location.pathname !== '/') { try { window.location.href = '/'; } catch(_){} }
    },
    onSignUp: function(){
      if (typeof showPopup === 'function') { try { showPopup(); return; } catch(_e){} }
      if (window.location && window.location.pathname !== '/') { try { window.location.href = '/'; } catch(_){} }
    },
    logoHref: '/',
    logoTitle: 'Home – clear search and return to sailingsa.co.za'
  };
  if (typeof window.__GOLD_HEADER_CFG !== 'object' || !window.__GOLD_HEADER_CFG) window.__GOLD_HEADER_CFG = {};
  Object.keys(DEFAULTS).forEach(function(k){
    if (typeof window.__GOLD_HEADER_CFG[k] === 'undefined') window.__GOLD_HEADER_CFG[k] = DEFAULTS[k];
  });
  try {
    var applyLogoCfg = function(){
      try {
        var link = document.getElementById('headerLogoLink');
        if (link) {
          if (window.__GOLD_HEADER_CFG.logoHref) link.setAttribute('href', window.__GOLD_HEADER_CFG.logoHref);
          if (window.__GOLD_HEADER_CFG.logoTitle) link.setAttribute('title', window.__GOLD_HEADER_CFG.logoTitle);
        }
      } catch(_e){}
    };
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', applyLogoCfg, { once:true });
    } else {
      applyLogoCfg();
      setTimeout(applyLogoCfg, 80);
    }
  } catch(_logoCfgApplyOuterE) {}

  function safeFire(fn) {
    try {
      var out = fn && fn();
      if (out && typeof out.then === 'function') {
        out.catch(function(){ try{ window.location && window.location.reload && window.location.reload(); } catch(_){} });
      }
      return out;
    } catch(_err) {
      try { window.location && window.location.reload && window.location.reload(); } catch(_){}
    }
  }
  window.__GOLD_HEADER_CALL = {
    fireLogout: function(){ return safeFire(window.__GOLD_HEADER_CFG.onLogout); },
    fireSignIn: function(){ try { return safeFire(window.__GOLD_HEADER_CFG.onSignIn); } catch(_){} },
    fireSignUp: function(){ try { return safeFire(window.__GOLD_HEADER_CFG.onSignUp); } catch(_){} }
  };
})();

(function(){function boot(){try{if(typeof updateHeaderAuthStatus==="function")updateHeaderAuthStatus();}catch(e){}}
if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",boot,{once:true});else setTimeout(boot,0);
try{if(typeof window.addEventListener==="function"){window.addEventListener("pageshow",function(pse){try{if(pse&&pse.persisted){if(typeof updateHeaderAuthStatus==="function"){setTimeout(function(){try{updateHeaderAuthStatus();}catch(_x){}},0);setTimeout(function(){try{updateHeaderAuthStatus();}catch(_x){}},60);}}}catch(_ps){}},false);}}catch(_psk){}})();

(function(){
    /* Cheap header z-lock — NEVER walk document.querySelectorAll('*') or poll every 250ms.
       That path was burning main-thread CPU on / and made the gold header feel "broken". */
    var HDR_MAX_Z = 2147483647;
    var HDR_HEIGHT_PX = 80;
    var hdrSel = 'header.site-header, .site-header';
    function enforceHeader() {
        try {
            var headers = document.querySelectorAll(hdrSel);
            for (var i = 0; i < headers.length; i++) {
                var el = headers[i];
                el.style.setProperty('position', 'fixed', 'important');
                el.style.setProperty('top', '0px', 'important');
                el.style.setProperty('left', '0px', 'important');
                el.style.setProperty('right', '0px', 'important');
                el.style.setProperty('width', '100%', 'important');
                el.style.setProperty('z-index', '' + HDR_MAX_Z, 'important');
                el.style.setProperty('height', HDR_HEIGHT_PX + 'px', 'important');
                el.style.setProperty('min-height', HDR_HEIGHT_PX + 'px', 'important');
                el.style.setProperty('max-height', HDR_HEIGHT_PX + 'px', 'important');
            }
        } catch (_) {}
    }
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', enforceHeader, { once: true });
    } else {
        enforceHeader();
    }
    window.addEventListener('load', enforceHeader, { once: true, passive: true });
})();
    