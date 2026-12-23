// Yönetici ve moderatör ekranları ile kurucunun Panel erişimi sayfası.
// Sunucu bu dosyayı app.js sonuna ekler. Yetki sunucuda denetlenir, burada yalnızca gereksiz düğmeler çizilmez.
const staffIcons={staffHome:"home",applications:"form",reports:"alert",tickets:"ticket",roster:"user",banned:"block",staffLog:"history"};
const staffCounts={applications:"pending",reports:"reports",tickets:"tickets"};
const staffNames=()=>({staffHome:staff.level==="admin"?"Ekip durumu":"İşlerim",applications:"Başvurular",reports:"Bildirimler",tickets:"Talepler",roster:"Üyeler",banned:"Yasaklılar",staffLog:staff.level==="admin"?"Ekip işlemleri":"İşlemlerim"});
let staffWho="";

function paintStaff(s){
  const names=staffNames(),first=!liveTimer;
  el("version").textContent=s.title;
  el("navToggle").hidden=el("tabs").hidden=el("staffNav").hidden=el("dock").hidden=el("bell").hidden=false;
  document.body.classList.add("managed","staffMode");
  document.body.dataset.level=s.level;
  el("dock").dataset.guild=s.guildId;
  el("staffNav").replaceChildren(...s.pages.map(page=>{
    const button=press("",()=>show(page)),key=staffCounts[page];
    button.dataset.page=page;
    button.append(glyph(staffIcons[page]),names[page]);
    if(key){const badge=item("i","","count");badge.dataset.count=key;badge.hidden=true;button.append(badge);}
    return button;
  }));
  if(first)liveTimer=setInterval(pulseLive,15000);
  const page=location.hash.slice(1);
  show(s.pages.includes(page)?page:"staffHome");
  paintLive(s.live);
}
// Yetkilinin rozetleri. Kurucunun kurulum ve şerit bölümleri burada çizilmez.
function paintStaffLive(next,before){
  paintNotices(next.notices);
  const waiting=(next.pending||0)+next.waiting+next.reports;
  document.title=(waiting?"("+waiting+") ":"")+"Hasan Basri · "+staff.title;
  if(!before)return;
  for(const [page,key] of Object.entries(staffCounts))if(!el(page).hidden&&next[key]!==before[key])guard(loadDesk(page,true));
  if(!el("staffHome").hidden&&["pending","tickets","waiting","reports"].some(key=>next[key]!==before[key]))guard(loadStaffHome(true));
}
const caseLine=c=>group("caseLine",group("grow",item("strong",c.action+(c.status==="Tamamlandı"?"":" · "+c.status)),item("p",c.reason),item("small","#"+c.id+" · "+c.actor+" · "+when(c.created))),memberLink(c.target,c.name));
const ticketLine=t=>{
  const row=press("",()=>guard(openFromHome(t.id)),"memberRow");
  row.append(photo(t.avatar,t.name),group("grow",item("strong",t.category+" · "+t.name),item("small",ago(t.opened)+" açıldı")),tag(t.answered?"Yanıtlandı":"Yanıt bekliyor",t.answered?"good":"warn"));
  return row;
};
async function openFromHome(id){
  show("tickets");
  await loadDesk("tickets");
  const row=deskCache.data.open.find(t=>t.id===id);
  if(row)openTalk(row);else say("Bu talep kapanmış.");
}
const panelBox=(title,note,...rows)=>{const box=item("article","");box.append(group("headline",item("h2",title),note&&item("small",note)),...rows);return box;};
function teamTable(rows,open){
  const table=item("table","","teamTable"),head=item("tr","");
  head.append(...["Yetkili","Ceza","Bildirim","Talep","Başvuru"].map(name=>{const th=item("th",name);th.scope="col";return th;}));
  table.append(head,...rows.map(r=>{
    const line=item("tr",""),who=item("td",""),button=press("",()=>open(r.id),"memberRow");
    button.append(photo(r.avatar,r.name),group("grow",item("strong",r.name),item("small",r.title)));
    who.append(button);
    line.append(who,...["punish","reports","tickets","applications"].map(key=>item("td",number.format(r[key]))));
    return line;
  }));
  return group("tableWrap",table);
}
async function loadStaffHome(quiet=false){
  const {home}=await call("home",{quiet});
  const tiles=group("staffTiles",...home.tiles.map(([label,value,page])=>{const b=press("",()=>show(page),"metric");b.append(item("small",label),item("b",number.format(value)));return b;}));
  const recent=title=>panelBox(title,"",...(home.cases.length?home.cases.map(caseLine):[empty("Henüz işlem yok.")]));
  if(staff.level==="mod")el("staffHomeBody").replaceChildren(tiles,
    group("staffGrid",
      panelBox("Üstlendiğin talepler","",...(home.mine.length?home.mine.map(ticketLine):[empty("Üstlendiğin açık talep yok.")])),
      panelBox("Yanıt bekleyenler","",...(home.queue.length?home.queue.map(ticketLine):[empty("Bekleyen talep yok.")]))),
    ...(home.left>2?[]:[group("offNote",item("span",home.left?"Son 24 saatte "+home.left+" susturma hakkın kaldı.":"24 saatlik susturma sınırına ulaştın. Gerekirse yöneticiye haber ver."))]),
    recent("Son işlemlerin"));
  else el("staffHomeBody").replaceChildren(tiles,
    panelBox("Ekip","Son 30 gün",teamTable(home.team,id=>{staffWho=id;show("staffLog");})),
    recent("Son cezalar"));
}
async function loadStaffLog(){
  const {activity:log}=await call("activity",{who:staffWho});
  const picker=document.createElement("select");
  picker.setAttribute("aria-label","Yetkili");
  picker.append(new Option("Bütün yetkililer",""),...log.team.map(r=>new Option(r.name+" · "+r.title,r.id)));
  picker.value=log.who;
  picker.onchange=()=>{staffWho=picker.value;guard(loadStaffLog());};
  el("staffLogBody").replaceChildren(panelBox(staff.level==="admin"?"Ekip işlemleri":"Senin işlemlerin","Son 100 kayıt",
    ...(staff.level==="admin"?[group("filters",picker)]:[]),
    ...(log.rows.length?log.rows.map(caseLine):[empty("Kayıt yok.")])));
}
async function loadBanned(){
  const {members}=await call("members",{q:el("bannedQuery").value.trim().slice(0,64),filter:"banned"});
  el("bannedInfo").textContent=number.format(members.total)+" yasaklı hesap"+(members.total>members.rows.length?" · ilk "+members.rows.length+" kişi gösteriliyor":"");
  el("bannedRows").replaceChildren(...(members.rows.length?members.rows.map(m=>memberRow(m)):[empty("Eşleşen yasaklı hesap yok.")]));
}
let bannedWait=null;
el("bannedQuery").oninput=()=>{clearTimeout(bannedWait);bannedWait=setTimeout(()=>guard(loadBanned()),300);};

// Kurucunun sayfası
async function loadAccess(){drawAccess((await call("access")).access);}
function drawAccess(a){
  const role=control({key:"role",label:"Yönetici rolü",kind:"choice",options:[["","Seçilmedi"],...a.roles],hint:"Moderatör rolünün üstünde olmalı. Rol seçilince Discord’daki atma ve yasaklama komutları moderatöre kapanır."},a.chosen);
  const admin=control({key:"admin",label:"Yönetici girişi",kind:"bool",hint:"Başvuru, talep, bildirim ve üye işlemleri. Atma, yasaklama ve ekip kayıtları dahil."},a.admin.on);
  const mod=control({key:"mod",label:"Moderatör girişi",kind:"bool",hint:"Bildirim, talep, uyarı ve en fazla 1 gün susturma. Yalnızca kendi kayıtlarını görür."},a.mod.on);
  el("accessForm").replaceChildren(role.node,admin.node,mod.node);
  const save=item("button","Kaydet","primary");
  save.type="submit";
  el("accessForm").append(group("deskActs",save));
  el("accessForm").onsubmit=async e=>{
    e.preventDefault();
    save.disabled=true;
    try{
      const result=await call("accessSave",{role:role.read(),admin:admin.read(),mod:mod.read()});
      drawAccess(result.access);
      say("Panel erişimi kaydedildi.");
    }catch(err){failed(err);}
    finally{save.disabled=false;}
  };
  const notes=[];
  if(!a.ready)notes.push("Yetkili girişi için sunucuda Discord OAuth2 kurulu olmalı.");
  if(a.admin.powers.length)notes.push(a.admin.role+" rolünde Discord’un "+a.admin.powers.join(", ")+" izni var. Panel sunucu ayarlarını kapatır ama kişi bunları Discord içinde değiştirebilir.");
  if(a.mod.powers.length)notes.push(a.mod.role+" rolünde Discord’un "+a.mod.powers.join(", ")+" izni var. Bu izin panelden bağımsız çalışır.");
  el("accessNotes").replaceChildren(...notes.map(text=>group("offNote",item("span",text))));
  const people=side=>side.people.length?side.people.map(([id,name,avatar])=>{const b=press("",()=>openMember(id),"pill");b.append(photo(avatar,name,"tiny"),item("span",name));return b;}):[item("small","Bu rolde kimse yok.")];
  const card=(title,side,list)=>panelBox(title,side.on?"Giriş açık":"Giriş kapalı",item("p",side.role?"@"+side.role:"Rol seçilmedi"),group("pills",...people(side)),...list.map(text=>item("p",text)));
  el("accessCards").replaceChildren(
    card("Yönetici ekranı",a.admin,["Görür: ekip durumu, başvurular, bildirimler, talepler, üyeler, yasaklılar, ekip işlemleri.","Yapar: moderatörün işlemleri, 7 güne kadar susturma, atma, yasaklama, yasak kaldırma, uyarı silme, başvuru kararı, talep devri."]),
    card("Moderatör ekranı",a.mod,["Görür: kendi işleri, üyeler, bildirimler, talepler, kendi işlemleri.","Yapar: uyarı, not, takma ad, 1 güne kadar susturma, sesten çıkarma ve taşıma, bildirim sonuçlandırma, talep yanıtlama ve kapatma."]));
  el("accessSessions").replaceChildren(group("headline",item("h2","Şu anda panelde"),item("small",a.url?"Giriş adresi "+a.url:"")),
    ...(a.sessions.length?a.sessions.map(([id,name,avatar,title,minutes])=>group("caseLine",photo(avatar,name),group("grow",item("strong",name),item("small",title+" · "+(minutes?minutes+" dk önce girdi":"şimdi girdi"))),
      press("Oturumu kapat",()=>ask({title:name+" panelden çıkarılsın mı?",text:"Girişi açık kaldıkça yeniden girebilir. Kalıcı olarak durdurmak için rolünü al veya girişi kapat.",ok:"Oturumu kapat",danger:true},async()=>{const r=await call("accessClose",{user:id});drawAccess(r.access);return r.note;}),"small"))):[empty("Panelde başka yetkili yok.")]));
}
function resetStaff(){
  clearTimeout(bannedWait);
  staff=null;staffWho="";
  document.body.classList.remove("staffMode");
  delete document.body.dataset.level;
  el("staffNav").hidden=true;
  el("bannedQuery").value="";
  for(const id of ["staffNav","staffHomeBody","staffLogBody","bannedInfo","bannedRows","accessForm","accessNotes","accessCards","accessSessions"])el(id).replaceChildren();
}
