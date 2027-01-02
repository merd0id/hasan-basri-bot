// Yönetici ve moderatör ekranları ile kurucunun Panel erişimi sayfası.
// Sunucu bu dosyayı app.js sonuna ekler. Yetki sunucuda denetlenir, burada yalnızca gereksiz düğmeler çizilmez.
const staffIcons={staffHome:"home",work:"clipboard",team:"handshake",applications:"form",reports:"alert",tickets:"ticket",roster:"user",banned:"block",cases:"gavel"};
const staffCounts={work:"work",applications:"pending",reports:"reports",tickets:"tickets",cases:"appeals"};
// Menü adlarını yönetici veya moderatör düzeyine göre seçer.
// Çağıran: paintStaff.
const staffNames=()=>({staffHome:staff.level==="admin"?"Genel durum":"İşlerim",work:"İş kuyruğu",team:"Ekip",applications:"Başvurular",reports:"Bildirimler",tickets:"Talepler",roster:"Üyeler",banned:"Yasaklılar",cases:"Ceza merkezi"});
let bannedPage=0;

// Yetkilinin menüsünü ve ilk ekranını kurar. Sunucunun izin verdiği sayfaların dışındakileri
// göstermez.
// Çağıran: app.js paint.
// Kullandığı: app.js show, icons.js glyph, manage.js press, manage.js paintLive, manage.js
// pulseLive, staffNames.
function paintStaff(s){
  const names=staffNames(),first=!liveTimer;
  el("version").textContent=s.title;
  el("navToggle").hidden=el("tabs").hidden=el("staffNav").hidden=el("dock").hidden=el("finderOpen").hidden=el("bell").hidden=false;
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
// Yetkilinin bildirimlerini ve bekleyen iş sayısını yeniler. Açık sayfanın verisi değiştiyse onu da
// yükler.
// Çağıran: manage.js paintLive.
// Kullandığı: manage.js guard, manage.js loadDesk, home.js paintNotices, loadStaffHome.
function paintStaffLive(next,before){
  paintNotices(next.notices);
  const waiting=(next.pending||0)+next.waiting+next.reports+next.appeals;
  document.title=(waiting?"("+waiting+") ":"")+"Hasan Basri · "+staff.title;
  if(!before)return;
  const moved=next.workMark!==before.workMark;
  for(const [page,key] of Object.entries(staffCounts))if(!el(page).hidden&&(moved||next[key]!==before[key]))guard(page==="work"?loadWork(true):page==="cases"?loadCases():loadDesk(page,true));
  if(!el("team").hidden&&moved)guard(loadTeam(true));
  if(!el("staffHome").hidden&&(moved||["pending","tickets","waiting","reports"].some(key=>next[key]!==before[key])))guard(loadStaffHome(true));
}
// Ceza kaydını sebep, yetkili, tarih ve hedef üyeyle satıra çizer.
// Çağıran: recent.
// Kullandığı: manage.js when, manage.js group, manage.js memberLink, manage.js tag.
const caseLine=c=>group("caseLine",group("grow",memberLink(c.target,c.name),item("small",c.reason+" · #"+c.id+" · "+c.actor+" · "+when(c.created))),tag(c.action+(c.status==="Tamamlandı"?"":" · "+c.status),{Yasaklama:"bad","Sunucudan çıkarma":"bad"}[c.action]||"warn"));
// Ana sayfadan seçilen talebi güncel listede bulup açar. Bu sırada kapandıysa bunu bildirir.
// Çağıran: work.js openWork.
// Kullandığı: app.js show, manage.js say, manage.js loadDesk, manage.js openTalk.
async function openFromHome(id){
  show("tickets");
  await loadDesk("tickets");
  const row=deskCache.data.open.find(t=>t.id===id);
  if(row)openTalk(row);else say("Bu talep kapanmış.");
}
// Yetkili ekranlarının başlıklı bölüm kutusunu kurar.
// Çağıran: recent, loadStaffHome, card.
// Kullandığı: manage.js group.
const panelBox=(title,note,...rows)=>{const box=item("article","");box.append(group("headline",item("h2",title),note&&item("small",note)),...rows);return box;};
// Moderatöre kendi işlerini, yöneticiye bütün ekibin durumunu yükler.
// Çağıran: manage.js loadPage, paintStaffLive.
// Kullandığı: app.js show, manage.js call, manage.js press, manage.js group, manage.js empty,
// caseLine ve 3 yer daha.
async function loadStaffHome(quiet=false){
  const {home}=await call("home",{quiet});
  const tiles=group("staffTiles",...home.tiles.map(([label,value,page])=>{const b=press("",()=>show(page),"metric");b.append(item("small",label),item("b",number.format(value)));return b;}));
  // Son ceza kayıtlarının kutusunu kurar.
  // Çağıran: loadStaffHome.
  // Kullandığı: manage.js empty, caseLine, panelBox.
  const recent=title=>panelBox(title,"",...(home.cases.length?home.cases.map(caseLine):[empty("Henüz işlem yok.")]));
  const queue=panelBox("Sıradaki işler","",...(home.queue.length?home.queue.map(workLine):[empty("Sahipsiz iş yok.")]));
  if(staff.level==="mod")el("staffHomeBody").replaceChildren(tiles,
    group("staffGrid",
      panelBox("Üstündeki işler","",...(home.mine.length?home.mine.map(workLine):[empty("Üstlendiğin iş yok.")])),
      queue),
    ...(home.left>2?[]:[group("offNote",item("span",home.left?"Son 24 saatte "+home.left+" susturma hakkın kaldı.":"24 saatlik susturma sınırına ulaştın. Gerekirse yöneticiye haber ver."))]),
    recent("Son işlemlerin"));
  else el("staffHomeBody").replaceChildren(tiles,
    queue,
    recent("Son cezalar"));
}
// Yasaklı hesapları aramayla listeler. more verilirse sonraki sayfayı ekler.
// Çağıran: manage.js loadPage, manage.js memberAct, #bannedQuery.oninput, #bannedMore.onclick.
// Kullandığı: manage.js call, manage.js empty, manage.js memberRow.
async function loadBanned(more=false){
  const page=more?bannedPage+1:0,box=el("bannedRows");
  const {members}=await call("members",{q:el("bannedQuery").value.trim().slice(0,64),filter:"banned",page});
  bannedPage=page;
  if(!more)box.replaceChildren();
  box.append(...members.rows.map(m=>memberRow(m)));
  const shown=box.childElementCount;
  el("bannedInfo").textContent=number.format(members.total)+" yasaklı hesap"+(members.total>shown?" · ilk "+number.format(shown)+" kişi gösteriliyor":"");
  el("bannedMore").hidden=shown>=members.total||!members.rows.length;
  if(!shown)box.replaceChildren(empty("Eşleşen yasaklı hesap yok."));
}
// Yasaklılar listesinin sonraki sayfasını ekler.
// Kullandığı: manage.js guard, loadBanned.
el("bannedMore").onclick=()=>guard(loadBanned(true));
let bannedWait=null;
// Yasaklılar aramasını yazma durunca başlatır.
// Kullandığı: manage.js guard, loadBanned.
el("bannedQuery").oninput=()=>{clearTimeout(bannedWait);bannedWait=setTimeout(()=>guard(loadBanned()),300);};

// Kurucunun sayfası
// Panel erişimi ayarlarını sunucudan alır.
// Çağıran: manage.js loadPage.
// Kullandığı: manage.js call, drawAccess.
async function loadAccess(){drawAccess((await call("access")).access);}
// Her düzeyin panelde görebildiği sayfalar ve yapabildiği işlemler.
const accessText={
  admin:[["İş kuyruğu","Ekip yükü ve izinler","Başvurular","Bildirimler","Talepler","Üyeler","Yasaklılar","Ceza merkezinde bütün ekip"],
    ["Moderatörün bütün işlemleri","7 güne kadar susturma","Atma ve yasaklama","Yasak kaldırma","Uyarı silme","İtiraz kararı","Başvuru kararı","İş devri ve ekibin izinleri"]],
  mod:[["İş kuyruğu","Ekip izinleri ve notları","Üyeler","Bildirimler","Talepler","Ceza merkezinde kendi işlemleri","Bekleyen incelemeler"],
    ["Uyarı, not ve takma ad","1 güne kadar susturma","Sesten çıkarma ve taşıma","İtiraz kararı","Bildirim sonuçlandırma","Talep yanıtlama ve kapatma","Kendi işini devretme","Kendi iznini girme"]]
};
// Yönetici rolünü ve iki düzeyin giriş anahtarını tek formda çizer. Değişiklik alttaki ortak
// çubuktan kaydedilir.
// Çağıran: drawAccess.
// Kullandığı: manage.js control, manage.js call, manage.js say, manage.js failed, manage.js press,
// manage.js group, manage.js photo ve 2 yer daha.
function drawAccessForm(a){
  const role=control({key:"role",label:"Yönetici rolü",kind:"choice",options:[["","Seçilmedi"],...a.roles]},a.chosen);
  const admin=control({key:"admin",label:"Yönetici girişi",kind:"bool"},a.admin.on),mod=control({key:"mod",label:"Moderatör girişi",kind:"bool"},a.mod.on);
  const pick=role.node.querySelector("select"),gate=admin.node.querySelector("input");
  role.node.querySelector("span").remove();
  pick.setAttribute("aria-label","Yönetici rolü");
  // Rol seçilmeden yönetici girişi açılamaz. Sunucu da bunu reddeder.
  const sync=()=>{gate.disabled=!pick.value;if(gate.disabled)gate.checked=false;};
  pick.onchange=sync;sync();
  // Roldeki kişileri üye kartlarını açan düğmelere çevirir.
  // Çağıran: card.
  // Kullandığı: manage.js press, manage.js photo, manage.js openMember.
  const people=side=>side.people.length?side.people.map(([id,name,avatar])=>{const b=press("",()=>openMember(id),"pill");b.append(photo(avatar,name,"tiny"),item("span",name));return b;}):[item("small","Bu rolde kimse yok.")];
  // Listeyi küçük başlığıyla kurar.
  // Çağıran: card.
  const list=(title,rows)=>{const ul=item("ul","","accessList");ul.append(...rows.map(text=>item("li",text)));return group("",item("h3",title),ul);};
  // Düzeyin rolünü, giriş anahtarını, kişilerini ve yetkilerini tek kartta gösterir.
  // Çağıran: drawAccessForm.
  // Kullandığı: manage.js group, people, list.
  const card=(title,side,gateNode,[sees,does])=>{
    const box=item("article","","accessCard");
    box.append(group("headline accessHead",group("",item("h2",title),item("p",side.role?"@"+side.role+" · "+side.people.length+" kişi":"Rol seçilmedi")),gateNode),
      group("pills",...people(side)),list("Görebildikleri",sees),list("Yapabildikleri",does));
    return box;
  };
  const top=item("article","");
  top.id="accessRole";
  top.append(group("",item("h2","Yönetici rolü"),item("p","Moderatör rolünün üstünde olmalı. Rol seçilince Discord’daki atma ve yasaklama komutları moderatöre kapanır.")),role.node);
  el("accessForm").replaceChildren(top,group("staffGrid",card("Yönetici",a.admin,admin.node,accessText.admin),card("Moderatör",a.mod,mod.node,accessText.mod)));
  // Panel erişimini kaydeder ve sunucudan gelen son durumla formu yeniler.
  // Kullandığı: manage.js call, manage.js say, manage.js failed.
  el("accessForm").onsubmit=async e=>{
    e.preventDefault();
    el("saveNow").disabled=true;
    try{
      const result=await call("accessSave",{role:role.read(),admin:admin.read(),mod:mod.read()});
      baselines.delete("accessForm");
      drawAccess(result.access);
      say("Panel erişimi kaydedildi.");
    }catch(err){failed(err);}
    finally{el("saveNow").disabled=false;}
  };
  settle("accessForm",()=>drawAccessForm(a));
}
// Yönetici rolünü, giriş izinlerini, uyarıları ve açık yetkili oturumlarını çizer. Sayfayı kurucu
// kullanır.
// Çağıran: loadAccess.
// Kullandığı: app.js canFill, drawAccessForm, manage.js call, manage.js press, manage.js group,
// manage.js photo ve 2 yer daha.
function drawAccess(a){
  // Oturum listesi yenilenirken yazılmakta olan seçimler silinmez.
  if(canFill("accessForm"))drawAccessForm(a);
  const notes=[];
  if(!a.ready)notes.push("Yetkili girişi için sunucuda Discord OAuth2 kurulu olmalı.");
  if(a.admin.powers.length)notes.push(a.admin.role+" rolünde Discord’un "+a.admin.powers.join(", ")+" izni var. Panel sunucu ayarlarını kapatır ama kişi bunları Discord içinde değiştirebilir.");
  if(a.mod.powers.length)notes.push(a.mod.role+" rolünde Discord’un "+a.mod.powers.join(", ")+" izni var. Bu izin panelden bağımsız çalışır.");
  el("accessNotes").replaceChildren(...notes.map(text=>group("offNote",item("span",text))));
  el("accessSessions").replaceChildren(group("headline",item("h2","Şu anda panelde"),item("small",a.url?"Giriş adresi "+a.url:"")),
    ...(a.sessions.length?a.sessions.map(([id,name,avatar,title,minutes])=>group("caseLine",photo(avatar,name),group("grow",item("strong",name),item("small",title+" · "+(minutes?minutes+" dk önce girdi":"şimdi girdi"))),
      press("Oturumu kapat",()=>ask({title:name+" panelden çıkarılsın mı?",text:"Girişi açık kaldıkça yeniden girebilir. Kalıcı olarak durdurmak için rolünü al veya girişi kapat.",ok:"Oturumu kapat",danger:true},async()=>{const r=await call("accessClose",{user:id});drawAccess(r.access);return r.note;}),"small"))):[empty("Panelde başka yetkili yok.")]));
}
// Oturum kapanınca yetkili bilgisini, menüyü ve listeleri temizler.
// Çağıran: manage.js resetManage.
function resetStaff(){
  clearTimeout(bannedWait);
  staff=null;
  document.body.classList.remove("staffMode");
  delete document.body.dataset.level;
  el("staffNav").hidden=true;
  el("bannedQuery").value="";
  for(const id of ["staffNav","staffHomeBody","bannedInfo","bannedRows","accessForm","accessNotes","accessSessions"])el(id).replaceChildren();
}
