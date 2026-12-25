
    /* Orphan forceGoldLoggedOutButtons removed — session.js is sole owner of #loginBox Sign Up/Login.
       Duplicate paint caused ghost buttons behind Login + bleed off page. */
    (function(){
      function _gc2(){ try{return window.__GOLD_HEADER_CFG||{};}catch(_){return {};} }
      window.__GOLD_HEADER_CALL = window.__GOLD_HEADER_CALL || {};
      window.__GOLD_HEADER_CALL.fireSignUp = function(e){
        try{var x=_gc2();if(typeof x.onSignUp==="function"){x.onSignUp(e);return;}if(typeof sailingHandleHeaderSignUp==="function"){sailingHandleHeaderSignUp(e);}}catch(_){}
      };
      window.__GOLD_HEADER_CALL.fireSignIn = function(e){
        try{var x=_gc2();if(typeof x.onSignIn==="function"){x.onSignIn(e);return;}if(typeof sailingHandleHeaderSignIn==="function"){sailingHandleHeaderSignIn(e);}}catch(_){}
      };
      window.__GOLD_HEADER_CALL.__forceGoldButtons = function(){ /* no-op: session.js owns auth buttons */ };
    })();
    