/* HMYC Nationals: name entry and corrections within each standard fleet table. */
(() => {
  "use strict";
  if (!document.getElementById("hmyc-nationals-entry-enabled")) return;
  const rid = "2026-11-14-hmyc-flying-fifteen-soling-nationals";
  const endpoint = "/api/club/hmyc-joint-nationals/entries";
  const byName = new Intl.Collator("en-ZA", { sensitivity: "base", numeric: true });
  const el = (tag, attrs, text) => {
    const node = document.createElement(tag);
    Object.entries(attrs || {}).forEach(([k, v]) => node.setAttribute(k, v));
    if (text) node.textContent = text;
    return node;
  };
  const mobile = matchMedia("(max-width:480px)");
  const style = el("style");
  style.textContent = `
    .hmyc-nats-entry-row td{vertical-align:middle!important;padding:2px 4px!important}
    .hmyc-nats-entry-row input.hmyc-nats-input{display:block;width:100%;min-width:0;max-width:100%;height:28px;margin:0;padding:0 5px;box-sizing:border-box;font:inherit;font-size:14px;border:1px solid #aab6ca;border-radius:4px;background:#fff;color:#142344}
    .hmyc-nats-entry-row input.hmyc-nats-sail{width:4.8rem;margin-inline:auto}
    .hmyc-nats-entry-row .hmyc-nats-crew,.hmyc-nats-entry-row form{display:flex;gap:3px;align-items:center;min-width:0;margin:0}
    .hmyc-nats-entry-row .hmyc-nats-crew input{flex:1 1 0}
    .fleet-results-table .hmyc-nats-btn{display:inline-block;min-height:27px;min-width:30px;margin:0;padding:1px 4px;border:1px solid #aab6ca;border-radius:4px;background:#eaf0fc;color:#142344;font:600 11px/1.1 system-ui,sans-serif;white-space:nowrap;cursor:pointer}
    .fleet-results-table .rank-col [data-nats-actions] > .hmyc-nats-btn{pointer-events:auto!important}
    .fleet-results-table .hmyc-nats-btn[hidden],.hmyc-nats-popup[hidden]{display:none!important}
    .hmyc-nats-entry-row .hmyc-nats-line{display:grid;grid-template-columns:minmax(34px,.58fr) minmax(48px,.72fr) minmax(0,1fr) minmax(0,1fr) auto;gap:4px;align-items:center;box-sizing:border-box;max-width:100%}
    .hmyc-nats-entry-row .hmyc-nats-line[data-soling]{grid-template-columns:minmax(34px,.58fr) minmax(48px,.72fr) repeat(3,minmax(0,1fr)) auto}
    .hmyc-nats-entry-row .hmyc-nats-line input{width:100%;margin:0;font-size:16px;padding:0 3px}
    .hmyc-nats-entry-row .hmyc-nats-line form{gap:2px}
    .hmyc-nats-popup{position:fixed;z-index:10020;overflow:auto;overscroll-behavior:contain;box-sizing:border-box;border:1px solid #7d8daa;border-radius:5px;background:#fff;color:#142344;box-shadow:0 4px 12px #17254033;padding:3px;font:14px/1.25 system-ui,sans-serif}
    .hmyc-nats-popup button{display:block;width:100%;border:0;border-radius:3px;text-align:left;padding:6px;color:inherit;background:white;font:inherit;cursor:pointer}
    .hmyc-nats-popup button:is(:hover,[aria-selected=true]){background:#e7efff}
    .hmyc-nats-popup small{display:block;color:#53627b;font-size:11px}
    .hmyc-nats-entry-row .hmyc-nats-club-chip{display:inline-flex;align-items:center;justify-content:center;gap:2px;max-width:100%;padding:1px 3px;font-size:10px}
    .hmyc-nats-club-chip img,.hmyc-nats-popup img{object-fit:contain;flex:0 0 14px}
    .hmyc-nats-club-chip span{border-left:1px solid #aab6ca;padding-left:2px;overflow:hidden;text-overflow:ellipsis}
    .hmyc-nats-popup [aria-label=Clubs] button{display:flex;align-items:center;gap:5px}
    .hmyc-nats-popup input[type=search]{position:sticky;top:0;display:block;width:100%;box-sizing:border-box;font-size:16px;padding:4px;border:1px solid #7d8daa;border-radius:4px;background:white}
    .hmyc-nats-popup [role=status]{display:block;padding:5px}
  `;
  document.head.appendChild(style);
  let nextPicker = 0;
  function sailorPicker(cell, label, idKey, nameKey, formId, onChoose) {
    const popupId = formId + "-names-" + (++nextPicker);
    const input = el("input", {type:"text", class:"hmyc-nats-input", autocomplete:"off", maxlength:"80", placeholder:label,
      "aria-label":label + " name", role:"combobox", "aria-autocomplete":"list", "aria-expanded":"false", "aria-controls":popupId, form:formId});
    const popup = el("div", {class:"hmyc-nats-popup", id:popupId, role:"listbox", "aria-label":label + " matches"});
    popup.hidden = true;
    document.body.appendChild(popup);
    cell.appendChild(input);
    let timer, controller, selected = null, generation = 0, index = -1, options = [];
    function place() {
      if (popup.hidden) return;
      const r = input.getBoundingClientRect();
      const vp = window.visualViewport;
      const left = vp ? vp.offsetLeft : 0;
      const top = vp ? vp.offsetTop : 0;
      const width = vp ? vp.width : document.documentElement.clientWidth;
      const height = vp ? vp.height : document.documentElement.clientHeight;
      const w = Math.min(Math.max(r.width,220),width-12);
      popup.style.width = w + "px";
      popup.style.left = Math.max(left+6,Math.min(r.left,left+width-w-6)) + "px";
      const below = top+height-r.bottom-8;
      const above = r.top-top-8;
      const up = below<100 && above>below;
      const cap = Math.min(220,Math.max(40,up?above:below));
      popup.style.maxHeight = cap+"px";
      popup.style.top = Math.max(top+4,up ? r.top-Math.min(popup.scrollHeight,cap)-4 : r.bottom+4)+"px";
    }
    function close() {
      generation++;
      clearTimeout(timer);
      if (controller) controller.abort();
      popup.hidden = true;
      input.setAttribute("aria-expanded","false");
      input.removeAttribute("aria-activedescendant");
      index = -1;
    }
    function set(id, name) {
      close();
      input.value = name || "";
      selected = name ? (id ? {id:String(id)} : {name}) : null;
    }
    function show(items, message) {
      popup.replaceChildren();
      options=[];
      index=-1;
      input.removeAttribute("aria-activedescendant");
      if (message) popup.appendChild(el("span",{role:"status"},message));
      items.forEach((item,i) => {
        const option=el("button",{type:"button",id:popupId+"-"+i,role:"option","aria-selected":"false"},item.id?item.name:"Add name");
        if (item.id) option.appendChild(el("small",{},[item.club,"SAS "+item.id].filter(Boolean).join(" · ")));
        option.addEventListener("mousedown",e=>e.preventDefault());
        option.addEventListener("click",()=>{set(item.id,item.name);if(onChoose)onChoose(item);input.focus()});
        popup.appendChild(option);
        options.push(option);
      });
      popup.hidden=false;
      input.setAttribute("aria-expanded","true");
      place();
    }
    input.addEventListener("input", () => {
      close();
      selected=null;
      const q=input.value.trim();
      if (q.length<2) return;
      const request=generation;
      timer=setTimeout(async()=>{
        controller=new AbortController();
        try {
          const r=await fetch("/api/search?"+new URLSearchParams({q,limit:"30",hub:"1"}),{credentials:"same-origin",signal:controller.signal});
          if (!r.ok) throw Error();
          const data=await r.json();
          if (!Array.isArray(data)) throw Error();
          if (request!==generation) return;
          const seen=new Map();
          for (const person of data) {
            const id=String(person.sas_id||"").trim();
            if (!/^\d+$/.test(id)||seen.has(id)) continue;
            const name=[person.first_names,person.surname].filter(Boolean).join(" ").trim();
            if (name) seen.set(id,{id,name,club:person.club,surname:person.surname||name});
          }
          const found=[...seen.values()].sort((a,b)=>byName.compare(a.surname,b.surname)||byName.compare(a.name,b.name)||byName.compare(a.id,b.id));
          show(found.length?found:[{name:q}],found.length?"":"No matching SAS sailor");
        } catch(err) {
          if (err.name!=="AbortError"&&request===generation) show([],"Search unavailable — type to retry");
        }
      },180);
    });
    input.addEventListener("keydown", e=>{
      if (e.key==="Escape"){close();return}
      if (popup.hidden) return;
      if (e.key==="Enter") {
        e.preventDefault();
        if (index>=0) options[index].click();
      } else if ((e.key==="ArrowDown"||e.key==="ArrowUp")&&options.length) {
        e.preventDefault();
        index=index<0?(e.key==="ArrowDown"?0:options.length-1):(index+(e.key==="ArrowDown"?1:options.length-1))%options.length;
        options.forEach((item,i)=>item.setAttribute("aria-selected",String(i===index)));
        input.setAttribute("aria-activedescendant",options[index].id);
        options[index].scrollIntoView({block:"nearest"});
      }
    });
    input.addEventListener("focusout", e=>{if(!popup.contains(e.relatedTarget)) close()});
    document.addEventListener("pointerdown", e=>{if(e.target!==input&&!popup.contains(e.target))close()});
    window.addEventListener("resize",place);
    window.addEventListener("scroll",place,true);
    if (window.visualViewport) {
      window.visualViewport.addEventListener("resize",place);
      window.visualViewport.addEventListener("scroll",place);
    }
    return {
      input, focus:()=>input.focus(),
      copy(body) {
        if (input.value.trim()&&!selected) throw Error("Select "+label.toLowerCase()+", or use Add name when there is no match.");
        if (selected) body[selected.id?idKey:nameKey]=selected.id||selected.name;
      },
      load(row){set(row&&row[idKey],row&&row[nameKey])}
    };
  }
  function clubPicker(cell, clubs) {
    const chip=el("button",{type:"button",class:"hmyc-nats-btn hmyc-nats-club-chip","aria-label":"Choose club","aria-expanded":"false"},"Club");
    const popup=el("div",{class:"hmyc-nats-popup",role:"dialog","aria-label":"Search clubs"});
    const search=el("input",{type:"search",placeholder:"Club name or code","aria-label":"Search club name or code",autocomplete:"off"});
    const list=el("div",{role:"listbox","aria-label":"Clubs"});
    popup.hidden=true;
    popup.append(search,list);
    document.body.appendChild(popup);
    cell.appendChild(chip);
    let choice=null, manual=false;
    const key=x=>String(x||"").trim().toUpperCase();
    const logo=(code)=>el("img",{src:"/api/club-logo/"+encodeURIComponent(code),alt:"",width:"14",height:"14"});
    function close(){popup.hidden=true;chip.setAttribute("aria-expanded","false")}
    function set(club,override){
      choice=club||null;
      if(override!==undefined)manual=override;
      chip.replaceChildren();
      if(choice)chip.append(logo(choice.code),el("span",{},choice.code));
      else chip.textContent="Club";
      chip.setAttribute("aria-label",choice?"Change club: "+choice.code:"Choose club");
    }
    function paint(){
      const q=key(search.value);
      const matches=clubs.filter(c=>!q||key(c.code).includes(q)||key(c.name).includes(q)).slice(0,24);
      list.replaceChildren();
      for(const c of matches){
        const option=el("button",{type:"button",role:"option","aria-selected":String(choice?.id===c.id)});
        option.append(logo(c.code),el("span",{},c.code+" | "+c.name));
        option.addEventListener("click",()=>{set(c,true);close();chip.focus()});
        list.appendChild(option);
      }
      if(!matches.length)list.appendChild(el("span",{role:"status"},"No matching club"));
      const clear=el("button",{type:"button"},"No club");
      clear.addEventListener("click",()=>{set(null,true);close();chip.focus()});
      list.appendChild(clear);
    }
    chip.addEventListener("click",()=>{
      if(!popup.hidden){close();return}
      const r=chip.getBoundingClientRect(),vp=window.visualViewport;
      const w=vp?vp.width:document.documentElement.clientWidth, h=vp?vp.height:document.documentElement.clientHeight;
      const left=vp?vp.offsetLeft:0,top=vp?vp.offsetTop:0;
      const pw=Math.min(270,w-12),below=top+h-r.bottom-8,above=r.top-top-8;
      popup.style.width=pw+"px";
      popup.style.left=Math.max(left+6,Math.min(r.left,left+w-pw-6))+"px";
      popup.style.maxHeight=Math.min(230,Math.max(60,Math.max(below,above)))+"px";
      popup.style.top=Math.max(top+4,below<130&&above>below?r.top-Math.min(230,above)-4:r.bottom+4)+"px";
      search.value="";
      paint();
      popup.hidden=false;
      chip.setAttribute("aria-expanded","true");
      search.focus();
    });
    search.addEventListener("input",paint);
    popup.addEventListener("keydown",e=>{if(e.key==="Escape"){close();chip.focus()}});
    document.addEventListener("pointerdown",e=>{if(!chip.contains(e.target)&&!popup.contains(e.target))close()});
    return {chip,
      suggest(code){if(manual)return;set(clubs.find(c=>key(c.code)===key(code)))},
      load(entry){set(clubs.find(c=>c.id===Number(entry?.club_id)||key(c.code)===key(entry?.club_code)),!!entry)},
      copy(body){if(choice||manual)body.club_id=choice?.id??null}
    };
  }
  function mount(table, classId, entries, clubs) {
    const head = table.tHead && table.tHead.rows[table.tHead.rows.length - 1];
    if (!head) return;
    const labels = Array.from(head.cells,x=>x.textContent.trim().toLowerCase());
    const ix = name=>labels.indexOf(name);
    if (["rank","sail no","club","helm","crew","nett"].some(n=>ix(n)<0)) return;
    const body = table.tBodies[0] || table.createTBody();
    const original = Array.from(body.rows);
    const row = body.insertRow(0);
    row.className = "hmyc-nats-entry-row";
    const cells = labels.map(()=>row.insertCell());
    const formId = "hmyc-nats-entry-" + classId;
    const form = el("form",{id:formId});
    const sail = el("input",{type:"text",class:"hmyc-nats-input hmyc-nats-sail",maxlength:"24",required:"",autocomplete:"off",
      placeholder:"Sail", "aria-label":"Sail number",form:formId});
    const crewGroup=el("div",{class:"hmyc-nats-crew"});
    const club=clubPicker(cells[ix("club")],clubs);
    const helm=sailorPicker(cells[ix("helm")],"Helm","sas_id","helm_name",formId,item=>club.suggest(item.club));
    const crew=sailorPicker(crewGroup,"Crew","crew_sas_id","crew_name",formId);
    const crew2=classId===69?sailorPicker(crewGroup,"Crew 2","crew2_sas_id","crew2_name",formId):null;
    const submit=el("button",{type:"submit",class:"hmyc-nats-btn","aria-label":"Add entry"},"Add");
    const cancel=el("button",{type:"button",class:"hmyc-nats-btn","aria-label":"Cancel edit"},"×");
    cancel.hidden=true;
    form.append(submit,cancel);
    const mobileCell=el("td",{colspan:String(labels.length)});
    const line=el("div",{class:"hmyc-nats-line"});
    if (crew2) line.setAttribute("data-soling","");
    mobileCell.appendChild(line);
    const wrapper=table.closest(".table-wrapper")||table.parentElement;
    function sizeLine(){
      if (!mobile.matches) return;
      const left=Math.max(0,wrapper.getBoundingClientRect().left);
      const width=Math.min(wrapper.clientWidth,document.documentElement.clientWidth-left-6);
      line.style.width=Math.max(0,width-10)+"px";
    }
    function layout(){
      if (mobile.matches) {
        line.append(sail,club.chip,helm.input,crew.input);
        if (crew2) line.appendChild(crew2.input);
        line.appendChild(form);
        row.replaceChildren(mobileCell);
        sizeLine();
      } else {
        cells[ix("sail no")].appendChild(sail);
        cells[ix("club")].appendChild(club.chip);
        cells[ix("helm")].appendChild(helm.input);
        crewGroup.appendChild(crew.input);
        if (crew2) crewGroup.appendChild(crew2.input);
        cells[ix("crew")].appendChild(crewGroup);
        cells[ix("nett")].appendChild(form);
        row.replaceChildren(...cells);
      }
    }
    mobile.addEventListener("change",layout);
    if (window.ResizeObserver) new ResizeObserver(sizeLine).observe(wrapper);
    layout();
    const statusRow = body.insertRow(1);
    statusRow.hidden=true;
    const status = statusRow.insertCell();
    status.colSpan=labels.length;
    status.setAttribute("role","status");
    status.setAttribute("aria-live","polite");
    let editing=null;
    function message(text) { status.textContent=text; statusRow.hidden=!text; }
    function edit(entry) {
      editing=entry;
      sail.value=entry ? entry.sail_number : "";
      club.load(entry); helm.load(entry); crew.load(entry); if (crew2) crew2.load(entry);
      submit.textContent=entry ? "Save" : "Add";
      submit.setAttribute("aria-label",entry?"Save names":"Add entry");
      cancel.hidden=!entry;
      message("");
      if (entry) {
        row.scrollIntoView({block:"nearest",inline:"nearest"});
        helm.input.focus({preventScroll:true});
      } else sail.focus();
    }
    cancel.addEventListener("click",()=>edit(null));
    for (const r of original) {
      const entry=entries.get(String(r.dataset.resultId||""));
      if (!entry || Number(entry.class_id)!==classId || !r.cells[ix("rank")]) continue;
      const button=el("button",{type:"button",class:"hmyc-nats-btn","data-nats-edit":"","aria-label":"Edit names for sail " + entry.sail_number},"Edit");
      button.addEventListener("click",()=>edit(entry));
      const remove=el("button",{type:"button",class:"hmyc-nats-btn","aria-label":"Delete sail " + entry.sail_number},"Del");
      remove.addEventListener("click",async()=>{
        if (table.querySelector(".club-score-input--saving,.club-score-input[data-dirty='1']")) {
          message("Save or clear the pending race score first."); return;
        }
        if (!window.confirm("Delete the entry for sail " + entry.sail_number + "? Scored entries cannot be deleted.")) return;
        remove.disabled=true;
        try {
          const response=await fetch("/api/club/regattas/"+rid+"/entries/"+encodeURIComponent(entry.result_id),{
            method:"DELETE",credentials:"same-origin"
          });
          const data=await response.json();
          if (!response.ok || !data.ok) throw Error(typeof data.detail==="string"?data.detail:"Entry could not be deleted.");
          window.location.reload();
        } catch(err) {
          message(err.message);
          statusRow.scrollIntoView({block:"nearest",inline:"nearest"});
          remove.disabled=false;
        }
      });
      const actions=el("span",{"data-nats-actions":""});
      actions.append(button,remove);
      r.cells[ix("rank")].appendChild(actions);
    }
    form.addEventListener("submit",async e=>{
      e.preventDefault();
      if (submit.disabled) return;
      const data={class_id:classId,sail_number:sail.value.trim()};
      try {
        club.copy(data); helm.copy(data); crew.copy(data); if (crew2) crew2.copy(data);
        if (!data.sail_number || !(data.sas_id || data.helm_name)) throw Error("Enter a sail number and select or add a helm.");
      } catch (err) { message(err.message); return; }
      submit.disabled=cancel.disabled=true;
      message("Saving entry…");
      try {
        const response=await fetch(editing ? endpoint+"/"+encodeURIComponent(editing.result_id) : "/api/club/regattas/"+rid+"/entries",{
          method:editing ? "PATCH" : "POST",credentials:"same-origin",
          headers:{"Content-Type":"application/json"},body:JSON.stringify(data)
        });
        const dataOut=await response.json();
        if (!response.ok || !dataOut.ok) throw Error(typeof dataOut.detail==="string"?dataOut.detail:"Entry could not be saved.");
        window.location.reload();
      } catch (err) { message(err.message); submit.disabled=cancel.disabled=false; }
    });
  }
  fetch(endpoint,{credentials:"same-origin",cache:"no-store"}).then(async r=>{
    if (!r.ok) return;
    const data=await r.json();
    const entries=new Map((data.entries||[]).map(r=>[String(r.result_id),r]));
    for (const [suffix,id] of [["flying-15",206],["soling",69]]) {
      const table=document.querySelector('.fleet-section[data-block-id="'+rid+':'+suffix+'"] table.fleet-results-table');
      if (table) mount(table,id,entries,Array.isArray(data.clubs)?data.clubs:[]);
    }
  }).catch(()=>{});
})();

(() => {
  if (!document.getElementById("hmyc-nationals-entry-enabled")) return;
  document.querySelectorAll("[data-nats-py]").forEach(i=>{
    i.disabled=false; i.hidden=false; i.previousElementSibling.hidden=true;
  });
  document.querySelectorAll("[data-nats-py-save]").forEach(b=>{
    b.hidden=false;
    b.addEventListener("click",async()=>{
      const table=b.closest("table"), race=b.dataset.natsPySave;
      const inputs=[...table.querySelectorAll("[data-nats-py]")];
      const values=Object.fromEntries(inputs.filter(i=>i.dataset.natsPy===race).map(i=>[i.closest("tr").dataset.resultId,i.value]));
      if(inputs.some(i=>i.dataset.natsPy!==race && i.value!==i.defaultValue)){
        alert("Save or clear changes in the other race first."); return;
      }
      b.disabled=true;
      try{
        const r=await fetch("/api/club/hmyc-joint-nationals/elapsed",{method:"PATCH",credentials:"same-origin",headers:{"Content-Type":"application/json"},body:JSON.stringify({race,values})});
        const j=await r.json();
        if(!r.ok)throw Error(j.detail||"Unable to save elapsed times");
        location.reload();
      }catch(e){alert(e.message);b.disabled=false}
    });
  });
})();
