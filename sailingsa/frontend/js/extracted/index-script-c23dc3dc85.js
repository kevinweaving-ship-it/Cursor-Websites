
    window.__GOLD_HEADER_CFG = {
      onLogout: async function(){ if(typeof handleLogout==="function"){try{await handleLogout();}catch(_hl){} } try{window.location.reload();}catch(_){} },
      onSignIn:  function(){ try{ return sailingHandleHeaderSignIn.apply(this, arguments); }catch(_){} },
      onSignUp:  function(){ try{ return sailingHandleHeaderSignUp.apply(this, arguments); }catch(_){} },
      logoHref:  "/",
      logoTitle: "Home – clear search and return to sailingsa.co.za"
    };
    