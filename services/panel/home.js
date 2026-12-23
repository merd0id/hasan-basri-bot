// Genel bakış düzeni, sabit sayfalar, kaydetme özeti, işlem geçmişi ve anlık bildirimler.
// Sunucu bu dosyayı app.js sonuna ekler. call, ask, group, press ve show önceki dosyalardan gelir.
const PINS_MAX=8;
let ui={tiles:[],cards:[],hidden:[],pins:[]},uiWait=null,uiParts={};
let historyData=null,historyScope="all",waitRun=0,knownNotices=null,seenAt=0;

// Tarayıcı depolaması kapalıysa tercih yalnızca bu oturumda geçerli olur.
const remembered=key=>{try{return localStorage.getItem(key);}catch{return null;}};
const remember=(key,value)=>{try{localStorage.setItem(key,value);}catch{/* Sayfa açıkken geçerli kalır. */}};

// Sayı kartları
function sparkline(values,title){
  const known=values.map((v,i)=>[i,v]).filter(([,v])=>v!=null);
  if(known.length<2)return null;
  const low=Math.min(...known.map(([,v])=>v)),high=Math.max(...known.map(([,v])=>v)),ns="http://www.w3.org/2000/svg";
  const at=([i,v])=>[(2+96*i/(values.length-1)).toFixed(1),(26-22*(high===low?.5:(v-low)/(high-low))).toFixed(1)];
  const svg=document.createElementNS(ns,"svg"),line=document.createElementNS(ns,"polyline"),dot=document.createElementNS(ns,"circle"),end=at(known.at(-1));
  svg.setAttribute("viewBox","0 0 100 30");svg.setAttribute("role","img");svg.setAttribute("aria-label",title);svg.classList.add("spark");
  line.setAttribute("points",known.map(p=>at(p).join()).join(" "));
  dot.setAttribute("cx",end[0]);dot.setAttribute("cy",end[1]);dot.setAttribute("r","2.4");
  svg.append(line,dot);
  return svg;
}
const total=rows=>rows.reduce((a,b)=>a+b,0);
function tileData(s){
  // Yarım kalan bugün, geçen haftayla karşılaştırmayı bozmasın.
  const full=s.activity.slice(0,-1),week=n=>[full.slice(-7).map(r=>r[n]),full.slice(-14,-7).map(r=>r[n])];
  const change=(now,past)=>{
    if(!past)return now?["Geçen hafta kayıt yoktu",""]:["Değişim yok",""];
    const rate=Math.round(100*(now-past)/past);
    return rate?[(rate>0?"↑ %":"↓ %")+number.format(Math.abs(rate))+" geçen haftaya göre",rate>0?"up":"down"]:["Geçen haftayla aynı",""];
  };
  const flow=(name,word)=>{
    const rows=s.trends?.[name];
    return rows?[["Bu hafta "+total(rows.slice(-7))+", geçen hafta "+total(rows.slice(0,7))+" "+word,""],rows]:[null,[]];
  };
  const sum=(n,unit=v=>v)=>{const [now,past]=week(n);return [unit(total(now)),change(total(now),total(past)),[...past,...now]];};
  const crowd=(s.trends?.members||[]).map(v=>v||null),before=crowd.slice(0,7).findLast(v=>v),growth=before?s.members-before:null;
  const [messages,messageChange,messageRows]=sum(1),[voice,voiceChange,voiceRows]=sum(2,v=>Math.round(v/60)),[active,activeChange,activeRows]=sum(3,v=>Math.round(v/7));
  const [pendingNote,pendingRows]=flow("pending","başvuru"),[ticketNote,ticketRows]=flow("tickets","talep");
  return {
    members:[s.members,growth===null?null:growth?[(growth>0?"↑ ":"↓ ")+number.format(Math.abs(growth))+" kişi, bir haftada",growth>0?"up":"down"]:["Bir haftada değişmedi",""],crowd,"roster"],
    pending:[s.pending,pendingNote,pendingRows,"applications"],
    tickets:[s.tickets,ticketNote,ticketRows,"tickets"],
    draws:[s.draws,null,[],"draws"],
    messages:[messages,messageChange,messageRows,"stats"],
    voice:[voice,voiceChange,voiceRows,"stats"," sa"],
    active:[active,activeChange,activeRows,"stats"]
  };
}
const tileNames={members:"Toplam üye",pending:"Kayıt bekleyen",tickets:"Açık talep",draws:"Aktif çekiliş",messages:"Haftalık mesaj",voice:"Haftalık ses",active:"Günlük aktif üye"};
function drawTiles(s){
  const data=tileData(s);
  el("metrics").replaceChildren(...Object.entries(tileNames).map(([key,name])=>{
    const [value,note,rows,page,unit=""]=data[key],card=item(s.readonly?"div":"button","","metric");
    card.dataset.tile=key;
    if(!s.readonly){card.type="button";card.onclick=()=>show(page);}
    const count=item("b",value==null?"—":number.format(value)+unit);
    card.append(item("span",name),count);
    if(note)card.append(item("small",note[0],"delta "+note[1]));
    const line=sparkline(rows,name+", son 14 gün");
    if(line)card.append(line);
    return card;
  }));
}
// Kaydedilmiş sırayı ve gizlenen kartları uygula.
function drawLayout(readonly=false){
  for(const [box,rows,name] of [[el("metrics"),ui.tiles,"tile"],[el("homeCards"),ui.cards,"card"]]){
    for(const [key] of rows){const node=box.querySelector("[data-"+name+'="'+key+'"]');if(node)box.append(node);}
    for(const node of box.children)node.classList.toggle("tucked",ui.hidden.includes(node.dataset[name])||readonly&&name==="card"&&node.dataset.card!=="chart");
  }
  el("layoutOpen").hidden=readonly;
}
function saveUi(part){
  uiParts[part]=part==="hidden"||part==="pins"?ui[part]:ui[part].map(([key])=>key);
  clearTimeout(uiWait);
  uiWait=setTimeout(()=>{
    const parts=uiParts;
    uiParts={};
    guard(call("uiSave",parts));
  },500);
}
function drawLayoutRows(focus){
  const list=(part,title)=>[item("h3",title),...ui[part].map(([key,name],i)=>{
    const line=group("layoutRow",item("strong",name)),hidden=ui.hidden.includes(key);
    const move=(step,label,arrow)=>{
      const button=press(arrow,()=>{
        const rows=ui[part];
        [rows[i],rows[i+step]]=[rows[i+step],rows[i]];
        saveUi(part);drawLayout();drawLayoutRows(key+step);
      },"small");
      button.disabled=!ui[part][i+step];
      button.dataset.move=key+step;
      button.setAttribute("aria-label",name+" "+label);
      return button;
    };
    const eye=press(hidden?"Gizli":"Görünür",()=>{
      ui.hidden=hidden?ui.hidden.filter(k=>k!==key):[...ui.hidden,key];
      saveUi("hidden");drawLayout();drawLayoutRows(key);
    },"small");
    eye.dataset.move=key;
    eye.setAttribute("aria-pressed",String(!hidden));eye.setAttribute("aria-label",name+" kartını göster");
    line.classList.toggle("off",hidden);
    line.append(move(-1,"yukarı","↑"),move(1,"aşağı","↓"),eye);
    return line;
  })];
  el("layoutRows").replaceChildren(...list("tiles","Sayı kartları"),...list("cards","Bölümler"));
  if(focus){
    const button=el("layoutRows").querySelector('[data-move="'+focus+'"]');
    (button?.disabled?button.parentNode.querySelector("button:enabled"):button)?.focus();
  }
}
el("layoutOpen").onclick=()=>{drawLayoutRows();el("layout").showModal();};
el("layoutDone").onclick=()=>el("layout").close();
el("layoutReset").onclick=()=>guard(call("uiSave",{tiles:[],cards:[],hidden:[]}).then(r=>{
  clearTimeout(uiWait);uiParts={};
  ui={...r.ui,pins:ui.pins};
  drawLayout();drawLayoutRows();
}));

// Sık kullanılan sayfalar. Asıl menü düğmesinin adını, ikonunu ve sayacını kullanır.
const pageButton=page=>document.querySelector('#tabs button[data-page="'+CSS.escape(page)+'"]');
function drawPins(){
  const page=currentPage().page==="plugin"?"features":currentPage().page;
  const pins=ui.pins.map(pageButton).filter(b=>b&&!b.hidden);
  el("pinBox").hidden=!pins.length;
  el("pinRows").replaceChildren(...pins.map(source=>{
    const button=press("",()=>show(source.dataset.page)),count=source.querySelector("[data-count]");
    button.dataset.pin=source.dataset.page;
    button.setAttribute("aria-pressed",String(source.dataset.page===page));
    button.append(glyph(source.dataset.icon),pageName(source),...(count?[count.cloneNode(true)]:[]));
    return button;
  }));
  const pin=el("pinPage"),on=ui.pins.includes(page);
  pin.hidden=page==="overview"||!ui.tiles.length;
  pin.setAttribute("aria-pressed",String(on));
  pin.replaceChildren(glyph("pin"),item("span",on?"Sabitlendi":"Sabitle"));
  pin.title=on?"Menüdeki sabitlenenlerden kaldır":"Menünün üstüne sabitle";
  pin.onclick=()=>{
    if(!on&&ui.pins.length>=PINS_MAX)return say("En fazla "+PINS_MAX+" sayfa sabitleyebilirsin. Önce birini kaldır.",6);
    ui.pins=on?ui.pins.filter(p=>p!==page):[...ui.pins,page];
    saveUi("pins");drawPins();
  };
}

// Şimdi ilgilen
function paintNow(rows){
  const text=JSON.stringify(rows),box=el("nowRows");
  el("nowBox").hidden=false;
  el("nowInfo").textContent=rows.length?"":"Bekleyen iş yok";
  for(const node of box.querySelectorAll("[data-at]"))node.textContent=node.dataset.text+" "+ago(Number(node.dataset.at));
  // Değişmeyen liste yeniden çizilmez, klavye odağı yerinde kalır.
  if(box.dataset.state===text)return;
  box.dataset.state=text;
  box.replaceChildren(...rows.map(([tone,icon,title,hint,page,at])=>{
    const row=press("",()=>show(page),"nowRow"),small=item("small",hint+(at?" "+ago(at):""));
    if(at){small.dataset.at=at;small.dataset.text=hint;}
    row.dataset.tone=tone;
    row.append(mark(icon,"nowIcon"),group("grow",item("strong",title),small),item("span","→"));
    return row;
  }));
}

// Bildirimler. İstek sunucuda yeni olay bekler, oturum süresini uzatmaz.
const bellKey=name=>"hb:"+name+":"+el("dock").dataset.guild;
async function listen(){
  const run=++waitRun,rest=ms=>new Promise(done=>setTimeout(done,ms));
  while(session&&run===waitRun){
    try{await call("wait",{mark:live?.mark||"",quiet:true});await rest(1000);}
    catch{await rest(15000);}
  }
}
function paintNotices(rows){
  const fresh=knownNotices?rows.filter(([id])=>!knownNotices.has(id)):[];
  // Karara bağlanan olay listeden düşer. Bilinenler yine de saklanır, aynı olay iki kez duyurulmaz.
  knownNotices=new Set([...(knownNotices||[]),...rows.map(([id])=>id)]);
  seenAt=Math.max(seenAt,Number(remembered(bellKey("zil")))||0);
  const box=el("bellRows"),open=el("bellBox").matches(":popover-open"),unread=rows.filter(r=>r[1]>seenAt).length;
  el("bellCount").textContent=unread>9?"9+":String(unread);
  el("bellCount").hidden=!unread||open;
  el("bell").setAttribute("aria-label",unread?unread+" yeni bildirim":"Bildirimler");
  box.replaceChildren(...rows.map(([,at,icon,title,text,page])=>{
    const row=press("",()=>{el("bellBox").hidePopover();show(page);},"memberRow");
    row.classList.toggle("fresh",at>seenAt);
    row.append(mark(icon,"face"),group("grow",item("strong",title),item("small",text+" · "+ago(at))));
    return row;
  }));
  if(!rows.length)box.replaceChildren(empty("Bekleyen başvuru, talep veya mesaj bildirimi yok."));
  if(!fresh.length)return;
  const [,,,title,text,page]=fresh[0],line=title+" · "+text+(fresh.length>1?" ve "+(fresh.length-1)+" olay daha":"");
  say(line,8);
  if(document.hidden&&remembered(bellKey("masaustu"))==="1"&&window.Notification?.permission==="granted"){
    try{
      const note=new Notification("Hasan Basri",{body:line,tag:"hb-panel"});
      note.onclick=()=>{window.focus();note.close();if(session)show(page);};
    }catch{/* Bazı telefonlar sayfadan bildirim açmaya izin vermez. */}
  }
}
function paintBell(){
  const box=window.Notification,blocked=!box||box.permission==="denied";
  el("bellDesk").disabled=blocked;
  el("bellDesk").checked=!blocked&&box.permission==="granted"&&remembered(bellKey("masaustu"))==="1";
  el("bellNote").textContent=blocked?"Tarayıcın bu sayfanın bildirimlerine izin vermiyor.":"Panel başka bir sekmenin arkasındayken gösterilir. Sekme kapalıysa çalışmaz.";
}
el("bellBox").addEventListener("toggle",e=>{
  if(e.newState==="open"){paintBell();el("bellCount").hidden=true;return;}
  if(!live)return;
  seenAt=Math.max(seenAt,...live.notices.map(r=>r[1]||0));
  remember(bellKey("zil"),String(seenAt));
  paintNotices(live.notices);
});
el("bellDesk").onchange=async()=>{
  const wanted=el("bellDesk").checked;
  if(wanted&&Notification.permission!=="granted")await Notification.requestPermission();
  remember(bellKey("masaustu"),wanted&&Notification.permission==="granted"?"1":"0");
  paintBell();
};

// Kaydetmeden önce: eski ve yeni değer
const snapshots=new Map(),diffMakers={};
function caption(node){
  return [...node.childNodes].map(n=>n.nodeType===3?n.data:n.nodeType!==1||n.matches("small,input,select,textarea,button,svg")?"":caption(n)).join(" ").replace(/\s+/g," ").trim();
}
function formFields(form){
  const fields=new Map(),seen={};
  for(const f of form.elements){
    if(["button","submit","file","fieldset","output"].includes(f.type)||f.id==="arrKind"||f.type==="radio"&&!f.checked)continue;
    const legend=f.closest("fieldset")?.querySelector("legend")?.textContent,own=f.labels?.[0]&&caption(f.labels[0]);
    const label=[legend,f.type==="radio"?f.getAttribute("aria-label")||"Seçim":own||f.getAttribute("aria-label")||f.placeholder||f.name||f.id].filter(Boolean).join(" · ");
    const base=f.name||f.id||label+(f.type==="checkbox"?f.value:""),n=seen[base]=(seen[base]||0)+1;
    const value=f.type==="checkbox"?(f.checked?"Açık":"Kapalı"):f.type==="radio"?own||f.value:f.tagName==="SELECT"?f.selectedOptions[0]?.text||"":f.value;
    fields.set(base+"#"+n,{label,value,color:f.type==="color"});
  }
  return fields;
}
function formDiff(id){
  if(diffMakers[id])return diffMakers[id]();
  const old=snapshots.get(id)||new Map(),now=formFields(el(id));
  const rows=[...new Set([...old.keys(),...now.keys()])].map(key=>[old.get(key),now.get(key)]).filter(([a,b])=>a?.value!==b?.value).map(([a,b])=>[(b||a).label,a?.value??"",b?.value??"",(b||a).color]);
  // Görsel ve sıra değişikliği alanların değerinde görünmez.
  return rows.length?rows:[["Görsel veya sıralama","Kayıtlı hali","Yeni hali"]];
}
function diffLine([label,old,next,color]){
  const cell=(name,value,cls)=>{
    const box=group("diffCell "+cls,item("small",name)),text=item("span",value||"—");
    if(color&&value){const dot=item("i","","diffColor");dot.style.background=value;text.prepend(dot);}
    box.append(text);
    return box;
  };
  return group("diffLine",item("strong",label),group("diffPair",cell("Eski",old,"old"),cell("Yeni",next,"new")));
}
el("saveDiff").onclick=()=>{
  const id=dirtyForm();
  if(!id)return;
  el("diffRows").replaceChildren(...formDiff(id).map(diffLine));
  el("diff").showModal();
};
el("diffBack").onclick=()=>el("diff").close();
el("diffSave").onclick=()=>{el("diff").close();el("saveNow").click();};

// İşlem geçmişi
async function loadHistory(){
  const {history}=await call("history");
  historyData=history;
  drawHistory();
}
function drawHistory(){
  const q=lower(el("historyQuery").value.trim()),only=el("historyUndo").checked,{rows,scopes,undo,keep}=historyData;
  el("historyScopes").replaceChildren(...[["all","Tümü"],...scopes].map(([key,name])=>{
    const button=press(name,()=>{historyScope=key;drawHistory();});
    button.setAttribute("aria-pressed",String(historyScope===key));
    return button;
  }));
  const found=rows.filter(r=>(historyScope==="all"||r.scope===historyScope)&&(!only||r.undo)&&lower([r.title,r.value,r.who,...r.changes.flat()].join(" ")).includes(q));
  el("historyInfo").textContent=found.length+" / "+rows.length+" kayıt · En yeni "+keep+" işlem saklanır, son "+undo+" ayar değişikliği geri alınabilir.";
  el("historyRows").replaceChildren(...found.map(r=>{
    const line=item("div","","historyRow"),head=group("headline",group("grow",item("strong",r.title),item("small",when(r.at)+" · "+r.who)));
    if(r.back)head.append(tag("Geri alma"));
    if(r.undone)head.append(tag("Geri alındı"));
    if(r.undo)head.append(press("Geri al",()=>undoChange(r),"small"));
    line.append(head,item("p",r.value));
    if(r.changes.length){
      const more=item("details","");
      more.append(item("summary",r.changes.length+" değişikliği gör"),...r.changes.map(diffLine));
      line.append(more);
    }
    return line;
  }));
  if(!found.length)el("historyRows").replaceChildren(empty(rows.length?"Eşleşen işlem yok.":"Henüz işlem yok."));
}
function undoChange(r){
  if(held())return;
  ask({title:"Önceki değere dönülsün mü?",text:r.title+" · "+when(r.at),ok:"Geri al"},async()=>{
    const {note,history}=await call("undo",{id:r.id});
    historyData=history;
    if(!el("changelog").hidden)drawHistory();
    paint((await call("status")).state);
    return note;
  });
  // Geri alınca yeni değer eskiye döner. Sütunlar buna göre yer değiştirir.
  el("askFields").replaceChildren(...r.changes.map(([label,old,next])=>diffLine([label,next,old])));
}
el("historyQuery").oninput=el("historyUndo").onchange=()=>{if(historyData)drawHistory();};
el("historyOpen").onclick=()=>show("changelog");

// Önizleme boyutu ve Discord teması. Bütün önizlemeler aynı seçimi kullanır.
const mockLook={size:remembered("hb:onizleme:size")||"desktop",tone:remembered("hb:onizleme:tone")||"dark"};
function mockTools(box=item("div","","mockTools")){
  box.replaceChildren(...[["size","Önizleme boyutu",[["desktop","screen","Masaüstü"],["phone","phone","Telefon"]]],["tone","Discord teması",[["dark","moon","Koyu"],["light","sun","Açık"]]]].map(([part,name,choices])=>{
    const set=group("mockSet",...choices.map(([value,icon,label])=>{
      const button=press("",()=>{mockLook[part]=value;remember("hb:onizleme:"+part,value);applyMock();});
      button.dataset.mockPart=part;button.dataset.mockValue=value;
      button.title=label;button.setAttribute("aria-label",label);
      button.append(glyph(icon),item("span",label));
      return button;
    }));
    set.setAttribute("role","group");set.setAttribute("aria-label",name);
    return set;
  }));
  applyMock(box);
  return box;
}
function applyMock(root=document){
  document.body.dataset.mockSize=mockLook.size;document.body.dataset.mockTone=mockLook.tone;
  for(const button of root.querySelectorAll("[data-mock-part]"))button.setAttribute("aria-pressed",String(mockLook[button.dataset.mockPart]===button.dataset.mockValue));
}
for(const box of document.querySelectorAll(".mockTools"))mockTools(box);

function resetHome(){
  waitRun++;clearTimeout(uiWait);uiWait=null;uiParts={};
  ui={tiles:[],cards:[],hidden:[],pins:[]};
  historyData=knownNotices=null;historyScope="all";seenAt=0;
  snapshots.clear();
  for(const id of ["layout","diff"])el(id).close();
  el("bellBox").hidePopover();
  el("historyQuery").value="";el("historyUndo").checked=false;
  for(const id of ["nowRows","nowInfo","bellRows","pinRows","diffRows","layoutRows","historyRows","historyScopes","historyInfo"])el(id).replaceChildren();
  delete el("nowRows").dataset.state;
  for(const id of ["nowBox","pinBox","bell","bellCount","pinPage","layoutOpen"])el(id).hidden=true;
}
