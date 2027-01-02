"use strict";
let noteList=[],editing=null,folder=null;
let successTimer;
// Kimliği verilen sayfa öğesini bulur. Bütün panel dosyaları öğelere bu kısa yoldan ulaşır.
// Çağıran: reset, setting, drawModules, drawPlugin ve 248 yer daha.
const el = id => document.getElementById(id);
const remote=location.pathname==="/panel";
let session = "";
let activity=[];
// Ortak panel verisinin son çizildiği an. Eskiyen sayfa açılırken veri yeniden istenir.
let painted=0;
const statePages=["overview","community","records","settings","features","plugin","publish","calendar"];
// Kaldırılan sayfaların yeni yerleri. Eski bağlantı ve sabitlenen sayfa boş ekrana düşmez.
const movedPages={ops:"settings",staffLog:"cases"};
let busy = false;
// Yönetici veya moderatör oturumunun yetkileri. Kurucuda boştur.
let staff=null;
// Yetkilinin belirtilen alandaki işlemi yapıp yapamayacağını söyler. Kurucuda her işlem açıktır.
// Asıl yetkiyi yine sunucu denetler.
// Çağıran: manage.js add, manage.js drawMember, manage.js drawReports, manage.js drawTalkHead.
const can=(area,op)=>!staff||staff.can[area].includes(op);
// Etkin gezinme düğmelerini verir. Yetkili ile kurucunun menüsü farklı olduğu için oturuma göre
// seçilir.
// Çağıran: pageHeader, show.
const navButtons=()=>[...document.querySelectorAll(staff?"#staffNav button":"#tabs button[data-page]")];
let timeout;
const number = new Intl.NumberFormat("tr-TR");
// Metni HTML olarak yorumlamadan yeni DOM düğümüne yaz.
// Panelin temel yapı taşıdır. Üye adı gibi metinler textContent ile yazıldığı için kod olarak
// çalışamaz.
// Çağıran: setting, moduleSwitch, moduleCard, drawModules ve 108 yer daha.
function item(tag, text, cls) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  node.textContent = text;
  return node;
}
// Oturum sona erince ekranı ve yerel durumu temizle.
// Çıkışta, süre dolunca veya yetki kalkınca çağrılır. Sonraki kişinin eski sunucu verisini
// görmemesi için alanları ve işleyicileri de boşaltır.
// Çağıran: watchExpiry, request, sayfa açılışı, manage.js call.
// Kullandığı: show, loadHex, editNote, clearPresence, manage.js resetManage.
function reset() {
  // Önce oturum ve ekran kapanır. Sonraki temizlikte hata çıksa bile panel açık kalmaz.
  session="";
  el("dashboard").hidden=el("exit").hidden=true;
  el("publisherList").replaceChildren();el("publisherBox").hidden=true;
  resetManage();
  loadFailed("");painted=0;
  baselines.clear();discards.clear();el("saveBar").hidden=true;
  mods=[];plugin=null;clearPresence();
  for(const id of ["quickList","quickCount","pluginLinks","pluginCommands","headSwitch"])el(id).replaceChildren();
  el("pageSearch").value="";el("pageTabs").replaceChildren();el("pageTabs").hidden=true;
  for(const id of ["flowStats","flowChecks","flowRooms","flowCoins","flowRuns","flowActive","flowResult","flowState","flowScore","criticalState"])el(id).replaceChildren();
  for(const id of ["flowEvent","flowTest","flowSave","flowOff"])el(id).onclick=el(id).onchange=null;
  for(const id of ["sysError","sysSteps","sysShop","sysCup","sysFeeds","banterNote","banterRooms","banterReplies"])el(id).replaceChildren();
  for(const form of document.querySelectorAll("#systems form")){form.reset();for(const box of form.querySelectorAll('select[name="channel"],select[name="role"]'))box.replaceChildren();}
  for(const b of document.querySelectorAll("#tabs button"))b.classList.remove("filtered");
  for(const id of ["autoCards","autoEvents","autoSummary"])el(id).replaceChildren();
  el("shortForm").hidden=true;el("shortForm").reset();
  for(const id of ["shortRooms","shortNames","shortcutStats","shortExample","shortIntent"])el(id).replaceChildren();
  el("shortForm").onsubmit=null;
  noteList=[];el("noteStage").value="";folder=null;lastExport="";editNote(null);el("noteFind").value=el("noteDay").value="";el("noteRows").replaceChildren();el("noteInfo").textContent="";
  clearTimeout(timeout);
  for(const id of ["routeCards","pulseBars","pulseInfo","pulseRank","changes","failedRows","gameRows","cacheInfo"])el(id).replaceChildren();
  el("guestAuto").onclick=el("pulseKind").onchange=el("activityDays").onchange=null;el("opsForm").reset();el("opsRestore").onclick=null;el("bodyMeter").value=0;
  el("pulseRange").onchange=null;
  for(const id of ["pulsePlot","pulseStats","pulsePoint","pulseNote"]) el(id).replaceChildren();
  for(const id of ["sampled","capacity","warning","volumes","estimate","cores","memory","rates","speed","trends","forecast","slow"]) el(id).replaceChildren();
  el("space").removeAttribute("value");
  deadline=limitAt=0;warned=false;el("expiry").close();el("sessionBox").hidePopover();
  people = [];
  el("studio").reset();
  loadHex("#FCBA03");
  for(const id of ["customList","paletteInfo","unused","routes","findings","timeline"])el(id).replaceChildren();
  el("announce").reset();
  el("greet").reset();
  el("confirm").onclose=null;
  for(const id of ["sample","preview","target","detail","question"]) el(id).replaceChildren();
  for (const id of ["hours","peak","traffic","staff","members","health","leaders","economy"]) el(id).replaceChildren();
  el("membersearch").value = "";
  el("confirm").returnValue="";
  show("overview");
  activity=[]; el("xp").value="";
  el("code").value = "";
  el("dashboard").hidden = el("exit").hidden = el("sessionChip").hidden = el("navToggle").hidden = true;
  el("moduleQuery").value="";el("moduleState").value="all";
  el("serverName").textContent=el("initial").textContent="";
  el("sign").hidden = remote;
  el("confirm").close();
  for (const id of ["guild","metrics","chart","modules","security","history","summary"]) el(id).replaceChildren();
}
// Ayarın açık veya kapalı görünümünü oluştur.
// Ayar satırını başlık, açıklama ve anahtarla kurar. Güvenlik bölümü bütün anahtarlarını bununla
// çizer.
// Çağıran: paint.
// Kullandığı: request.
function setting(key, title, on, hint) {
  const row = item("div", "", "switch");
  const label = item("div",title);
  if (hint) label.append(item("small",hint));
  const button = item("button",on ? "Açık" : "Kapalı");
  button.setAttribute("role","switch");
  button.setAttribute("aria-checked",String(on));
  button.setAttribute("aria-label",title);
  // Ayarı hemen değiştirmez, ne olacağını anlatan onay penceresini açar.
  // Kullandığı: request.
  button.onclick = () => {
    const dialog = el("confirm");
    dialog.returnValue = "";
    el("question").textContent = title + (on ? " kapatılsın mı?" : " açılsın mı?");
    el("detail").textContent = hint || "Değişiklik sunucunun ek özelliklerine hemen uygulanacak.";
    // Onay verilip oturum açık kaldıysa yeni değeri sunucuya gönderir.
    // Kullandığı: request.
    dialog.onclose = () => {
      if (dialog.returnValue === "ok" && session) request("set",{key,value:!on});
    };
    dialog.showModal();
  };
  row.append(label,button);
  return row;
}
const moduleInfo={
 rank:["🏆","Mesaj ve ses etkinliğiyle seviye ilerlemesini yönet.","/xpayar"],
 registration:["📝","Kayıt başvurularını ve üye rollerini düzenle.","/kayıtkur"],
 ticket:["🎫","Üyelerin özel destek taleplerini takip et.","/destekkur"],
 roles:["🎭","Rol seçeneklerini ve isim renklerini yönet.","/roltanımla"],
 room:["🎧","Üyelere özel ses odaları oluştur.","/odakur"],
 invites:["🔗","Davetleri ve davet ödüllerini takip et.","/davetayar"],
 guard:["🛡️","Baskın ve yetkili işlem sınırlarını yönet.","/güvenlik"],
 counter:["📊","Sunucu istatistiklerini kanal listesinde göster.","/sayaç"],
 birthday:["🎂","Doğum günü takvimini ve kutlamaları yönet.","/kutlama"],
 games:["🎲","Basri Coin, market ve oyun masalarını yönet.","/casino"],
 tag:["🏷️","Sunucu etiketini kullanan üyeleri takip et.","/tag"],
 draw:["🎉","Katılım koşullarıyla çekilişler düzenle.","/çekiliş"]
};
// Modül kataloğunun kategorileri
const moduleGroups=[
 ["member","Üyelik",["publish"],["registration","roles","invites","tag","birthday"]],
 ["safety","Yönetim ve güvenlik",["autoMod","flows","systems","shortcuts"],["guard","ticket"]],
 ["social","Topluluk ve eğlence",[],["rank","room","counter","games","draw"]]
];
const toolInfo={
 publish:["👋","Karşılama ve veda","Karşılama, veda ve tanıtım mesajlarını tasarla."],
 autoMod:["🚫","AutoMod","Davet, kelime, spam ve etiket filtrelerini yönet."],
 flows:["⚡","Otomasyonlar","Olaylara bağlı kurallar oluştur ve örnek değerlerle dene."],
 systems:["🧩","Sunucu sistemleri","Koruma, uyarı, market, turnuva, yayın, yıldız panosu ve hazır cevapları ayarla."],
 shortcuts:["⌨️","Komut yönetimi","Metin komutlarını, ön ekleri ve izinli kanalları seç."]
};
// Panelde ayarı bulunan modülleri ilgili sayfaya bağla.
const moduleLinks={
 rank:[["stats","İstatistikler","Ses, mesaj ve kanal liderlerini incele."],["setup","Seviye ve ödüller","XP muafiyetini, duyuruyu ve ödül rollerini ayarla.","xp"],["setup","Vakit programı","Ses ve yazı basamaklarını, rolleri ve ödülleri ayarla.","time"],["setup","Takviye programı","Nitro takviyesi yapanların ayrıcalıklarını ayarla.","boost"],["community","Üye sıralaması","Aylık XP puanlarını karşılaştır."]],
 registration:[["applications","Başvurular","Bekleyen başvuruları karara bağla."],["setup","Kayıt sistemi","Kanalları, rolleri ve takma ad şablonunu seç.","registration"],["publish","Karşılama ve onay mesajları","Onay DM’sini ve karşılama kartını düzenle."]],
 roles:[["setup","Seçilebilir roller","Rol panelini ve yeni üye rolünü ayarla.","selectable"],["inspect","Renk paleti","İsim renklerini ekle, değiştir veya temizle."],["roster","Üye rolü","Bir üyeye rol ver veya rolünü kaldır."]],
 guard:[["setup","Sohbet koruması ve sınırlar","Spam, bağlantı ve yetkili sınırlarını ayarla.","guard"],["systems","Yetkili koruması","Yetki alma, toplu giriş ve uyarı kademelerini ayarla."],["autoMod","AutoMod","Discord filtrelerini kur."],["flows","Otomasyonlar","Silme ve yasaklama kuralları oluştur."],["settings","Koruma ve gizlilik","Sohbet koruması ve acil durumu yönet."]],
 ticket:[["tickets","Talepleri yönet","Görüşmeyi oku, yanıtla ve kapat."],["setup","Destek sistemi","Konuları, süreleri ve yetkilileri belirle.","support"],["systems","Talep dökümü","Kapanan taleplerin kaydını aç veya kapat."]],
 room:[["setup","Özel odalar","Oda oluşturma kanalını seç.","rooms"],["flows","Ses odaları","Odaların doluluğunu izle."]],
 counter:[["setup","Sayaç kanalları","Sayaç ekle veya kaldır.","counter"],["publish","İstatistik kanalları","Eksik sayaç kanallarını kur."]],
 games:[["systems","Market ve turnuva","Ürün ekle, turnuva başlat ve sonuç gir."],["settings","Casino sınırı","En yüksek bahsi ayarla."],["community","Basri Coin ve casino","Cüzdan, banka ve oyun sonuçlarını gör."]]
};
moduleLinks.invites=[["setup","Davet takibi","Takibi, hedefi ve ödül rolünü ayarla.","invites"]];
moduleLinks.birthday=[["setup","Doğum günü","Kutlama kanalını ve metnini seç.","birthday"]];
moduleLinks.tag=[["setup","Etiket rolü","Aranacak metni ve rolü seç.","tag"]];
moduleLinks.draw=[["draws","Çekilişler","Çekiliş aç, düzenle ve sonuçlandır."]];
let mods=[],plugin=null;
// Modülün simgesini, açıklamasını ve komutunu verir. Listede olmayan yeni modül için genel metin
// döndürür.
// Çağıran: drawModules, pageHeader.
const about=key=>moduleInfo[key]||["✦","Sunucundaki özelliği yönet."];
// Modülün açma düğmesini kurar. Kart ve modül sayfasının başlığı aynı düğmeyi kullanır.
// Çağıran: drawModules, drawPlugin.
// Kullandığı: request, review.
function moduleSwitch(m){
 const button=item("button",m.on?"Açık":"Kapalı");
 button.dataset.toggle=m.key;
 button.setAttribute("role","switch");
 button.setAttribute("aria-checked",String(m.on));
 button.setAttribute("aria-label",m.title);
 // Açmak tek adım. Kapatmak üyeleri etkilediği için onay ister.
 // Modülü açar ya da kapatmadan önce onay ister.
 // Kullandığı: request, review.
 button.onclick=()=>{
  if(m.on)review(m.title+" kapatılsın mı?","Modülün ek özellikleri tüm üyeler için durur. Ayarların saklanır.","set",{key:m.key,value:false});
  else request("set",{key:m.key,value:true});
 };
 const box=item("div","","switch");box.append(button);
 return box;
}
// Modül veya araç için simge, başlık, açıklama ve kısa not içeren kart kurar.
// Çağıran: drawModules, manage.js drawSetup.
// Kullandığı: icons.js mark.
function moduleCard(icon,title,text,note,open){
 const card=item("div","","moduleCard"),name=item("button",title,"cardLink");
 name.onclick=open;
 const heading=item("h3","");heading.append(name);
 card.append(mark(icon,"moduleIcon"),heading,item("p",text),item("small",note));
 return card;
}
// Modül kataloğunu, hızlı listeyi ve sayaçları son durumla yeniden çizer. Her kayıttan sonra
// çalıştığı için klavye odağını eski düğmesine geri koyar.
// Çağıran: paint.
// Kullandığı: about, moduleSwitch, moduleCard, drawPlugin, filterModules, show ve 2 yer daha.
function drawModules(){
 const focused=document.activeElement?.dataset.toggle, inHead=el("headSwitch").contains(document.activeElement);
 const byKey=new Map(mods.map(m=>[m.key,m]));
 // Yeni eklenen modül bir kategoriye yazılmasa da görünür kalsın.
 const known=new Set(moduleGroups.flatMap(g=>g[3]));
 const extra=mods.filter(m=>!known.has(m.key)).map(m=>m.key);
 el("modules").replaceChildren(...moduleGroups.map(([id,title,tools,keys])=>{
  const list=(id==="social"?[...keys,...extra]:keys).map(k=>byKey.get(k)).filter(Boolean);
  const grid=item("div","","moduleGrid");
  grid.append(...tools.map(page=>{
   const [icon,name,text]=toolInfo[page];
   return moduleCard(icon,name,text,"Panelden ayarla",()=>show(page));
  }),...list.map(m=>{
   const [icon,text]=about(m.key);
   const card=moduleCard(icon,m.title,text,(m.commands?.length||0)+" komut",()=>show("plugin",m.key));
   card.dataset.on=String(m.on);
   card.append(moduleSwitch(m));
   return card;
  }));
  const group=item("section","","moduleGroup");
  group.append(item("h2",title),grid);
  return group;
 }));
 const active=mods.filter(m=>m.on).length;
 el("quickCount").textContent=active+" / "+mods.length+" açık";
 el("quickMeter").max=mods.length||1;el("quickMeter").value=active;
 el("quickList").replaceChildren(...mods.map(m=>{
  const b=item("button","",m.on?"on":"");
  b.append(mark(about(m.key)[0]),item("span",m.title),item("i",m.on?"Açık":"Kapalı"));
  // Hızlı listedeki modülün sayfasını açar.
  // Kullandığı: show.
  b.onclick=()=>show("plugin",m.key);
  return b;
 }));
 filterModules();
 filterPages();
 if(!el("plugin").hidden)drawPlugin();
 // Yeniden çizim klavye odağını düşürmesin.
 if(focused)(inHead?el("headSwitch"):el("modules")).querySelector('[data-toggle="'+focused+'"]')?.focus();
}
// Seçili modülün sayfasını anahtar, ilgili ayar bağlantıları ve komutlarıyla çizer.
// Çağıran: drawModules, show.
// Kullandığı: moduleSwitch, show, manage.js openSetup.
function drawPlugin(){
 const m=mods.find(x=>x.key===plugin);
 if(!m)return;
 el("headSwitch").replaceChildren(item("span",m.on?"Açık":"Kapalı"),moduleSwitch(m));
 el("pluginOff").hidden=m.on;
 el("pluginXp").hidden=m.key!=="rank";
 el("pluginLinks").replaceChildren(...(moduleLinks[m.key]||[]).map(([page,title,text,setupTitle])=>{
  const b=item("button","","linkCard"),body=item("span","");
  body.append(item("strong",title),item("small",text));
  b.append(body,item("span","→"));
  // Bağlantının hedefine göre kurulum bölümünü veya panel sayfasını açar.
  // Kullandığı: show, manage.js openSetup.
  b.onclick=()=>setupTitle?openSetup(setupTitle):show(page);
  return b;
 }));
 el("pluginCommands").replaceChildren(...(m.commands||[]).map(([name,text])=>{
  const line=item("div","","commandLine");
  line.append(item("code","/"+name),item("span",text));
  return line;
 }));
}
// Modül kartlarını arama metnine ve açık ya da kapalı durumuna göre süzer. Boş kalan grubu gizler.
// Çağıran: drawModules, sayfa açılışı.
// Kullandığı: lower.
function filterModules(){
 const q=lower(el("moduleQuery").value.trim()), state=el("moduleState").value;
 let count=0,total=0;
 for(const group of el("modules").children){
  let visible=0;
  for(const card of group.querySelectorAll(".moduleCard")){
   const on=card.dataset.on;
   card.hidden=!lower(card.textContent).includes(q)||(state!=="all"&&on!==String(state==="on"));
   total++;if(!card.hidden)visible++;
  }
  group.hidden=!visible;count+=visible;
 }
 el("totalModules").textContent=count+" / "+total+" özellik";
 el("noModules").hidden=count>0;
}
el("moduleQuery").oninput=el("moduleState").onchange=filterModules;

// Form değerlerini son kayıtla karşılaştır. Fark varsa kaydetme çubuğunu göster.
const baselines=new Map(),discards=new Map();
const formIds=["setupForm","xpform","greet","opsForm","shortForm","presenceForm","bioForm","lookForm","designForm","accessForm"];
let saved=null;
// Formun bütün değerlerini karşılaştırılabilir metne çevirir. Kaydedilmemiş değişiklik bununla
// anlaşılır.
// Çağıran: isDirty, settle.
function serialize(form){
 return JSON.stringify([form.dataset.touched||"",...[...form.elements].filter(f=>f.id!=="arrKind"&&f.type!=="button").map(f=>["checkbox","radio"].includes(f.type)?f.checked:f.value)]);
}
// Formun son kaydından farklı olup olmadığını bildirir.
// Çağıran: canFill, dirtyForm, arrivalStudio, design.js loadDesigner.
// Kullandığı: serialize.
const isDirty=id=>baselines.has(id)&&serialize(el(id))!==baselines.get(id);
// Başka bir işlemin yanıtı, yazılmakta olan formu silmesin.
// Sunucudan gelen veriyle formun doldurulmasına izin verir. Yazılmakta olan formu korur, az önce
// kaydedileni yeniler.
// Çağıran: paint, arrivalStudio, paintOps, drawPresence ve 1 yer daha.
// Kullandığı: isDirty.
const canFill=id=>saved===id||!isDirty(id);
// Formun şu anki hâlini son kayıt sayar ve vazgeçince çalışacak işlevi saklar.
// Çağıran: fill, load, drawShortcuts, manage.js drawSetupGroup ve 2 yer daha.
// Kullandığı: serialize, syncBar, home.js formFields.
function settle(id,discard){
 delete el(id).dataset.touched;
 baselines.set(id,serialize(el(id)));
 discards.set(id,discard);
 snapshots.set(id,formFields(el(id)));
 syncBar();
}
// Kaydedilmemiş değişikliği olan ilk formun kimliğini bulur.
// Çağıran: syncBar, held, #saveNow.onclick, #saveReset.onclick ve 4 yer daha.
// Kullandığı: isDirty.
const dirtyForm=()=>formIds.find(isDirty);
// Kaydetme çubuğunu ve değişiklik sayısını günceller.
// Çağıran: settle, held, sayfa açılışı, manage.js drawSetup ve 2 yer daha.
// Kullandığı: dirtyForm, home.js formDiff.
function syncBar(){
 const id=session&&dirtyForm();
 el("saveBar").hidden=!id;
 if(id)el("saveText").textContent=formDiff(id).length+" değişiklik kaydedilmedi.";
}
// Kayıt bekleyen form varken sayfadan ayrılmayı durdur.
// Kaydedilmemiş form varsa sayfa geçişini durdurur ve çubuğu dikkat çekecek biçimde sallar.
// Çağıran: #refresh.onclick, show, arrivalStudio, #arrCreate.onclick ve 8 yer daha.
// Kullandığı: dirtyForm, syncBar.
function held(){
 if(!session||!dirtyForm())return false;
 const bar=el("saveBar");
 syncBar();
 bar.classList.remove("nudge");void bar.offsetWidth;bar.classList.add("nudge");
 el("message").textContent="Önce değişiklikleri kaydet veya vazgeç.";
 clearTimeout(successTimer);
 successTimer=setTimeout(()=>{el("message").textContent="";},3500);
 return true;
}
for(const type of ["input","change","click"])document.addEventListener(type,()=>setTimeout(syncBar));
// Çubuktaki kaydet düğmesi değişen formu gönderir.
// Kullandığı: dirtyForm.
el("saveNow").onclick=()=>{const id=dirtyForm();if(id)el(id).requestSubmit();};
// Çubuktaki vazgeç düğmesi formu son kayda döndürür.
// Kullandığı: dirtyForm.
el("saveReset").onclick=()=>{const id=dirtyForm();if(id)discards.get(id)();};
window.addEventListener("beforeunload",e=>{if(session&&dirtyForm())e.preventDefault();});
// API yanıtından ana ekranı yenile.
// Sunucudan gelen durumla paneli baştan çizer. Yetkili, salt okunur ziyaretçi ve kurucu için ayrı
// ekran seçer.
// Çağıran: request, manage.js toggleEmergency, manage.js drawSetupGroup, home.js undoChange.
// Kullandığı: setting, drawModules, canFill, settle, chart, pageHeader ve 8 yer daha.
function paint(s) {
  painted=Date.now();
  el("hostTab").hidden=!s.canMonitor;
  el("presenceTab").hidden=!s.canProfile;
  el("sign").hidden = true;
  el("dashboard").hidden = el("exit").hidden = el("sessionChip").hidden = false;
  el("version").textContent = "v" + s.version;
  el("guild").textContent = el("serverName").textContent = s.name;
  el("initial").textContent=Array.from(s.name)[0]||"H";
  staff=s.level?s:null;
  if(staff){paintStaff(s);return;}
  el("navToggle").hidden=el("toModules").hidden=!!s.readonly;
  if(s.ui&&!uiWait)ui=s.ui;
  drawTiles(s);
  drawLayout(!!s.readonly);
  el("tabs").hidden=!!s.readonly;
  el("overview").classList.toggle("reader",!!s.readonly);
  pageHeader();
  if(s.readonly){
    show("overview");
    el("version").textContent="Salt okunur";
    activity=s.activity;
    chart();
    return;
  }
  details(s);
  drawPulse(s.presence);
  // Çevrimiçi üye grafiğini seçilen süreye göre yeniler.
  // Kullandığı: drawPulse.
  el("pulseRange").onchange=()=>drawPulse(s.presence);
  publishing(s);
  activity=s.activity;
  chart();
  if(canFill("xpform")){
    // Mesaj XP alanını kayıtlı değere döndürür ve son kayıt olarak işaretler.
    // Çağıran: paint.
    // Kullandığı: settle.
    const fill=()=>{el("xp").value=s.xp;settle("xpform",fill);};
    fill();
  }
  const labels=Object.fromEntries(s.modules.map(m=>[m.key,m.title]));
  Object.assign(labels,{log_preview_nsfw:"NSFW içerik göster",log_preview:"Log metni",reader:"Moderatör özeti",weekly_report:"Haftalık rapor",message_xp:"Mesaj XP",stats:"Ayrıntılı istatistik",protect:"Koruma",emergency:"Acil durum",presence:"Bot durumu",bio:"Profil açıklaması"});
  el("history").replaceChildren(...s.history.slice(0,8).map(([ts,actor,key,value])=>{
    const status=key in labels && !["message_xp","presence","bio"].includes(key) ? (Number(value)?"Açık":"Kapalı") : value;
    const line=item("p",(labels[key]||key)+" · "+status);
    line.append(item("small",new Date(ts*1000).toLocaleString("tr-TR")+" · "+nameOf(actor)));
    return line;
  }));
  if(!s.history.length) el("history").textContent="Henüz değişiklik yok.";
  el("security").replaceChildren(
    setting("log_preview","Log metni",s.log_preview,"Özel kanallar dahil silinen ve düzenlenen önbellekli mesajların tam metni yetkili loguna gönderilir."),
    setting("log_preview_nsfw","NSFW içerik göster",s.log_preview_nsfw,"Log metni açıkken yaş sınırlı kanalların metinlerini de gösterir. Medya kopyalanmaz."),
    setting("reader","Moderatör özeti",s.reader,"OAuth2 ile yalnızca genel istatistikleri açar."),
    setting("weekly_report","Haftalık rapor",s.weekly_report,"Pazartesi 09.00’dan sonra bot log kanalına gönderilir."),
    setting("stats","Ayrıntılı istatistik",s.stats,"Yıl özeti için kanal, saat ve birlikte geçirilen ses süresini saklar. Mesaj metni kaydedilmez. Kapatınca eski veriler silinmez."),
    setting("protect","Sohbet koruması",s.protect,"Kurallara aykırı mesajları siler."),
    setting("emergency","Acil durum",s.emergency,"Moderatör işlemlerini ve yeni başvuruları durdurur.")
  );
  mods=s.modules;
  drawModules();
  manageReady(s);
}
// Seçilen dönem ve ölçütle grafiği tekrar çiz.
// Genel bakıştaki etkinlik çubuklarını, ortalamayı ve zirveyi hesaplayıp çizer.
// Çağıran: paint, sayfa açılışı.
function chart(){
  const metric=Number(el("metric").value);
  const rows=activity.slice(-Number(el("period").value));
  if(!rows.length)return;
  const values=rows.map(r=>r[metric]), peak=Math.max(...values);
  el("summary").textContent="Günlük ortalama "+number.format(Math.round(values.reduce((a,b)=>a+b,0)/values.length))+" · Zirve "+number.format(peak);
  el("chart").replaceChildren(...rows.map(row=>{
    const n=row[metric],bar=item("div","",peak && n===peak?"bar peak":"bar");
    const fill=item("i","");
    fill.style.height=Math.max(2,98*n/Math.max(peak,1))+"px";
    bar.append(item("span",number.format(n)),fill,item("span",row[0]));
    return bar;
  }));
}
el("metric").onchange=el("period").onchange=chart;
// Mesaj başına XP ayarını sayfa yenilenmeden kaydeder.
// Kullandığı: request.
el("xpform").onsubmit=e=>{e.preventDefault();request("set",{key:"message_xp",value:Number(el("xp").value)});};
// Süren istek sayısı. Üstteki ilerleme çizgisi yalnızca yanıt gecikirse görünür.
let loads=0;
// API'ye tek istek gönderir. Yerel panelde oturumu başlıkta taşır, site üzerindeki panelde
// tarayıcının çerezi yeterlidir.
// Çağıran: request, manage.js call.
// Kullandığı: syncSession.
const send=async(action,more,auth)=>{
  const shown=!more.quiet&&!["live","wait","mock"].includes(action);
  let result;
  if(shown)document.body.classList.toggle("loadingPage",++loads>0);
  try{result=await fetch("/api",{method:"POST",redirect:"error",headers:{"Content-Type":"application/json",...(remote?{}:{"Authorization":"Bearer "+auth})},body:JSON.stringify({action,...more})});}
  finally{if(shown)document.body.classList.toggle("loadingPage",--loads>0);}
  if(session&&action!=="logout")syncSession(result);
  return result;
};
// Yanıt başlığındaki kalan süreyi alıp yerel sayaçla eşitler.
// Çağıran: send, request.
// Kullandığı: keepAlive.
function syncSession(result){
  const left=result.headers.get("X-Session-Left"),limit=result.headers.get("X-Session-Limit");
  if(limit!==null)limitAt=Date.now()+Number(limit)*1000;
  if(left!==null)keepAlive(Number(left));
}
// Kalan süreyi sunucu bildirir. Son iki dakikada uyar, süre dolunca ekranı temizle.
const WARN=120;
let deadline=0,limitAt=0,warned=false;
// Oturum bitişini yeniden hesaplar. Süre uzadıysa uyarıyı kapatır ve sayacı başlatır.
// Çağıran: syncSession, request, sayfa açılışı.
// Kullandığı: watchExpiry, drawSession.
function keepAlive(left=900){
  clearTimeout(timeout);
  deadline=Date.now()+left*1000;
  if(left>WARN){warned=false;el("expiry").close();}
  watchExpiry();
  drawSession();
}
// Süre bitmeden iki dakika önce uyarır, bitince paneli temizler. Zamanlayıcıyı yalnızca gerektiği
// ana kurar.
// Çağıran: keepAlive, sayfa açılışı.
// Kullandığı: reset, dirtyForm, clock.
function watchExpiry(){
  clearTimeout(timeout);
  if(!session)return;
  const left=Math.ceil((deadline-Date.now())/1000);
  if(left<=0){
    reset();
    if(remote)location.replace("/?login=expired");
    else el("message").textContent="Oturum sona erdi. /webpanel ile yeni kod al.";
    return;
  }
  if(left>WARN){timeout=setTimeout(watchExpiry,(left-WARN)*1000);return;}
  if(!warned){
    warned=true;
    el("expiryNote").textContent=dirtyForm()?"Kaydedilmemiş değişikliklerin var. Süre dolarsa silinir.":"";
    el("expiryRenew").hidden=el("expiryRenew").disabled=false;
    el("expiry").showModal();
    el("expiryRenew").focus();
  }
  el("expiryLeft").textContent=clock(left);
  timeout=setTimeout(watchExpiry,1000);
}
// Uyuyan sekmenin sayacı geri kalır. Görünür olunca süreyi yeniden hesapla.
document.addEventListener("visibilitychange",()=>{if(!document.hidden&&session&&deadline){watchExpiry();drawSession();}});
// Üst çubuktaki sayaç. Kendi başına istek göndermez, sunucunun son bildirdiği süreyi sayar.
// Saniyeyi dakika ve saniye olarak yazar.
// Çağıran: watchExpiry, drawSession.
const clock=s=>Math.floor(s/60)+":"+String(s%60).padStart(2,"0");
// Verilen ana kaç saniye kaldığını, sıfırın altına inmeden hesaplar.
// Çağıran: drawSession.
const remaining=at=>Math.max(0,Math.ceil((at-Date.now())/1000));
// Üst çubuktaki süreyi ve açık olan oturum kutusunu çizer. Sekiz saatlik sınıra gelindiyse uzatma
// düğmesini gizler.
// Çağıran: keepAlive, sayfa açılışı.
// Kullandığı: clock, remaining.
function drawSession(){
  if(!session||!deadline||document.hidden)return;
  const left=remaining(deadline),limit=remaining(limitAt);
  el("sessionLeft").textContent=clock(left);
  el("sessionChip").classList.toggle("low",left<=WARN);
  if(!el("sessionBox").matches(":popover-open"))return;
  el("idleLeft").textContent=clock(left);
  el("idleMeter").value=left;
  const minutes=Math.floor(limit/60);
  el("limitLeft").textContent=!limitAt?"—":minutes>=60?Math.floor(minutes/60)+" sa "+minutes%60+" dk":clock(limit);
  el("limitMeter").value=limit;
  // Süre 8 saat sınırına dayandıysa uzatma bir şey değiştirmez.
  const capped=limitAt>0&&limit-left<=1;
  el("sessionRenew").hidden=capped;
  el("sessionNote").textContent=capped?"8 saatlik sınıra yaklaştın, süre uzatılamaz. Değişikliklerini kaydedip yeniden giriş yap.":"Panelde yaptığın her işlem süreyi 15 dakikaya tamamlar."+(limitAt?" Oturum en geç "+new Date(limitAt).toLocaleTimeString("tr-TR",{timeZone:"Europe/Istanbul",hour:"2-digit",minute:"2-digit"})+" saatinde kapanır.":"");
}
setInterval(drawSession,1000);
el("sessionBox").addEventListener("toggle",drawSession);
// Oturumu kullanıcı isteyince uzatır ve bu sırada düğmeyi kilitler.
// Kullandığı: manage.js call, manage.js say, manage.js failed.
el("sessionRenew").onclick=async()=>{
  el("sessionRenew").disabled=true;
  try{await call("renew");say("Oturum süresi yenilendi.");}
  catch(err){failed(err);}
  finally{el("sessionRenew").disabled=false;}
};
// Süre uyarısını uzatmadan kapatır.
el("expiryBack").onclick=()=>el("expiry").close();
// Uyarı penceresinden oturumu uzatır. Sınır yüzünden süre artmadıysa bunu açıklar.
// Kullandığı: manage.js call, manage.js say.
el("expiryRenew").onclick=async()=>{
  el("expiryRenew").disabled=true;
  try{
    await call("renew");
    const left=Math.ceil((deadline-Date.now())/1000);
    if(left<=WARN){
      el("expiryRenew").hidden=true;
      el("expiryNote").textContent="8 saatlik oturum sınırına ulaştın, süre uzatılamaz. Panele dönüp değişikliklerini kaydet.";
    }
    else if(left<840)say("8 saat sınırı nedeniyle oturum "+Math.floor(left/60)+" dakika sonra kapanacak.",7);
    else say("Oturum 15 dakika uzatıldı.");
  }catch(err){
    if(session)el("expiryNote").textContent=err.message;
  }finally{el("expiryRenew").disabled=false;}
};
// Sayfa açan istekler ve ait oldukları sayfalar. Boş ad, birden çok sayfanın ortak verisidir.
const READS={status:"",notes:"notebook",presence:"presence",shortcuts:"shortcuts",flows:"flows",systems:"systems",autoRules:"autoMod",ops:["community","records","settings","stats"],inspect:"inspect",system:"system"};
const PENDING="İşlem sürüyor…";
let writes=0;
// İstenen verinin ait olduğu sayfanın hâlâ açık olup olmadığını bildirir.
// Çağıran: request.
const readOpen=action=>!READS[action]||[READS[action]].flat().some(id=>!el(id).hidden);
// Yüklenemeyen sayfada nedeni ve yeniden deneme düğmesini gösterir. Boş metin uyarıyı kaldırır.
// Çağıran: reset, request, show, manage.js loadPage.
function loadFailed(text,retry=null){
  el("loadError").hidden=!text;
  el("loadText").textContent=text;
  el("loadRetry").onclick=retry&&(()=>{loadFailed("");retry();});
}
// İstekleri tek noktadan gönder. Oturum bilgisini konsola yazma.
// Eski panel sayfalarının bütün işlemleri buradan geçer. Gelen verinin türüne göre ilgili ekran
// yenilenir ve sonuç mesajı yazılır.
// Çağıran: setting, moduleSwitch, #xpform.onsubmit, #login.onsubmit ve 19 yer daha.
// Kullandığı: reset, paint, send, syncSession, keepAlive, show ve 17 yer daha.
async function request(action,more={},state="") {
  // Sayfa açan istekler birbirini ve kayıtları beklemez. Aynı anda yalnızca tek değişiklik gönderilir.
  const read=action in READS;
  if(!read){
    if(busy){say("Önceki işlem sürüyor. Bitince yeniden dene.");return;}
    busy=true;writes++;
    clearTimeout(successTimer);
    el("message").textContent=session?PENDING:"Bağlanılıyor…";
  }
  const mark=writes,auth=state || (action==="login" ? el("code").value.trim() : session);
  if(!read)el("code").value="";
  try {
    const result=await send(action,more,auth);
    // Geç gelen eski yanıt, yeni açılan oturuma dokunmasın.
    if(session!==auth && !["login","oauth"].includes(action))return;
    if ([401,403].includes(result.status)) {
      reset();
      if(remote){location.replace("/?login=expired");return;}
      throw Error("Kod veya oturum geçersiz. /webpanel ile yenisini al.");
    }
    if(!result.ok && ["preview","clean"].includes(action)) throw Error("Bakım servisini kontrol et ve önizlemeyi yenile.");
    if (result.status===409) throw Error("Önce Discord mesaj içeriği erişimini aç.");
    const data=await result.json().catch(()=>({}));
    if (!result.ok) throw Error(data.problem||(read?"Sayfa yüklenemedi.":"İşlemin tamamlandığı doğrulanamadı. Yenile düğmesine basıp sonucu kontrol et."));
    if(read){
      if(session!==auth)return;
      // Bu sırada kayıt yapıldıysa eldeki veri eskidir, yenisini al.
      if(mark!==writes)return request(action,more);
      if(!more.quiet&&readOpen(action))loadFailed("");
    }
    saved={presenceSave:"presenceForm",bioSave:"bioForm",arrivalSave:"greet",opsSave:"opsForm",set:more.key==="message_xp"?"xpform":null}[action]||null;
    if(session && data.presence)drawPresence(data.presence);
    if(session && data.shortcuts)drawShortcuts(data.shortcuts);
    if(session && data.systems)drawSystems(data.systems,more.op);
    if(session && data.flows){
      if(action!=="flowTest")drawFlows(data.flows);
      el("flowResult").textContent=action==="flowTest"?"Deneme · "+data.trial+" (işlem uygulanmadı)":data.trial;
    }
    if(session && data.noteHistory)showVersions(data);
    if(session && data.notes){
      noteList=data.notes;el("noteVersions").replaceChildren();
      if(action==="noteSave")editNote(null);
      drawNotes();
      if(folder)await syncNotes();
    }
    if(session && data.autoRules) renderAuto(data.autoRules,data.autoInfo);
    if(session && data.ops)paintOps(data.ops);
    if(session && data.structure)downloadFile("sunucu-yapisi.json",JSON.stringify(data.structure,null,2),"application/json");
    if(session && data.inspection) renderInspection(data);
    if(session && data.system) renderHost(data.system);
    if(session && data.plan){
      const p=data.plan;
      const note=p.count+" eski paket · yaklaşık "+bytes(p.bytes);
      el("estimate").textContent=p.packages+" doğrulanmış paket ("+bytes(p.total)+") · "+note;
      if(p.count) review("Eski paketler silinsin mi?",note+" silinecek. Bu işlem geri alınamaz. Onay 60 saniye geçerli.","clean",{nonce:data.nonce});
    }
    if(session && data.cleaned!==undefined){
      el("estimate").textContent=data.cleaned+" paket temizlendi.";
      setTimeout(refreshHost,100);
    }
    if(data.authorize){location.assign(data.authorize);return;}
    if (data.session) {
      session=data.session;
      keepAlive();
      syncSession(result);
    }
    if(action==="schedule"){el("announce").reset();guard(loadCalendar());}
    if (data.state && session) {
      paint(data.state);
      if(remote && !data.state.readonly && location.search==="?renk=1"){
        history.replaceState(null,"","/panel");
        setTimeout(()=>{
          if(!session) return;
          show("inspect");
          el("studio").scrollIntoView({block:"center"});
        },0);
      }
    }
    if(["systemsSave","presenceSave","bioSave","arrivalSave","arrivalTest","introCreate","counterInstall","arrivalAccess","introPublish","shortcutsSave","noteSave","noteDone","autoSave","autoPolicy","restoreRole","routeLog","guestAuto","ticketReply","snapshot","restoreName","opsSave","palette","set","schedule","cancel","welcome"].includes(action))say("Değişiklik kaydedildi.",3.5);
  } catch (err) {
    const text=err instanceof TypeError ? "Bağlantı kesildi. İnternetini kontrol edip yeniden dene." : err.message;
    if(["preview","clean"].includes(action)) el("estimate").textContent=text;
    if(action==="systemsSave")el("sysError").textContent=text;
    if(!session)el("message").textContent=text;
    else if(!read)say(text,8);
    else if(!more.quiet && session===auth && readOpen(action))loadFailed(text,()=>request(action,more));
  } finally {
    saved=null;
    if(!read){
      busy=false;writes++;
      if([PENDING,"Bağlanılıyor…"].includes(el("message").textContent))el("message").textContent="";
    }
  }
}
// Discord'dan alınan tek kullanımlık kodla oturum açar.
// Kullandığı: request.
el("login").onsubmit=e=>{e.preventDefault();request("login");};
// Oturumu sunucuda da kapatır. Süren başka bir işlem çıkışı bekletmez.
// Kullandığı: send, reset, manage.js say.
el("exit").onclick=async()=>{
  const button=el("exit");
  button.disabled=true;
  try{
    const result=await send("logout",{},session);
    // 401 ve 403, oturumun sunucuda zaten kapalı olduğunu gösterir.
    if(!result.ok&&![401,403].includes(result.status))throw Error();
  }catch{
    if(session)say("Çıkış yapılamadı. Bağlantını kontrol edip yeniden dene.",8);
    return;
  }finally{button.disabled=false;}
  try{reset();}
  finally{if(remote)location.replace("/");}
};
// Açık olan sayfanın verisini yeniden ister. Kaydedilmemiş form varsa önce onu hatırlatır.
// Kullandığı: held, request, manage.js reloadManage.
el("refresh").onclick=()=>{
  if(held())return;
  if(readOpen("ops"))request("ops");
  if(reloadManage()&&el("records").hidden)return;
  request(!el("presence").hidden?"presence":!el("shortcuts").hidden?"shortcuts":!el("flows").hidden?"flows":!el("systems").hidden?"systems":!el("notebook").hidden?"notes":!el("autoMod").hidden?"autoRules":!el("inspect").hidden?"inspect":el("system").hidden?"status":"system");
};
window.addEventListener("pagehide",reset);

const params=new URLSearchParams(location.search);
if(!remote && location.search){
  history.replaceState(null,"","/");
  if(params.get("code") && params.get("state")) request("oauth",{code:params.get("code")},params.get("state"));
  else el("message").textContent="Discord onayı alınamadı. /webpanel ile yeni kod al.";
}

let people = [];
// Kimliği verilen üyenin adını bulur. Listede yoksa kimliği döndürür.
// Çağıran: paint, paintOps, drawFlows.
const nameOf=id=>people.find(p=>p[0]===String(id))?.[1]||String(id);
// Sekme seçimini ilgili içerik bölümüyle eşleştir.
const pageHints={
  watch:"Seste ve çevrimiçi olanlar, 10 saniyede bir yenilenir",
  look:"Tanıtım sitesinin renklerini ve yazılarını düzenle",
  previews:"Botun gönderdiği tüm mesajları ve kartları gör",
  roster:"Üyeleri bul, sicilini incele ve işlem yap",
  applications:"Bekleyen üyelik başvurularını incele ve karara bağla",
  tickets:"Talepleri oku, yanıtla, yetkiliye ver ve kapat",
  draws:"Çekiliş aç, düzenle ve sonuçlandır",
  reports:"Üyelerin bildirdiği mesajları incele ve sonuçlandır",
  designer:"Mesajı önizleme üzerinde düzenle, şablon olarak sakla ve gönder",
  changelog:"Panelde yapılan işlemleri süz, ayar değişikliklerini geri al",
  channels:"Kanalları kilitle, temizle ve mesaj gönder",
  setup:"Komutla yapılan tüm sunucu ayarları",
  notebook:"Kurucuya özel Markdown notları ve hatırlatmalar",
  shortcuts:"Metin kısayolları ve kanal izinleri",
  flows:"Kuralları dene, etkinleştir ve sonuçları izle",
  systems:"Koruma, uyarı, market, turnuva ve duyuru ayarları",
  autoMod:"Discord filtrelerini yönet",
  features:"Sunucunda kullanacağın özellikleri seç ve ayarla",
  overview:"Etkinlik, yoğun saatler ve sıralama",
  access:"Yönetici ve moderatörlerin panel girişini yönet",
  work:"Bildirim, talep, başvuru ve itirazlar tek listede, en acili en üstte",
  team:"İzinleri gir, işleri devret ve ekibe not bırak",
  staffHome:"İlgilenmen gereken işler ve son durum",
  banned:"Yasaklı hesapları incele, gerekirse yasağı kaldır",
  stats:"Ses, mesaj, kanal ve üye liderleri",
  community:"Üye sıralaması, Basri Coin ve casino sonuçları",
  cases:"Ceza kayıtlarını süz, itirazları karara bağla",
  calendar:"Duyuru, etkinlik, kart ve çekilişleri aynı takvimde planla",
  records:"Son 7 günün loglarında ara ve kayıt kanallarını yönet",
  inspect:"İzinleri incele ve renk paletini yönet",
  publish:"Karşılama, veda ve tanıtım mesajlarını tasarla",
  presence:"Oynuyor, dinliyor, izliyor ekranlarını ve profil açıklamasını düzenle",
  settings:"Koruma, gizlilik, sunucu tercihleri ve kanal yedeği",
  system:"CPU, bellek ve disk kullanımı"
};
// Menü düğmesinin adını bekleyen iş sayısı olmadan al.
// Düğmedeki simgeyi ve sayıyı atlayıp yalnızca sayfa adını döndürür. Birkaç sayfayı temsil eden
// menü düğmesinde sayfanın kendi kısa adı data-short ile gelir.
// Çağıran: pageHeader, manage.js drawFinder, home.js drawPins.
const pageName=button=>button.dataset.short||[...button.childNodes].filter(n=>n.nodeType===3).map(n=>n.data).join("").trim();
// Aynı bölümdeki sayfaları başlığın altında sekme olarak gösterir. Menüde yalnızca ilk sayfa durur.
// Çağıran: pageHeader.
// Kullandığı: pageName, show, icons.js glyph.
function drawPageTabs(current){
  const lead=current?.dataset.in||current?.dataset.page;
  const pages=staff||!lead?[]:[...document.querySelectorAll('#tabs button[data-page="'+lead+'"],#tabs button[data-in="'+lead+'"]')].filter(b=>!b.hidden);
  for(const button of document.querySelectorAll("#tabs button[data-page]"))button.classList.toggle("within",pages.length>1&&button!==current&&button.dataset.page===lead);
  el("pageTabs").hidden=pages.length<2;
  el("pageTabs").replaceChildren(...(pages.length<2?[]:pages.map(source=>{
    const button=item("button","");
    button.type="button";
    button.append(glyph(source.dataset.icon),pageName(source));
    button.setAttribute("aria-pressed",String(source===current));
    // Bölümün seçilen sayfasını açar.
    // Kullandığı: show.
    button.onclick=()=>show(source.dataset.page);
    return button;
  })));
  el("pageTabs").querySelector('[aria-pressed="true"]')?.scrollIntoView({block:"nearest",inline:"center"});
}
// Üstteki başlığı, kısa açıklamayı ve sabitlenen sayfaları açık ekrana göre yeniler.
// Çağıran: paint, show.
// Kullandığı: navButtons, about, pageName, icons.js mark, home.js drawPins.
function pageHeader(){
  const inside=!el("plugin").hidden, m=inside&&mods.find(x=>x.key===plugin);
  for(const id of ["pluginBack","headIcon","headSwitch"])el(id).hidden=!m;
  drawPins();
  const current=navButtons().find(b=>b.getAttribute("aria-pressed")==="true"),fold=current?.closest("details");
  if(fold)fold.open=true;
  drawPageTabs(m?null:current);
  if(m){
    el("headIcon").replaceChildren(mark(about(m.key)[0]));
    el("heading").textContent=m.title;
    el("subtitle").textContent=about(m.key)[1];
    return;
  }
  if(!current)return;
  el("heading").textContent=pageName(current);
  el("subtitle").textContent=pageHints[current.dataset.page];
}
// Dar ekrandaki yan menüyü, arka gölgeyi ve erişilebilirlik bilgisini birlikte değiştirir.
// Çağıran: #navToggle.onclick, #shade.onclick, sayfa açılışı, show ve 1 yer daha.
function menuOpen(open){
 document.body.classList.toggle("navOpen",open);
 el("shade").hidden=!open;
 el("navToggle").setAttribute("aria-expanded",String(open));
 el("navToggle").setAttribute("aria-label",open?"Menüyü kapat":"Menüyü aç");
}
// Menü düğmesi yan menüyü açar veya kapatır.
// Kullandığı: menuOpen.
el("navToggle").onclick=()=>menuOpen(el("shade").hidden);
// Menü dışına dokunulunca menüyü kapatır.
// Kullandığı: menuOpen.
el("shade").onclick=()=>menuOpen(false);
document.addEventListener("keydown",e=>{if(e.key==="Escape")menuOpen(false);});
// Genel bakıştan modül kataloğuna götürür.
// Kullandığı: show.
el("toModules").onclick=()=>show("features");
// Modül sayfasından kataloğa döndürür.
// Kullandığı: show.
el("pluginBack").onclick=()=>show("features");
// Paneldeki sayfa geçişlerinin merkezidir. Yetkiyi ve kaydedilmemiş formu denetler, sayfayı açar ve
// gereken veriyi ister.
// Çağıran: reset, drawModules, drawPlugin, paint ve 23 yer daha.
// Kullandığı: navButtons, drawPlugin, held, request, pageHeader, menuOpen ve 1 yer daha.
function show(id,key=null) {
  if(held())return;
  id=movedPages[id]||id;
  // Geri tuşu veya adres, yetkiliye açık olmayan bir sayfaya götürmesin.
  if(staff&&!staff.pages.includes(id))id="staffHome";
  menuOpen(false);
  window.scrollTo(0,0);
  loadFailed("");
  if(session && !staff && painted && statePages.includes(id) && Date.now()-painted>60000)request("status",{quiet:true});
  if(id==="notebook" && session)request("notes");
  if(id==="presence" && session)request("presence");
  if(id==="shortcuts" && session)request("shortcuts");
  if(id==="flows" && session)request("flows");
  if(id==="systems" && session)request("systems");
  if(id==="autoMod" && session) request("autoRules");
  if(READS.ops.includes(id) && session && !staff) request("ops");
  if(id==="inspect" && session) request("inspect");
  if(id==="system" && session) request("system");
  document.querySelectorAll(".page").forEach(page => page.hidden = page.id !== id);
  plugin=key;
  navButtons().forEach(b => b.setAttribute("aria-pressed", String(b.dataset.page===(key?"features":id))));
  if(key)drawPlugin();
  pageHeader();
  openManage(id,key);
}
// Menü düğmesini kendi sayfasına bağlar.
// Kullandığı: show.
document.querySelectorAll("#tabs button[data-page]").forEach(b => b.onclick = () => show(b.dataset.page));
// Gezinme bağlantısını oluştur.
// Yeni sekmede açılan bağlantı kurar. noopener, açılan sitenin panele erişmesini önler.
// Çağıran: details, paintOps, manage.js drawMember, archive.js logLine ve 5 yer daha.
function link(text, url) {
  const a = item("a", text);
  a.href = url;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  return a;
}
// Hücreleri tek satırda birleştir.
// Verilen parçaları tek satırlık kayıt olarak yan yana koyar.
// Çağıran: person, details, publishing, renderInspection.
function row(...nodes) {
  const line = item("div", "", "entry");
  line.append(...nodes);
  return line;
}
// Üye satırında kimlik, puan ve bakiyeyi gösterime hazırla.
// Üyenin sırasını, adını, XP ve coin bilgisini satıra dönüştürür. Kısa görünümde kimlik ve coin
// yazılmaz.
// Çağıran: filterMembers, details.
// Kullandığı: row, manage.js openMember.
function person([id,name,xp,coins],index,compact=false) {
  const profile=item("button",name,"plainLink");
  // Üyenin ayrıntı kartını açar.
  // Kullandığı: manage.js openMember.
  profile.onclick=()=>openMember(id);
  if (!compact) profile.append(item("small",id));
  const result=row(item("span",String(index+1).padStart(2,"0"),"place"), profile, item("b",number.format(xp)+" XP"));
  if (!compact) result.append(item("span",number.format(coins)+" BC","coin"));
  return result;
}
// Türkçe büyük ve küçük harfleri doğru eşleştirerek aramayı kolaylaştırır.
// Çağıran: filterModules, filterMembers, filterPages ve 5 yer daha.
const lower = str => str.toLocaleLowerCase("tr-TR");
// Arama ve sıralamayı sunucudan gelen üye listesine uygula.
// Üyeleri seçilen puana göre sıralar, sonra ad veya kimlikte arar. Sıra numarası arama yapılınca
// değişmez.
// Çağıran: sayfa açılışı, details.
// Kullandığı: person, lower.
function filterMembers() {
  const q=lower(el("membersearch").value.trim()), key=Number(el("sort").value);
  const matches=[...people].sort((a,b)=>b[key]-a[key])
    .map((member,index)=>({member,index}))
    .filter(({member:[id,name]})=>lower(name+" "+id).includes(q));
  el("members").replaceChildren(...matches.map(({member,index})=>person(member,index)));
  if (!matches.length) el("members").textContent="Eşleşen üye yok.";
}
el("membersearch").oninput=el("sort").onchange=filterMembers;
// Panel ayrıntılarını gelen veriyle eşitle.
// Genel bakıştaki liderleri, bot sağlığını, ekonomiyi ve saat dağılımını gelen durumla doldurur.
// Çağıran: paint.
// Kullandığı: link, row, person, filterMembers, manage.js memberLink.
function details(s) {
  const h=s.health, e=s.economy;
  people=s.people;
  const leaders=people.filter(p=>p[2]>0).slice(0,3);
  el("leaders").replaceChildren(...leaders.map((m,i)=>person(m,i,true)));
  if (!leaders.length) el("leaders").textContent="Sezonun ilk XP puanı bekleniyor.";
  const meter=item("progress","");
  meter.max=100; meter.value=h.used; meter.setAttribute("aria-label","Disk kullanımı");
  el("health").replaceChildren(
    row(item("span","Disk · "+number.format(h.free)+" GiB boş"), item("b","%"+h.used)),meter,
    row(item("span","Veritabanı"),item("b",number.format(h.db)+" MiB")),
    row(item("span","Discord gecikmesi"),item("b",h.ping==null?"—":h.ping+" ms")));
  el("health").append(item("strong","Son komutlar"));
  for (const [name,ms] of h.commands || []) el("health").append(row(item("span","/"+name),item("b",ms+" ms")));
  if (!h.commands?.length) el("health").append(item("small","Henüz ölçüm yok"));
  el("health").append(item("strong","Beklenmeyen komut hataları"));
  for (const [stamp,name] of h.errors || []) el("health").append(row(item("span",name),item("small",new Date(stamp*1000).toLocaleString("tr-TR"))));
  if (!h.errors?.length) el("health").append(item("small","Kayıt yok"));
  el("economy").replaceChildren(...[["Toplam BC",e.cash],["Bankada BC",e.bank],["Hesaplar",e.accounts],["Kozmetikler",e.items]].map(([key,value])=>{
    const tile=item("div","",number.format(value).length > 8 ? "metric wide" : "metric");
    tile.append(item("span",key),item("b",number.format(value)));
    return tile;
  }));
  const hours=s.hourly||[], peak=Math.max(0,...hours);
  el("hours").replaceChildren(...hours.map((n,i)=>{
    const cell=item("div",String(i).padStart(2,"0"),"hour");
    cell.dataset.tone=String(Math.ceil(4*n/Math.max(1,peak)));
    cell.title=i+".00 · "+n+" mesaj";
    cell.setAttribute("aria-label",cell.title);
    cell.tabIndex=0;
    // Seçilen saatteki mesaj sayısını yazar. Klavye odağı da aynı işlevi kullanır.
    cell.onfocus=cell.onclick=()=>{el("peak").textContent=cell.title;};
    return cell;
  }));
  el("peak").textContent=peak?"Zirve · "+hours.indexOf(peak)+".00 · "+number.format(peak)+" mesaj":"Henüz mesaj verisi yok.";
  el("traffic").replaceChildren(...(s.traffic||[]).map(([id,count])=>row(link("#"+(new Map(s.channels).get(id)||id),"https://discord.com/channels/"+s.guildId+"/"+id),item("b",number.format(count)+" mesaj"))));
  el("staff").replaceChildren(...(s.staff||[]).map(([id,n])=>row(memberLink(id),item("b",number.format(n)+" kayıt"))));
  if(!el("staff").childElementCount) el("staff").textContent="Henüz kayıt yok.";
  if(s.samples?.length){
    const first=s.samples[0], last=s.samples.at(-1);
    const pings=s.samples.map(r=>r[1]).filter(Number.isFinite);
    el("health").append(item("small",s.samples.length+" saatlik ölçüm · Üye farkı "+(last[3]-first[3])+" · DB farkı "+number.format((last[2]-first[2])/1048576)+" MiB"+(pings.length?" · En yüksek "+Math.max(...pings)+" ms":"")));
  }
  filterMembers();
}

// İşlemi göndermeden önce ayrıntıları onay için göster.
// Geri dönüşü zor işlemlerden önce ne olacağını gösteren ortak onay penceresini açar.
// Çağıran: moduleSwitch, request, paintOps ve 17 yer daha.
// Kullandığı: request.
function review(title,detail,action,data){
  const d=el("confirm");
  d.returnValue="";
  el("question").textContent=title;
  el("detail").textContent=detail;
  // Kullanıcı onayladıysa saklanan işlemi sunucuya yollar.
  // Kullandığı: request.
  d.onclose=()=>{if(d.returnValue==="ok" && session)request(action,data);};
  d.showModal();
}
// Duyuru ayarlarını ve yayın seçeneklerini güncelle.
// Duyuru kanallarını ve karşılama stüdyosunu yeniler. Bekleyen duyurular takvimde durur.
// Çağıran: paint.
// Kullandığı: arrivalStudio.
function publishing(s){
  const channels=new Map(s.channels || []);
  const target=el("target").value;
  el("target").replaceChildren(new Option("Kanal seç",""),...Array.from(channels,([id,name])=>new Option("#"+name,id)));
  // Yazılmakta olan duyurunun kanalı, veri yenilenince boşalmasın.
  if(channels.has(target))el("target").value=target;
  arrivalStudio(s);
  // Metin değişince artık geçerli olmayan önizleme mesajını temizler.
  el("format").onchange=el("body").oninput=()=>{el("preview").textContent="";};
  el("body").oninput();
}
// Duyurunun zamanını, uzunluğunu ve tekrarlarını denetleyip onaya sunar. Son yayın da otuz günlük
// sınırın içinde olmalıdır.
// Kullandığı: review, announcement, archive.js readMoment.
el("announce").onsubmit=e=>{
  e.preventDefault();
  const due=readMoment(el("due").value)*1000;
  if(!Number.isFinite(due) || due<=Date.now() || due>Date.now()+2592000000){
    el("preview").textContent="Önümüzdeki 30 gün içinde bir zaman seç.";return;
  }
  const body=announcement();
  if(body.length>300 || !el("body").value.trim()){el("preview").textContent="Başlık dahil 1–300 karakter gir.";return;}
  const lead=Number(el("lead").value),repeat=Number(el("repeat").value);
  if(due+(repeat-1)*604800000>Date.now()+2592000000){el("preview").textContent="Son yayın da 30 gün içinde olmalı.";return;}
  review("Duyuru planlansın mı?",el("repeat").selectedOptions[0].text+" · "+el("lead").selectedOptions[0].text+" · "+el("target").selectedOptions[0].text+" · "+when(due/1000)+" TSİ · "+body,"schedule",{body,repeat,lead,due:Math.floor(due/1000),channel:el("target").value});
};
const arrThemes={Ottoman:["#471929","#b87b39"],Galaksi:["#322064","#6773dd"],Okyanus:["#115076","#1ab8ab"],Neon:["#66208d","#146dba"],Sakura:["#842959","#eb98ab"],Gaming:["#18294b","#138473"],Minimal:["#262834","#505667"]};
const arrKeys=["enabled","skip","embed","card","bold","channel","title","subtitle","theme","ring","color","body"];
// Karşılama ayarının adından ilgili form alanını bulur.
// Çağıran: read, load.
const arrField=k=>el(k==="body"?"template":"arr"+k[0].toUpperCase()+k.slice(1));
// Karşılama, veda, özel mesaj ve tanıtım düzenleyicisini kurar. İç işlevler aynı çizim yüzeyini ve
// görseli paylaşır.
// Çağıran: publishing.
// Kullandığı: isDirty, canFill, settle, held, request, review ve 1 yer daha.
function arrivalStudio(s){
 if(!s.arrivals||!canFill("greet"))return;
 const kind=el("arrKind"),form=el("greet"),canvas=el("arrCanvas"),ctx=canvas.getContext("2d");
 let bg,bitmap,revision=0,loaded;
 const example={"üye":"@Deniz","isim":"Deniz","sunucu":s.name,"üye_sayısı":s.members,"tarih":new Date().toLocaleDateString("tr-TR"),"hesap_yaşı":"365 gün","davet_eden":"Ada","davet_sayısı":"3","kurallar":"#kurallar","kayıt":"#kayıt-talep"};
 // Metindeki yer tutucuları örnek üye bilgileriyle değiştirir. Bilinmeyen yer tutucuyu olduğu gibi
 // bırakır.
 // Çağıran: preview.
 const sub=t=>t.replace(/\{([^}]+)\}/g,(m,k)=>Object.hasOwn(example,k)?example[k]:m);
 // Başlık ve görselde etiket çalışmadığı için {üye} yerine düz adı yazar.
 // Çağıran: preview.
 // Kullandığı: sub.
 const plain=t=>sub(t.replaceAll("{üye}","{isim}"));
 // Düzenleyicideki bütün alanları kaydedilecek nesneye toplar.
 // Çağıran: preview, arrivalStudio.
 // Kullandığı: arrField.
 function read(){return Object.fromEntries(arrKeys.map(k=>{const f=arrField(k);return [k,f.type==="checkbox"?f.checked:f.value];}));}
 // Mesaj metnini ve kart görselini kaydetmeden tarayıcıda çizer.
 // Çağıran: loadImage, load, arrivalStudio, #arrClear.onclick.
 // Kullandığı: sub, read.
 function preview(){
  const a=read(),approval=kind.value==="approval",title=approval?"Başvurun onaylandı":plain(a.title);
  example.üye={join:"@Deniz",leave:"@Deniz (Deniz)"}[kind.value]||"Deniz";
  el("arrHeading").textContent=a.embed||approval?title:"";
  el("arrBubble").classList.toggle("arrEmbedded",a.embed);
  el("sample").textContent=sub(a.body)+(approval?"\n\n🚀 Sunucuda /kayıt yaz. Rengini seç, oyun rolünü al, ekip kur.\n❓ Bütün komutlar için /yardım kullan.":"");
  el("charCount").textContent=a.body.length+" / 1000";
  canvas.hidden=!a.card;
  const grad=ctx.createLinearGradient(0,0,900,400);
  arrThemes[a.theme].forEach((v,j)=>grad.addColorStop(j,v));
  ctx.fillStyle=grad;ctx.fillRect(0,0,900,400);
  if(bitmap)ctx.drawImage(bitmap,0,0,900,400);
  ctx.fillStyle="#0a0d1ea3";ctx.beginPath();ctx.roundRect(21,21,858,358,24);ctx.fill();
  ctx.beginPath();ctx.arc(450,137,85,0,2*Math.PI);ctx.fillStyle="#191c32";ctx.fill();ctx.lineWidth=6;ctx.strokeStyle=a.ring;ctx.stroke();
  ctx.textAlign="center";ctx.textBaseline="middle";ctx.fillStyle=a.ring;ctx.font="bold 60px sans-serif";ctx.fillText(kind.value==="intro"?s.name.slice(0,1):"D",450,137);
  ctx.fillStyle=a.color;ctx.font=(a.bold?"bold ":"")+"40px sans-serif";ctx.fillText(title,450,272,790);ctx.font="25px sans-serif";ctx.fillText(plain(a.subtitle),450,327,790);
 }
 // Seçilen görseli yükler. Bu sırada başka görsel seçildiyse eski sonucu atar.
 // Çağıran: load, #arrFile.onchange.
 // Kullandığı: preview.
 async function loadImage(blob){
  const n=++revision;
  const img=await createImageBitmap(blob);
  if(n!==revision){img.close();return;}
  bitmap?.close();bitmap=img;preview();
 }
 // Seçilen mesaj türünün kayıtlı ayarını forma ve önizlemeye yerleştirir.
 // Çağıran: arrivalStudio.
 // Kullandığı: settle, arrField, preview, loadImage.
 function load(){
  revision++;bitmap?.close();bitmap=null;bg=undefined;
  el("arrFile").value="";
  const k=loaded=kind.value,a=s.arrivals[k];
  el("arrTheme").replaceChildren(...Object.keys(arrThemes).map(t=>new Option(t,t)));
  el("arrChannel").replaceChildren(new Option("Kanal seç",""),...s.channels.map(([id,n])=>new Option("#"+n,id)));
  for(const key of arrKeys){const f=arrField(key);if(f.type==="checkbox")f.checked=a[key];else f.value=a[key];}
  el("arrTarget").hidden=["approval","dm"].includes(k);
  el("arrTitle").disabled=k==="approval";
  el("arrCreate").hidden=el("arrPost").hidden=k!=="intro";el("arrAccess").hidden=!["join","leave"].includes(k);
  el("arrNote").textContent=k==="intro"?"Kaydettikten sonra yayımla. Aynı kanaldaki tanıtım güncellenir. Kapatmak eski mesajı silmez.":"Önizlemede örnek değerler kullanılır. Deneme ve yayımlama kayıtlı sürümü kullanır.";
  preview();
  settle("greet",load);
  if(s.backgrounds[k])loadImage(new Blob([Uint8Array.from(atob(s.backgrounds[k]),c=>c.charCodeAt(0))]));
 }
 el("arrTokens").replaceChildren(...Object.keys(example).map(key=>{
  const b=document.createElement("button");b.type="button";b.textContent="+ "+key;
  // Yer tutucuyu imlecin olduğu yere ekler ve 1000 karakter sınırını aşmaz.
  // Kullandığı: preview.
  b.onclick=()=>{const f=el("template");if(f.value.length+key.length+2<=1000)f.setRangeText("{"+key+"}",f.selectionStart,f.selectionEnd,"end");preview();f.focus();};return b;
 }));
 // Seçilen arka planı 900x400 ölçüsüne kırpıp küçültür. Büyük dosya sunucuya gitmeden reddedilir.
 // Kullandığı: loadImage.
 el("arrFile").onchange=async e=>{
  const f=e.target.files[0];if(!f)return;
  const n=++revision;
  try{
   if(f.size>6000000)throw Error();
   const img=await createImageBitmap(f),c=document.createElement("canvas");c.width=900;c.height=400;
   const scale=Math.max(900/img.width,400/img.height),w=img.width*scale,h=img.height*scale;
   c.getContext("2d").drawImage(img,(900-w)/2,(400-h)/2,w,h);img.close();
   if(n!==revision)return;
   const encoded=c.toDataURL("image/jpeg",0.75).split(",")[1];
   if(encoded.length>180000)throw Error();
   bg=encoded;await loadImage(new Blob([Uint8Array.from(atob(bg),v=>v.charCodeAt(0))]));
  }catch{e.target.value="";say("Daha küçük bir PNG, JPEG veya WebP görseli seç.",6);}
 };
 // Arka planı kaldırır. Dosya alanı boş göründüğü için formu ayrıca değişmiş sayar.
 // Kullandığı: preview.
 el("arrClear").onclick=()=>{revision++;bitmap?.close();bitmap=null;bg="";el("arrFile").value="";form.dataset.touched="1";preview();};
 // form.oninput: Alan değiştikçe önizlemeyi tazeler.
 // Kullandığı: preview.
 // kind.onchange: Başka mesaj türüne geçer. Kaydedilmemiş değişiklik varsa eski seçimde kalır.
 // Kullandığı: isDirty, held, load.
 form.oninput=e=>{if(e.target!==kind)preview();};kind.onchange=()=>{if(isDirty("greet")){kind.value=loaded;held();}else load();};
 // Düzenlenen mesajı ve arka planı kaydeder.
 // Kullandığı: request, read.
 form.onsubmit=e=>{e.preventDefault();request("arrivalSave",{kind:kind.value,item:read(),background:bg});};
 // Kayıtlı mesajın denemesini gönderir.
 // Kullandığı: request.
 el("arrTest").onclick=()=>request("arrivalTest",{kind:kind.value});
 // Onaydan sonra salt okunur tanıtım kanalını oluşturur.
 // Kullandığı: held, review.
 el("arrCreate").onclick=()=>held()||review("Tanıtım kanalı oluşturulsun mu?","Herkesin görebileceği salt okunur #sunucu-tanıtımı açılır. Mevcut tanıtım hedefi değişir.","introCreate",{});
 // Kayıtlı tanıtım mesajını yayımlar.
 // Kullandığı: review.
 el("arrPost").onclick=()=>review("Tanıtım yayımlansın mı?","Kayıtlı kanal ve metin kullanılır.","introPublish",{});
 // Karşılama ve veda kanallarının kimlere görüneceğini onayla ayarlar.
 // Kullandığı: held, review.
 el("arrAccess").onclick=()=>held()||review("Kanal izinleri ayarlansın mı?","Etkin karşılama kanalını herkes, veda kanalını yalnızca Üye rolü ve yetkililer görür. Yazma izinleri korunur.","arrivalAccess",{});
 // Eksik sayaç kanallarını onaydan sonra kurar.
 // Kullandığı: review.
 el("arrStats").onclick=()=>review("Sayaçlar kurulsun mu?","En fazla altı yeni ses kanalı oluşturulur. Üyelerin bağlantı izni kapatılır.","counterInstall",{});
 load();
}
// Bayt değerini okunur birime çevirir. Ölçüm yoksa çizgi gösterir.
// Çağıran: request, rate, renderHost, paintOps.
function bytes(value){
  if(value==null) return "—";
  const unit=Math.min(4,Math.floor(Math.log2(Math.max(1,value))/10));
  return (value/1024**unit).toLocaleString("tr-TR",{maximumFractionDigits:2})+" "+["B","KiB","MiB","GiB","TiB"][unit];
}
// percent: Yüzdeyi Türkçe yazımla gösterir.
// Çağıran: renderHost.
// rate: Ağ hızını saniye başına gösterir.
// Çağıran: renderHost.
// Kullandığı: bytes.
const percent=v=>"%"+v.toFixed(1), rate=v=>bytes(v)+"/sn";
// Her seri ad, gösterim ve en yüksek değer alır. Sınır yoksa grafik kendi tepe değerine ölçeklenir.
// Sistem ölçümlerini ortak zaman çubuğu olan küçük grafiklere çizer. Beş dakikadan uzun boşlukta
// çizgiyi keser, böylece eksik veri dolu görünmez.
// Çağıran: renderHost.
function renderTrends(root,rows,series){
  root.replaceChildren();
  if(!rows.length){root.textContent="İlk ölçüm bekleniyor.";return;}
  const end=rows.at(-1)[0], start=end-287*300;
  const slider=document.createElement("input"), detail=document.createElement("output");
  slider.type="range"; slider.min=0; slider.max=rows.length-1; slider.value=slider.max;
  slider.setAttribute("aria-label","Ölçüm zamanı");
  // SVG öğesi oluşturur. Bu öğeler HTML'den farklı ad alanı ister.
  // Çağıran: renderTrends.
  const ns="http://www.w3.org/2000/svg", svg=tag=>document.createElementNS(ns,tag);
  const markers=[];
  for(const [i,[name,show,limit]] of series.entries()){
    const top=limit || Math.max(1,...rows.map(r=>r[i+1]??0));
    const graph=svg("svg"), curve=svg("path"), dot=svg("circle"), label=document.createElement("strong");
    graph.setAttribute("viewBox","-4 -5 582 110");
    graph.setAttribute("aria-hidden","true");
    let d="";
    rows.forEach((row,k)=>{
      if(row[i+1]==null)return;
      const x=(row[0]-start)/150,y=100-100*row[i+1]/top, last=rows[k-1];
      d+=(k && last[i+1]!=null && row[0]-last[0]===300?"L":"M")+x+" "+y+"h0.1";
    });
    curve.setAttribute("d",d); dot.setAttribute("r","4");
    graph.append(curve,dot);root.append(label,graph);
    markers.push(row=>{
      const value=row[i+1];
      label.textContent=name+" · "+(value==null?"—":show(value));
      dot.setAttribute("visibility",value==null?"hidden":"visible");
      dot.setAttribute("cx",(row[0]-start)/150);dot.setAttribute("cy",100-100*(value??0)/top);
    });
  }
  // Zaman çubuğundaki ölçümün değerini bütün grafiklerde birlikte gösterir.
  slider.oninput=()=>{
    const row=rows[slider.value];
    detail.textContent=new Date(row[0]*1000).toLocaleString("tr-TR");
    markers.forEach(update=>update(row));
  };
  root.append(slider,detail);slider.oninput();
}
// Sunucu sayfasının disk, işlemci, bellek, ağ, servis ve yedek bilgilerini çizer. Eksik ölçümler
// çizgiyle gösterilir.
// Çağıran: request.
// Kullandığı: bytes, percent, rate, renderTrends.
function renderHost(s){
  const t=s.trends||{};
  el("timeline").replaceChildren(item("p","Bot · "+(t.service||"—")+" / Yedek · "+(t.backup||"—")+" / Son başarı · "+(t.success?new Date(t.success*1000).toLocaleString("tr-TR"):"—")),...(t.timeline||[]).slice(-10).reverse().map(([ts,title,body])=>item("p",new Date(ts*1000).toLocaleString("tr-TR")+" · "+title+" · "+body)));
  renderTrends(el("trends"),t.history||[],[["CPU",percent,100],["RAM",percent,100],["Disk",percent,100]]);
  el("forecast").textContent=t.forecast?"Disk eğilimi · "+t.forecast:"";
  const net=t.network;
  renderTrends(el("netTrends"),net?.history||[],[["Discord API",v=>v+" ms"],["Gelen",rate],["Giden",rate]]);
  el("netUptime").textContent=net?.uptime!=null?"Başarılı kontrol · %"+net.uptime.toLocaleString("tr-TR"):"";
  el("sampled").textContent=new Date().toLocaleTimeString("tr-TR")+" · Bu sekme açıkken 15 saniyede bir yenilenir.";
  el("capacity").textContent=bytes(s.free)+" boş · %"+s.percent+" kullanım";
  el("space").value=s.percent;
  const critical=s.free<6*1024**3 || s.percent>=90 || s.inode>=90;
  el("warning").className=critical?"danger":"";
  el("warning").textContent=critical?"Kritik eşik aşıldı. Boş alanı ve inode kullanımını kontrol et.":s.percent>=70?"Disk dolmaya başladı. Eski yayınları kontrol et.":"Yayın için gereken 6 GiB boş alan mevcut.";
  // Etiket ve değerden oluşan satır kurar.
  // Çağıran: renderHost.
  const line=(label,value)=>{
    const d=item("div","","hostLine");
    d.append(item("span",label),item("strong",value));
    return d;
  };
  // Yüzde değeri için ilerleme çubuğu kurar.
  // Çağıran: renderHost.
  const bar=(label,value)=>{
    const b=document.createElement("progress");
    b.max=100;b.value=value;b.setAttribute("aria-label",label);
    return b;
  };
  el("volumes").replaceChildren(line("Kullanılan / toplam",bytes(s.used)+" / "+bytes(s.total)),line("Inode",s.inode==null?"—":"%"+s.inode),line("SQLite ve günlükleri",bytes(s.db?.size)),line("Bot logları",bytes(s.logs?.size)),line("Yedekler",s.backups?s.backups.count+" adet · "+bytes(s.backups.size):"—"),line("Son yedek",s.backups?.last?new Date(s.backups.last*1000).toLocaleString("tr-TR"):"Doğrulanamadı"));
  el("cores").replaceChildren(line("Yük · 1 / 5 / 15 dk",s.load.join(" · ")||"—"));
  for(const [i,v,hz] of s.cpu){
    el("cores").append(line("CPU "+i,(hz?Math.round(hz)+" MHz · ":"")+(v==null?"—":"%"+v)),bar("CPU "+i,v));
  }
  const m=s.mem;
  el("memory").replaceChildren(line("Kullanılan / toplam",m.MemTotal?bytes(m.MemTotal-m.MemAvailable)+" / "+bytes(m.MemTotal):"—"));
  if(m.MemTotal) el("memory").append(bar("RAM",100*(1-m.MemAvailable/m.MemTotal)));
  el("memory").append(line("Kullanılabilir",bytes(m.MemAvailable)),line("Bot RSS",bytes(m.VmRSS)),line("Swap",m.SwapTotal?bytes(m.SwapTotal-m.SwapFree)+" / "+bytes(m.SwapTotal):"—"));
  // Milisaniyeyi yazar, ölçüm yoksa çizgi gösterir.
  // Çağıran: renderHost.
  const ms=v=>v==null?"—":v+" ms";
  el("probes").replaceChildren(...(net?.targets||[]).map(([name,ok,time,why,cert,down])=>{
    const since=down?" · "+new Date(down*1000).toLocaleTimeString("tr-TR",{hour:"2-digit",minute:"2-digit"})+"’den beri":"";
    const row=line(name,ok==null?"DNS bekleniyor":ok?ms(time)+(cert!=null?" · Sertifika "+cert+" gün":""):why+since);
    if(ok===false)row.lastChild.className="down";
    return row;
  }));
  if(!net?.targets?.length)el("probes").append(item("p",net?"İlk ölçüm bekleniyor.":"Bu kontroller için VPS’teki izleyiciyi güncelle."));
  const up=s.uptime==null?"—":Math.floor(s.uptime/86400)+" gün "+Math.floor(s.uptime%86400/3600)+" sa";
  const failed=t.failed||[];
  el("services").replaceChildren(line("VPS çalışma süresi",up),line("Başarısız servis",!t.failed?"—":failed.join(", ")||"Yok"),line("Yeniden başlatma",t.reboot==null?"—":t.reboot?"Güncelleme için gerekli":"Gerekmiyor"));
  if(failed.length)el("services").children[1].lastChild.className="down";
  el("rates").replaceChildren(line("Gateway gecikmesi",ms(s.ping)),...["Gelen","Giden"].map((k,i)=>line(k,s.rates.length?rate(s.rates[i]):"—")),line("TCP yeniden gönderim",net?.flow?.loss==null?"—":"%"+net.flow.loss),line("Arayüz hatası ve düşen paket",net?.flow?.faults??"—"));
  el("slow").replaceChildren(...(s.slow||[]).map(([name,n,value])=>line("/"+name+" × "+n,value+" ms medyan")));
  el("speed").replaceChildren(line("Örnek sayısı",s.n),line("Medyan",ms(s.median)),line("P95",ms(s.p95)));
}
// Sistem sayfası görünürken ölçümleri yeniler. Gizli sekmede veya onay beklerken gereksiz istek
// atmaz.
// Çağıran: request, sayfa açılışı.
// Kullandığı: request.
function refreshHost(){
  if(session && !document.hidden && !el("system").hidden && !el("confirm").open) request("system",{quiet:true});
}
// Silinebilecek eski paketleri önce hesaplatır, silmez.
// Kullandığı: request.
el("scan").onclick=()=>request("preview");
setInterval(refreshHost,15000);

if(remote){
  el("sign").hidden=true;
  session="cookie";
  keepAlive();
  request("status");
  window.addEventListener("pageshow",event=>{if(event.persisted)location.reload();});
}

// Duyurunun başlığını ve metnini gönderilecek biçimde birleştirir.
// Çağıran: #announce.onsubmit, live.js sayfa açılışı.
function announcement(){
  const title=el("format").value;
  return (title?"**"+title+"**\n":"")+el("body").value.trim();
}
// HSV alanında x doygunluğu, y ise ters parlaklığı gösterir.
let saturation=1, brightness=1;
// Seçilen ton, doygunluk ve parlaklıktan HEX ile RGB kodunu hesaplayıp renk seçiciyi çizer.
// Çağıran: loadHex, moveTone, sayfa açılışı.
function paintPicker(){
  const hue=Number(el("hue").value);
  const tone=el("tone");
  const base="hsl("+hue+" 100% 50%)";
  tone.style.backgroundColor=base;
  el("hue").style.setProperty("--thumb",base);
  tone.firstElementChild.style.left= "clamp(11px, "+saturation*100+"%, 100% - 11px)";
  tone.firstElementChild.style.top= "clamp(11px, "+(1-brightness)*100+"%, 100% - 11px)";
  const rgb=[5,3,1].map(offset=>{
    const k=(offset+hue/60)%6;
    return Math.round(255*brightness*(1-saturation*Math.max(0,Math.min(k,4-k,1))));
  });
  const code="#"+rgb.map(v=>v.toString(16).padStart(2,"0")).join("").toUpperCase();
  el("hex").value=code;
  el("sampleColor").style.backgroundColor=code;
  el("rgb").textContent="RGB  "+rgb.join(" · ");
  el("copyHex").textContent="Kopyala";
}
// Yazılan HEX kodunu renk seçicinin konumlarına çevirir. Eksik yazılmış kodu yok sayar.
// Çağıran: reset, #hex.oninput, sayfa açılışı.
// Kullandığı: paintPicker.
function loadHex(text){
  if(!/^#?[0-9a-f]{6}$/i.test(text)) return;
  const [r,g,b]=text.replace("#","").match(/../g).map(v=>parseInt(v,16));
  const max=Math.max(r,g,b), delta=max-Math.min(r,g,b);
  if(delta){
    const sector=max===r?(g-b)/delta:max===g?2+(b-r)/delta:4+(r-g)/delta;
    el("hue").value=(sector*60+360)%360;
  }
  saturation=max?delta/max:0;
  brightness=max/255;
  paintPicker();
}
const toneArea=el("tone");
// Değeri sıfır ile bir arasında tutar.
// Çağıran: moveTone, sayfa açılışı.
const clampUnit=n=>Math.min(1,Math.max(0,n));
// İşaretçinin konumundan doygunluk ve parlaklığı hesaplar.
// Çağıran: sayfa açılışı.
// Kullandığı: paintPicker, clampUnit.
function moveTone(e){
  const bounds=toneArea.getBoundingClientRect();
  saturation=clampUnit((e.clientX-bounds.left)/bounds.width);
  brightness=1-clampUnit((e.clientY-bounds.top)/bounds.height);
  paintPicker();
}
// Renk alanında sürüklemeyi başlatır. İşaretçi alanın dışına çıksa da izlenir.
// Kullandığı: moveTone.
toneArea.onpointerdown=e=>{
  if(!e.isPrimary || e.button!==0) return;
  toneArea.setPointerCapture(e.pointerId);
  moveTone(e);
};
// Sürükleme boyunca rengi değiştirir.
// Kullandığı: moveTone.
toneArea.onpointermove=e=>{if(toneArea.hasPointerCapture(e.pointerId)) moveTone(e);};
// Rengi ok tuşlarıyla değiştirir, Shift ile daha büyük adım atar. Fare kullanmayanlar için
// gereklidir.
// Kullandığı: paintPicker, clampUnit.
toneArea.onkeydown=e=>{
  const delta={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,1],ArrowDown:[0,-1]}[e.key];
  if(!delta) return;
  e.preventDefault();
  const step=e.shiftKey ? .1 : .01;
  saturation=clampUnit(saturation+delta[0]*step);
  brightness=clampUnit(brightness+delta[1]*step);
  paintPicker();
};
el("hue").oninput=paintPicker;
// Elle yazılan renk kodunu seçiciye uygular.
// Kullandığı: loadHex.
el("hex").oninput=e=>loadHex(e.target.value);
// Renk kodunu panoya kopyalar. Tarayıcı izin vermezse kodu elle kopyalamak için seçer.
el("copyHex").onclick=async()=>{
  if(!el("hex").reportValidity()) return;
  try{
    await navigator.clipboard.writeText(el("hex").value);
    el("copyHex").textContent="Kopyalandı";
  }catch{
    el("hex").select();
    el("copyHex").textContent="Elle kopyala";
  }
};
loadHex(el("hex").value);
// Renk ekleme, değiştirme, silme ve temizleme işlemlerini uygun soruyla onaya sunar.
// Çağıran: #studio.onsubmit, action.
// Kullandığı: review.
function paletteAction(operation,name){
  if(["edit","add"].includes(operation) && !el("hex").reportValidity()) return;
  const code=el("hex").value;
  const title={add:"Palete eklensin mi?",edit:"Tüm kullananların rengi değişsin mi?",delete:"Renk ve varsa boş rol silinsin mi?",clean:"Boş rol veya eski bağlantı kaldırılsın mı?"};
  review(title[operation],name+(["edit","add"].includes(operation)?" · "+code:""),"palette",{operation,name,code});
}
// Yazılan adla yeni rengi palete ekler.
// Kullandığı: paletteAction.
el("studio").onsubmit=e=>{e.preventDefault();paletteAction("add",el("swatchName").value.trim());};
// Sunucu denetimindeki sorunları, log yollarını ve özel renkleri listeler.
// Çağıran: request.
// Kullandığı: row, paletteAction, loadHex.
function renderInspection({inspection:s,palette,fixed=[]}){
  // Renk kutusundaki işlem düğmesini kurar.
  // Çağıran: renderInspection.
  // Kullandığı: paletteAction.
  const action=(label,op,name)=>{
    const b=item("button",label);
    // Düğmenin renk işlemini onaya götürür.
    // Kullandığı: paletteAction.
    b.onclick=()=>paletteAction(op,name);
    return b;
  };
  el("findings").replaceChildren(...(s.issues.length?s.issues:["Kontrol edilen ayarlarda sorun bulunmadı."]).map(v=>item("p",v)));
  el("routes").replaceChildren(...Object.entries(s.routes).map(([k,v])=>row(item("b",k),item("span",v,v==="Kapalı"?"off":""))));
  const names=Object.keys(palette),own=names.filter(n=>!fixed.includes(n));
  el("paletteInfo").textContent=names.length+" renk · "+own.length+" tanesi senin eklediğin";
  // Kurucunun eklediği renkler düzenlenebildiği için önce gelir.
  el("customList").replaceChildren(...[...own,...names.filter(n=>fixed.includes(n))].map(name=>{
    const code="#"+palette[name].toString(16).padStart(6,"0");
    const box=item("div","","hue"),pick=item("button",""),chip=item("i",""),text=item("span",name);
    pick.type="button";chip.style.background=code;pick.title="Renk seçiciye al";
    text.append(item("small",code.toUpperCase()));
    pick.append(chip,text);
    // Rengi seçiciye alır. Yakın bir ton eklemek veya kodu kopyalamak için kullanılır.
    // Kullandığı: loadHex.
    pick.onclick=()=>{el("hex").value=code.toUpperCase();loadHex(code);el("studio").scrollIntoView({block:"center"});};
    box.append(pick);
    if(own.includes(name)){
      const acts=item("div","","deskActs");
      acts.append(action("Seçili tonu uygula","edit",name),action("Sil","delete",name));
      box.append(acts);
    }
    return box;
  }));
  const empty=[...s.unused,...s.stale];
  el("unused").replaceChildren(...empty.map(name=>row(item("b",name),action("Temizle","clean",name))));
  if(!empty.length) el("unused").textContent=s.complete?"Temizlenecek kayıt yok.":"Üye listesi eksik. Boş roller doğrulanamadı.";
}

// Eksik ölçümleri sıfır sayma. Saatlik verileri örnek sayısına göre ağırlıklandır.
// Çevrimiçi üye ölçümlerini saat veya güne toplar ve önceki dönemle karşılaştırır.
// Çağıran: paint, #pulseRange.onchange.
function drawPulse(data){
  const plot=el("pulsePlot"), stats=el("pulseStats"), point=el("pulsePoint"), note=el("pulseNote");
  const metric=el("pulseMetric"),member=metric.value==="total";
  // Grafiği çevrimiçi üye ve toplam üye arasında değiştirir.
  metric.onchange=()=>drawPulse(data);
  for(const node of [plot,stats,point,note]) node.replaceChildren();
  if(!data?.rows?.length){
    point.textContent="Ölçüm bekleniyor. Aktif üye sayacı ve çevrimiçi durum takibi açık olmalı.";
    return;
  }
  const span=Number(el("pulseRange").value)*3600;
  const step=span===3600?300:span===86400?3600:86400;
  // Ölçümü Türkiye saatine göre ait olduğu zaman dilimine yerleştirir.
  // Çağıran: drawPulse.
  const offset=10800, bucket=t=>Math.floor((t+offset)/step)*step-offset;
  const start=bucket(data.end)-span+step;
  const bins=Array.from({length:span/step},(_,i)=>({time:start+i*step,n:0,sum:0,peak:0}));
  let prev=0,prevCount=0,prevStart,prevEnd;
  for(const [t,sum,n,peak,first,last] of data.rows){
    const index=(bucket(t)-start)/step;
    if(index<0){
      if(t>=start-span){prev+=sum;prevCount+=n;prevStart??=first;prevEnd=last;}
      continue;
    }
    const b=bins[index];
    b.sum+=sum;b.n+=n;b.peak=Math.max(b.peak,peak);b.first??=first;b.last=last;
  }
  const rows=bins.filter(b=>b.n);
  if(!rows.length){point.textContent="Bu dönemde ölçüm yok.";return;}
  // Sayıyı en fazla bir ondalıkla Türkçe yazar.
  // Çağıran: signed, drawPulse.
  const fmt=n=>n.toLocaleString("tr-TR",{maximumFractionDigits:1});
  // Zamanı Türkiye saatine göre kısa tarihe çevirir.
  // Çağıran: label, drawPulse.
  const date=t=>new Date(t*1000).toLocaleString("tr-TR",{timeZone:"Europe/Istanbul",day:"2-digit",month:"short",hour:"2-digit",minute:"2-digit"});
  // Dilim gün ise tarihi, daha kısaysa saati gösterir.
  // Çağıran: drawPulse.
  // Kullandığı: date.
  const label=t=>step===86400?date(t).split(" ").slice(0,2).join(" "):date(t).slice(-5);
  const count=rows.reduce((n,b)=>n+b.n,0);
  const avg=rows.reduce((n,b)=>n+b.sum,0)/count;
  const top=rows.reduce((a,b)=>a.sum/a.n>=b.sum/b.n?a:b);
  const high=Math.max(...rows.map(b=>b.peak));
  const delta=rows.at(-1).last-rows[0].first;
  // Artışların başına artı işareti koyar.
  // Çağıran: drawPulse.
  // Kullandığı: fmt.
  const signed=n=>(n>0?"+":"")+fmt(n);
  const [ts,online,total]=data.latest;
  for(const [k,v] of [["Son ölçüm",online+" / "+total],["Ortalama",fmt(avg)],["En yoğun dilim",label(top.time)],["Üye farkı",count>1?signed(delta):"—"]]){
    const cell=item("div","","metric");cell.append(item("span",k),item("b",v));stats.append(cell);
  }
  const ceiling=Math.max(1,member?Math.max(...rows.map(b=>b.last)):high);
  for(const b of bins){
    const bar=item("button","","pulseBar");
    bar.type="button";
    const summary=label(b.time)+" · "+(b.n?"Ortalama "+fmt(b.sum/b.n)+" · Zirve "+b.peak+" · Toplam "+b.last:"Ölçüm yok");
    bar.title=summary;bar.setAttribute("aria-label",summary);
    const fill=item("span","");
    fill.style.height=b.n?Math.max(2,100*(member?b.last:b.sum/b.n)/ceiling)+"%":"0";
    bar.append(fill);
    // Seçilen zaman diliminin ayrıntısını yazar. Üzerine gelme ve odaklanma da aynı işi yapar.
    bar.onfocus=bar.onmouseenter=bar.onclick=()=>{point.textContent=summary;};
    plot.append(bar);
  }
  plot.lastChild.onclick();
  const comparison=prevCount?"Önceki dönem ortalamasına göre "+signed(avg-prev/prevCount)+" kişi · Önceki üye farkı "+(prevCount>1?signed(prevEnd-prevStart):"—"):"Önceki dönem için veri yok";
  note.textContent=date(start)+" – "+date(data.end)+" · "+count+" ölçüm · Zirve "+high+" · "+comparison+" · Son ölçüm "+date(ts)+" · Botlar dahil. Boş aralıklar ortalamaya katılmaz.";
}

// Logları tarayıcının yazdırma penceresinden PDF yapmaya gönderir.
el("logPdf").onclick=()=>window.print();
// Tarayıcıda üretilen veriyi dosya olarak indirir ve geçici adresini bir saniye sonra bırakır.
// Çağıran: request, archive.js #logCsv.onclick, #noteExport.onclick, stats.js statExport.
function downloadFile(name,data,type){
 const url=URL.createObjectURL(new Blob([data],{type}));
 const a=document.createElement("a");a.href=url;a.download=name;a.click();
 setTimeout(()=>URL.revokeObjectURL(url),1000);
}
// Sunucu tercihlerinin alanlarını verilen ayarla doldurur.
// Çağıran: fill, #opsRestore.onclick.
function fillPreferences(s){
 el("casinoCap").value=s.casino_cap;el("logDays").value=s.log_days;
 el("opsTone").value=s.tone;el("securityDm").value=s.security_dm;
}
// Özet isteğinin verisini sayfalara dağıtır: casino, sunucu hareketi, log yönlendirme, önbellek,
// tercihler ve kanal yedeği.
// Çağıran: request.
// Kullandığı: canFill, settle, link, review, bytes, fillPreferences ve 1 yer daha.
function paintOps(s){
 // Sayıyı Türkçe binlik ayracıyla yazar.
 // Çağıran: paintOps.
 const fmt=n=>number.format(n);
 // Verilen satırları tabloya çizer, veri yoksa bunu yazar.
 // Çağıran: paintOps.
 const grid=(id,rows)=>el(id).replaceChildren(...(rows.length?rows.map(cells=>{const r=item("div","","opsRow");r.append(...cells.map(v=>v instanceof Node?v:item("span",v)));return r;}):[item("p","Bu dönemde kayıt yok.")]));
 grid("changes",[...s.roleChanges.map(([change,detail])=>{
  const [key,kind]=change, [cid,rid]=key.split("/");
  const title=kind==="roles"?"Rol "+key:"#"+(s.names[cid]||cid)+" · Rol "+rid;
  const b=item("button","Geri yükle");
  // Rol veya kanal iznini yedekteki hâline döndürmeden önce onay ister.
  // Kullandığı: review.
  b.onclick=()=>review(title,detail+" · İzin değişiklikleri kategoriye bağlı kanalları da etkileyebilir.","restoreRole",{change});
  return [title,detail,b];
 }),...s.changed.map(change=>{
  // Kanalın eski adını onayla geri yükler.
  // Kullandığı: review.
  const b=item("button","Eski ada dön");b.onclick=()=>review("Kanal adını geri yükle",change[1]+" → "+change[2],"restoreName",{change});
  return [change[1],change[2],b];
 })]);
 grid("gameRows",s.games.map(([game,n,stake,net])=>[game[0].toLocaleUpperCase("tr-TR")+game.slice(1),fmt(n),fmt(stake)+" BC",(net>0?"+":"")+fmt(net)+" BC"]));
 if(s.games.length){
  const head=item("div","","opsRow opsHead");
  head.append(...["Oyun","El","Toplam bahis","Oyuncu neti"].map(name=>item("span",name)));
  el("gameRows").prepend(head);
 }
 el("bodyMeter").value=s.cache[0];
 el("cacheInfo").textContent=fmt(s.cache[0])+" / 100.000 sürüm · "+bytes(s.cache[1])+" metin";
 grid("failedRows",s.failures.map(([kind,status,n])=>[kind,status||"Bağlantı",n+" hata"]));
 el("guestAuto").textContent=s.guest?"Otomatik Kayıtsız rolünü kapat":"Yeni üyelere Kayıtsız rolü ver";
 // Yeni üyelere otomatik Kayıtsız rolü verilmesini açar veya kapatır.
 // Kullandığı: review.
 el("guestAuto").onclick=()=>review("Kayıt ayarı",s.guest?"Otomatik Kayıtsız rolünü kapat":"Yeni üyelere Kayıtsız rolünü ver","guestAuto",{active:!s.guest});
 // Log türünü yeni hedef kanala bağlamak için onay ister. Bilinmeyen tür veya kanalı yok sayar.
 // Çağıran: paintOps.
 // Kullandığı: review.
 const routeTo=(route,channel)=>{
   const kind=s.routes.find(r=>r[0]===route), target=s.targets.find(t=>t[0]===channel);
   if(kind&&target) review("Log hedefini değiştir",kind[1]+" → #"+target[1]+" · "+channel,"routeLog",{route,channel});
 };
 // Her log türü kendi satırında kanalını gösterir. Düğme yalnızca seçim değişince açılır.
 el("routeCards").replaceChildren(...s.routes.map(([key,title,now])=>{
   const line=item("div","","routeLine"),select=item("select",""),save=item("button","Değiştir");
   const known=s.targets.some(t=>t[0]===now);
   if(!known)select.add(new Option(s.names[now]?"#"+s.names[now]:"Kapalı veya eksik",""));
   for(const [id,name] of s.targets)select.add(new Option("#"+name,id));
   const start=select.value=known?now:"";
   select.setAttribute("aria-label",title+" kanalı");
   save.type="button";save.disabled=true;
   select.onchange=()=>{save.disabled=select.value===start;};
   // Seçilen kanalı bu log türüne bağlar.
   // Kullandığı: routeTo.
   save.onclick=()=>routeTo(key,select.value);
   line.append(item("strong",title),select,save);
   return line;
 }));
 if(!s.targets.length)el("routeCards").append(item("p","Uygun özel kanal bulunamadı. /log ile kurulumu kontrol et."));
 const d=s.report;
 // Seçilen ölçü ve gün sayısıyla etkinlik çubuklarını çizer.
 // Çağıran: paintOps.
 const drawPulse=()=>{
   const col=Number(el("pulseKind").value), rows=d.daily.slice(-Number(el("activityDays").value));
   const peak=Math.max(1,...rows.map(r=>r[col]||0));
   if(!rows.some(r=>r[col])){el("pulseBars").replaceChildren(item("p","Bu dönemde kayıt yok.","emptyNote"));return;}
   el("pulseBars").replaceChildren(...rows.map(r=>{
      const date=new Date(r[0]*86400000).toLocaleDateString("tr-TR",{day:"numeric",month:"short",timeZone:"UTC"});
      const bar=item("div","","activityBar"), m=document.createElement("meter");m.max=peak;m.value=r[col]||0;
      bar.append(item("small",date),m,item("strong",r[col]===null?"—":number.format(r[col])));return bar;
   }));
 };
 el("pulseKind").onchange=el("activityDays").onchange=drawPulse;drawPulse();
 el("pulseInfo").textContent="30 gün · Ortalama çözüm "+(d.avg===null?"—":Math.round(d.avg/60)+" dk")+" · Yoğun saatler (TSİ) "+d.hours.map(([h])=>h+":00").join(", ")+" · Sayaçlar v8 ile başlar.";
 grid("pulseRank",[...d.channels.map(([c,n])=>["#"+(s.names[c]||c),n+" mesaj"]),...d.voice.map(([c,n])=>["🔊 "+(s.names[c]||c),Math.round(n/60)+" kişi-dk"]),...d.staff.map(([a,n])=>[nameOf(a),n+" moderasyon işlemi"])]);
 if(canFill("opsForm")){
  // Tercih formunu sunucudaki son değerlere döndürür.
  // Çağıran: paintOps.
  // Kullandığı: settle, fillPreferences.
  const fill=()=>{fillPreferences(s.options);settle("opsForm",fill);};
  fill();
 }
 el("opsRestore").disabled=!s.previous;
 // Bir önceki tercihleri forma getirir. Kaydetmek için ayrıca onay gerekir.
 // Kullandığı: fillPreferences.
 el("opsRestore").onclick=()=>{if(s.previous)fillPreferences(s.previous);};
}
// Kanal ve rol düzeninin yeni geri dönüş noktasını kaydeder.
// Kullandığı: review.
el("snapshotNames").onclick=()=>review("Kanal ve rol adlarıyla kanal izinlerini kaydet","Önceki geri dönüş noktasının yerini alacak.","snapshot",{});
// Sunucunun kanal ve rol yapısını dosya olarak ister.
// Kullandığı: request.
el("structure").onclick=()=>request("structure");
// Sunucu tercihlerini özetleyip onaydan sonra kaydeder.
// Kullandığı: review.
el("opsForm").onsubmit=e=>{
 e.preventDefault();
 const options={casino_cap:Number(el("casinoCap").value),log_days:Number(el("logDays").value),tone:el("opsTone").value,security_dm:Number(el("securityDm").value)};
 review("Sunucu tercihlerini kaydet",options.casino_cap+" BC · "+options.log_days+" gün · "+options.tone+" · Kurucuya DM "+(options.security_dm?"açık":"kapalı")+". Süreyi kısaltmak eski metinleri siler.","opsSave",{options});
};

// AutoMod engellemelerinin sayılarını, son olaylarını ve tekrar cezasını çizer.
// Çağıran: renderAuto.
// Kullandığı: review, manage.js when, manage.js tag.
function autoReport(info){
  const stats=item("div","","autoStats");
  ["Son 24 saat","Son 7 gün","Farklı üye · 7 gün"].forEach((name,i)=>{
    const stat=item("div","","autoBox");
    stat.append(item("span",name),item("strong",number.format(info.totals[[2,0,1][i]])));
    stats.append(stat);
  });
  const select=item("select","");
  select.setAttribute("aria-label","Tekrarında uygulanacak susturma");
  for(const n of [0,1,5,10,30,60])select.add(new Option(n?n+" dk sustur":"Yalnızca uyar",String(n),false,n===info.minutes));
  const apply=item("button","Kaydet");
  // Tekrarlanan ihlalde uygulanacak susturma süresini kaydeder.
  // Kullandığı: review.
  apply.onclick=()=>review("Tekrar kuralı değişsin mi?",select.selectedOptions[0].text+" · Tüm etkin filtreler için geçerli.","autoPolicy",{minutes:Number(select.value)});
  const actions=item("div","","autoHead");
  actions.append(item("span","İlk ihlalde DM uyarısı · 24 saat içinde tekrarında"),select,apply);
  el("autoSummary").replaceChildren(stats,actions,item("p",(info.log?"#"+info.log:"Log kanalı izinlerini kontrol et")+" · "+info.sync));
  const list=el("autoEvents");
  list.replaceChildren();
  if(!info.recent.length)list.append(item("p","Henüz engellenen mesaj yok."));
  for(const [stamp,kind,user,channel,result,body] of info.recent){
    const card=item("div","","autoEvent"),text=item("div","");
    text.append(item("strong",kind),item("small",user+" · #"+channel+" · "+when(stamp)));
    if(body)text.append(item("blockquote",body,"logText"));
    card.append(text,tag(result,result==="Engellendi"?"":"warn"));
    list.append(card);
  }
}

// AutoMod kuralından muaf rol ve kanalların seçim listesini kurar.
// Çağıran: renderAuto.
function autoExceptions(box,rule,info){
  const panel=item("details","");
  const summary=item("summary","Rol ve kanal istisnaları");
  panel.append(summary);
  const fields={};
  // İşaretli rol ve kanalları kaydedilecek listeye çevirir.
  // Çağıran: count, autoExceptions.
  function values(){
    return Object.fromEntries(Object.entries(fields).map(([key,nodes])=>[key,nodes.filter(n=>n.checked).map(n=>n.value)]));
  }
  // Kaç rol ve kanalın muaf olduğunu başlıkta gösterir.
  // Çağıran: autoExceptions.
  // Kullandığı: values.
  function count(){
    const data=values();
    summary.textContent="Muaf tutulanlar · "+data.roles.length+" rol, "+data.channels.length+" kanal";
  }
  for(const [key,label] of [["roles","Roller"],["channels","Kanallar"]]){
    const group=item("div","","autoList");
    fields[key]=[];
    const choices=new Map(info[key]);
    for(const id of rule[key]||[])if(!choices.has(id))choices.set(id,id);
    for(const [id,name] of choices){
      const check=item("input","");
      check.type="checkbox";check.value=id;check.checked=rule[key]?.includes(id)||false;
      check.onchange=count;
      fields[key].push(check);
      const row=item("label","");
      row.append(check,item("span",(key==="roles"?"@":"#")+name));
      group.append(row);
    }
    panel.append(item("h4",label),group);
  }
  count();box.append(panel);
  return values;
}

// Dört AutoMod kuralını durumları ve ayarlarıyla kartlara çizer.
// Çağıran: request.
// Kullandığı: review, autoReport, autoExceptions, manage.js tag.
function renderAuto(cards,info){
  if(info)autoReport(info);
  const help={
    invite:["↗","Discord davet bağlantılarını engeller."],
    words:["Aa","Her satıra bir kelime veya ifade gir. En fazla 100 satır."],
    spam:["≋","Discord’un spam olarak tanıdığı mesajları engeller."],
    mentions:["@","Tek mesajdaki farklı üye ve rol etiketlerini sınırlar."]
  };
  el("autoCards").replaceChildren(...cards.map(rule=>{
    const [icon,hint]=help[rule.key];
    const box=item("div","","autoBox");
    const header=item("div","","autoHead");
    const state=tag(rule.full?"Kota dolu":rule.enabled?"Etkin":rule.id?"Kapalı":"Kurulmadı",rule.full?"warn":rule.enabled?"good":"");
    header.append(item("b",icon),item("h3",rule.title),state);
    box.append(header,item("p",rule.full?"Bu tür için Discord kural sınırına ulaşıldı. Diğer kuralları Discord’dan yönet.":hint));
    if(rule.full)return box;
    const field=item(rule.key==="words"?"textarea":"input","");
    if(rule.key==="words"){
      field.rows=4; field.value=rule.words; field.placeholder="Her satıra bir ifade";
    }else if(rule.key==="mentions"){
      field.type="number";field.min=1;field.max=50;field.value=rule.limit;
    }
    if(["words","mentions"].includes(rule.key)){
      field.setAttribute("aria-label",rule.title);
      box.append(field);
    }
    const selection=info?autoExceptions(box,rule,info):null;
    // Kuralın alanlarını denetler, sonucu özetler ve onaydan sonra Discord'a kaydeder.
    // Çağıran: renderAuto.
    // Kullandığı: review.
    function save(enabled){
      const data={key:rule.key,id:rule.id,enabled};
      if(selection && enabled)Object.assign(data,selection());
      let detail=enabled?"Eşleşen mesajlar Discord tarafından engellenecek.":"Bu kural artık mesajları engellemeyecek.";
      if(enabled && ["words","mentions"].includes(rule.key)){
        field.required=true;
        if(!field.reportValidity())return;
        if(rule.key==="words")data.words=field.value;
        else data.limit=Number(field.value);
        detail+=" "+(rule.key==="words"?data.words.trim().split("\n").length+" satır.":"Etiket sınırı "+data.limit+".");
      }
      if(data.roles)detail+=" Muaf tutulanlar · "+data.roles.length+" rol, "+data.channels.length+" kanal.";
      review(rule.title+(enabled?" etkin olarak kaydedilsin mi?":" kapatılsın mı?"),detail,"autoSave",data);
    }
    const btn=item("button",rule.enabled?"Kapat":rule.id?"Etkinleştir":"Kur ve etkinleştir");
    // Kuralı açar veya kapatır.
    // Kullandığı: save.
    btn.onclick=()=>save(!rule.enabled);
    const foot=item("div","","autoHead");
    foot.append(btn);
    if(rule.enabled){
      const change=item("button","Kaydet");
      // Etkin kuralın değiştirilen ayarlarını kaydeder.
      // Kullandığı: save.
      change.onclick=()=>save(true);
      foot.append(change);
    }
    box.append(foot);
    return box;
  }));
}

// Notun hatırlatma zamanını tarih alanının beklediği Türkiye saatine çevirir.
// Çağıran: editNote, drawNotes, markdown.
function noteTime(n){
  return n.due?new Date((n.due+10800)*1000).toISOString().slice(0,16):"";
}
// Kaydedilmemiş not varsa silmeden önce sorar, yoksa hemen devam eder.
// Çağıran: showVersions, drawNotes, #noteNew.onclick.
// Kullandığı: noteTime, manage.js ask.
function leaveDraft(next){
  const old=editing&&noteList.find(n=>n.id===editing.id),body=el("noteBody").value;
  if(body===(old?.body||"")&&el("noteDue").value===(old?noteTime(old):"")||!editing&&!body.trim())return next();
  // Pencere kapanırken odağı geri aldığı için geçiş ondan sonra yapılır.
  ask({title:"Kaydedilmemiş not silinsin mi?",text:"Yazdıkların kaydedilmedi. Vazgeçersen not yerinde kalır.",ok:"Sil ve devam et",danger:true},async()=>{setTimeout(next);});
}
// Notu düzenleme alanına yükler, not verilmezse boş taslak açar.
// Çağıran: reset, request, showVersions, drawNotes ve 1 yer daha.
// Kullandığı: noteTime.
function editNote(n){
  el("noteVersions").replaceChildren();
  editing=n;
  el("noteBody").value=n?.body||"";
  el("noteDue").value= n?noteTime(n):"";
  el("noteCycle").value=n?.cycle||"tek";
  el("noteSave").textContent=n?"Değişikliği kaydet":"Not ekle";
  el("noteNew").textContent=n?"Düzenlemeyi bırak":"Temizle";
  el("noteHeading").textContent=n?"Not #"+n.id+" düzenleniyor":"Yeni not";
}
// Seçilen notun eski sürümlerini listeler.
// Çağıran: request.
// Kullandığı: editNote.
function showVersions(data){
  const n=noteList.find(x=>x.id===data.noteId);
  if(!n)return;
  const box=el("noteVersions");
  box.replaceChildren(item("strong","Not #"+n.id+" · "+(data.noteHistory.length?"Önceki metinler":"Önceki sürüm yok")));
  for(const v of data.noteHistory){
    const b=item("button","Sürüm "+v.revision+" · Taslağa al");
    // Eski metni taslağa alır. Kaydedilene kadar güncel not değişmez.
    // Kullandığı: editNote.
    b.onclick=()=>leaveDraft(()=>{editNote({...n,body:v.body});el("noteBody").focus();});
    box.append(item("p",v.body),b);
  }
  box.scrollIntoView({block:"nearest"});
}
// Notları metin, gün ve duruma göre süzüp kartlara çizer.
// Çağıran: request, sayfa açılışı.
// Kullandığı: request, noteTime, editNote, manage.js when, manage.js tag.
function drawNotes(){
  const search=el("noteFind").value.toLocaleLowerCase("tr");
  const day=el("noteDay").value;
  const stage=el("noteStage").value;
  const list=noteList.filter(n=>(!stage||stage===(n.done?"done":n.due?"plan":"open"))&&n.body.toLocaleLowerCase("tr").includes(search)&&noteTime(n).startsWith(day));
  el("noteInfo").textContent=list.length+" not · "+list.filter(n=>!n.done).length+" açık";
  el("noteRows").replaceChildren(...list.map(n=>{
    const card=item("div","","autoBox"+(n.done?" done":""));
    const edit=item("button","Düzenle");
    // Notu düzenleme alanında açar.
    // Kullandığı: editNote.
    edit.onclick=()=>leaveDraft(()=>{editNote(n);el("noteBody").focus();});
    const done=item("button",n.done?"Yeniden aç":"Tamamla");
    // Notu tamamlar veya yeniden açar. Sürüm numarası başka yerde yapılan değişikliğin ezilmesini
    // önler.
    // Kullandığı: request.
    done.onclick=()=>request("noteDone",{id:n.id,revision:n.revision});
    const actions=item("div","","deskActs");
    const versions=item("button","Geçmiş");
    // Notun önceki sürümlerini ister.
    // Kullandığı: request.
    versions.onclick=()=>request("noteHistory",{id:n.id,revision:n.revision});
    actions.append(edit,versions,done);
    if(!n.done)done.className="primary";
    const late=!n.done&&n.due&&n.due*1000<Date.now(),top=item("div","","noteTop");
    top.append(item("small","#"+n.id),n.done?tag("Tamamlandı","good"):n.due?tag((late?"Zamanı geçti · ":"")+when(n.due),late?"warn":""):tag("Tarihsiz"));
    if(n.cycle!=="tek")top.append(tag("Tekrar · "+n.cycle));
    card.append(top,item("p",n.body),actions);
    return card;
  }));
  if(!list.length)el("noteRows").append(item("p",noteList.length?"Bu süzgece uyan not yok.":"Henüz not yok. İlk notunu yandan ekle.","emptyNote"));
}
el("noteStage").onchange=el("noteDay").oninput=el("noteFind").oninput=drawNotes;
// Boş not taslağı açar.
// Kullandığı: editNote.
el("noteNew").onclick=()=>leaveDraft(()=>editNote(null));
// Yeni notu ekler ya da düzenlenen notu sürüm numarasıyla kaydeder.
// Kullandığı: request.
el("noteSave").onclick=()=>request("noteSave",{
  ...(editing?{id:editing.id,revision:editing.revision}:{}),
  body:el("noteBody").value,due:el("noteDue").value,cycle:el("noteCycle").value
});
// Bütün notları tek Markdown metninde birleştirir.
// Çağıran: #noteExport.onclick, syncNotes.
// Kullandığı: noteTime.
function markdown(){
  return noteList.map(n=>"## "+(n.done?"☑":"☐")+" Not "+n.id+" "+noteTime(n).replace("T"," ")+"\n\n"+n.body).join("\n\n---\n\n");
}
// Notları Markdown dosyası olarak indirir.
// Kullandığı: downloadFile, markdown.
el("noteExport").onclick=()=>downloadFile("Basri Notes.md",markdown(),"text/markdown");
el("noteSync").hidden=!window.showDirectoryPicker;
let lastExport="";
// Seçilen dosyayı güncel notlarla yeniler. Dosya dışarıdan değiştiyse üzerine yazmaz ve aktarımı
// durdurur.
// Çağıran: request, #noteSync.onclick.
// Kullandığı: markdown.
async function syncNotes(){
  try{
    const file=await folder.getFile();
    if(await file.text()!==lastExport)throw Error();
    const text=markdown();
    const stream=await folder.createWritable();
    await stream.write(text);
    await stream.close();
    lastExport=text;
    el("noteInfo").textContent+=" · Markdown güncellendi";
  }catch{
    folder=null;lastExport="";
    el("noteInfo").textContent="Aktarım durdu. Dosya değişmiş olabilir. Yeni bir kopya oluştur.";
  }
}
// Notların yazılacağı klasörü seçtirir ve yeni dosya açar. Seçim sırasında oturum değiştiyse işlemi
// bırakır.
// Kullandığı: syncNotes.
el("noteSync").onclick=async()=>{
  if(!session||busy||!noteList.length)return;
  const active=session;
  try{
    const dir=await window.showDirectoryPicker({mode:"readwrite"});
    if(active!==session)return;
    const handle=await dir.getFileHandle("Basri Notes "+Date.now()+".md",{create:true});
    if(active!==session)return;
    folder=handle;lastExport="";
    await syncNotes();
  }catch{el("noteInfo").textContent="Klasör seçilmedi veya yazma izni yok.";}
};

// Otomasyon sayfasının sayılarını, denetimlerini, kurallarını ve kural formunu çizer.
// Çağıran: request.
// Kullandığı: request, review.
function drawFlows(data){
  const event=el("flowEvent"),mode=el("flowMode"),limit=el("flowLimit"),wait=el("flowWait"),sample=el("flowSample");
  const selected=event.value;
  event.replaceChildren(...Object.entries(data.events).map(([key,[title]])=>new Option(title,key)));
  if(data.events[selected])event.value=selected;
  const stats=[["Etkin kural",Object.keys(data.rules).length],["Gelen · 7 gün",data.flow[0]],["Ayrılan · 7 gün",data.flow[1]]];
  el("flowStats").replaceChildren(...stats.map(([title,value])=>{
    const box=item("div","","autoBox");
    box.append(item("span",title),item("strong",number.format(value)));
    return box;
  }));
  // Başlık ve değer satırlarını yazar, veri yoksa verilen açıklamayı gösterir.
  // Çağıran: drawFlows.
  const showLines=(id,rows,empty)=>{
    el(id).replaceChildren(...(rows.length?rows.map(([a,b])=>{
      const line=item("div","","flowLine");
      line.append(item("span",a),item("strong",b));
      return line;
    }):[item("p",empty)]));
  };
  const passed=data.checks.filter(r=>r[1]).length;
  el("flowScore").textContent=passed+" / "+data.checks.length;
  el("criticalState").textContent=data.emergency?"Acil durum açık":"Acil durum kapalı";
  showLines("flowChecks",data.checks.map(([title,ok])=>[title,ok?"Hazır":"Eksik"]));
  showLines("flowRooms",data.rooms.map(([name,n,cap])=>[name,n+(cap?" / "+cap:" kişi")]),"Şu an ses odalarında kimse yok.");
  showLines("flowCoins",[["Güncel cüzdan toplamı",number.format(data.amount[1])+" BC"],["Oynanan tur",number.format(data.rounds[0])],["Toplam bahis",number.format(data.rounds[1])+" BC"],["Oyuncuların net sonucu",number.format(data.rounds[2])+" BC"]]);
  showLines("flowRuns",data.runs.map(([ts,title,uid,result])=>[new Date(ts*1000).toLocaleString("tr-TR")+" · "+title+" · "+nameOf(uid),result]),"Henüz tetiklenen kural yok.");
  el("flowActive").replaceChildren(...Object.entries(data.rules).map(([key,r])=>{
    const b=item("button",data.events[key][0]+" · "+r.limit+" "+data.events[key][4]+" → "+data.actions[r.mode]);
    // Etkin kuralı düzenleme formunda açar.
    // Kullandığı: load.
    b.onclick=()=>{event.value=key;load();event.focus();};
    return b;
  }));
  if(!Object.keys(data.rules).length)el("flowActive").textContent="İlk kuralı yukarıdan oluşturabilirsin.";
  // Seçilen olayın kayıtlı kuralını veya varsayılan sınırlarını forma yükler.
  // Çağıran: drawFlows.
  function load(){
    const key=event.value,r=data.rules[key];
    const [,low,high,initial,unit]=data.events[key];
    limit.min=low;limit.max=high;limit.value=r?.limit??initial;
    wait.value=r?.wait??60;
    sample.value=key==="young"?Number(limit.value)-1:limit.value;
    el("flowLimitLabel").firstChild.nodeValue=unit[0].toLocaleUpperCase("tr-TR")+unit.slice(1)+" ";
    mode.replaceChildren(...Object.entries(data.actions).filter(([k])=>k!=="emergency"||["ban","delete"].includes(key)).map(([k,title])=>new Option(title,k)));
    mode.value=r?.mode||"owner";
    el("flowExplain").textContent="Her olay için bir kural kaydedilir. "+({young:"Üye olayları açık olmalı.",ticket:"Her dakika kontrol edilir.",voice:"Odaya biri katıldığında kontrol edilir.",ban:"Koruma modülü açık olmalı.",delete:"Koruma modülü açık olmalı."})[key];
    el("flowSave").textContent=r?"Değişiklikleri kaydet":"Etkinleştir";
    el("flowState").textContent=r?"Etkin":"Kapalı";
    el("flowResult").textContent="";
    el("flowOff").hidden=!r;
  }
  // Formu denetleyip kuralı dener, kaydeder veya kapatır. Deneme gerçek işlem uygulamaz.
  // Çağıran: #flowTest.onclick, #flowSave.onclick, #flowOff.onclick.
  // Kullandığı: request, review.
  function submit(test,active){
    const key=event.value;
    if(active&&(!limit.reportValidity()||!wait.reportValidity()||(test&&!sample.reportValidity())))return;
    const payload={event:key,active,...(active?{limit:Number(limit.value),wait:Number(wait.value),mode:mode.value}:data.rules[key])};
    if(test)return request("flowTest",{...payload,sample:Number(sample.value)});
    review(active?"Kuralı kaydet":"Kuralı kapat",data.events[key][0]+" · "+payload.limit+" "+data.events[key][4]+" · "+data.actions[payload.mode]+" · "+payload.wait+" dk bekleme","flowSave",payload);
  }
  event.onchange=load;
  // Kuralı örnek değerle dener.
  // Kullandığı: submit.
  el("flowTest").onclick=()=>submit(true,true);
  // Kuralı onaydan sonra etkin olarak kaydeder.
  // Kullandığı: submit.
  el("flowSave").onclick=()=>submit(false,true);
  // Kuralı onaydan sonra kapatır.
  // Kullandığı: submit.
  el("flowOff").onclick=()=>submit(false,false);
  // Alan değişince eski deneme sonucunu siler.
  for(const field of [mode,limit,sample,wait])field.oninput=()=>{el("flowResult").textContent="";};
  load();
}

// Yan menüdeki sayfaları arama metnine göre süzer ve eşleşen bölümleri açar. Arama bitince seçili
// bölüme döner.
// Çağıran: drawModules, sayfa açılışı.
// Kullandığı: lower.
function filterPages(){
  const query=lower(el("pageSearch").value.trim());
  el("tabs").classList.toggle("finding",Boolean(query));
  // Menü normalde tek bölüm açar. Aramada eşleşen bütün bölümler açılabilmeli.
  for(const fold of document.querySelectorAll("#tabs details")){
    if(query)fold.removeAttribute("name");
    else if(!fold.name){
      fold.open=Boolean(fold.querySelector('[aria-pressed="true"]'));
      fold.name="menu";
    }
  }
  for(const b of document.querySelectorAll("#tabs button")){
    b.classList.toggle("filtered",!lower(b.textContent+" "+(b.dataset.short||"")).includes(query));
    const fold=b.closest("details");
    if(query&&fold&&!b.classList.contains("filtered"))fold.open=true;
  }
}
el("pageSearch").oninput=filterPages;
// Enter ile ilk sonucu açar, Escape ile aramayı temizler.
el("pageSearch").onkeydown=e=>{
  if(e.key==="Enter"||e.key==="Escape"){
    const selected=document.querySelector("#tabs button:not([hidden]):not(.filtered)");
    el("pageSearch").value="";el("pageSearch").oninput();
    if(e.key==="Enter")selected?.click();
  }
};
window.addEventListener("keydown",e=>{
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="k"&&session&&!el("tabs").hidden&&!document.querySelector("dialog[open]")){
    e.preventDefault();openFinder();
  }
});

// Metin komutlarının ön eklerini, kanallarını ve kısayollarını forma yerleştirir.
// Çağıran: request.
// Kullandığı: settle, request.
function drawShortcuts({config:c,rooms,names,prefixes,intent,counts}){
  el("shortForm").hidden=false;
  const stats=[["Etkin metin komutu",c.enabled?names.length-c.disabled.length:0],["Slash · Bu oturum",counts.slash||0],["Metin · Bu oturum",counts.text||0]];
  el("shortcutStats").replaceChildren(...stats.map(([title,value])=>{
    const box=item("div","","autoBox");
    box.append(item("span",title),item("strong",number.format(value)));
    return box;
  }));
  const prefix=el("shortPrefix"),alt=el("shortAlt");
  prefix.replaceChildren(...prefixes.map(p=>new Option(p,p)));
  alt.replaceChildren(new Option("Kapalı",""),...prefixes.map(p=>new Option(p,p)));
  prefix.value=c.prefix;alt.value=c.alt;
  el("shortEnabled").checked=c.enabled;
  el("shortFold").checked=c.fold;
  el("shortDelete").checked=c.delete;
  el("shortWait").value=c.wait;
  el("shortTtl").value=c.ttl;
  el("shortIntent").textContent=intent?"Mesaj erişimi açık. Sıralama, seviye ve zenginler sonucu kanalda herkese görünür. Diğer sonuçlar yalnızca komutu yazan kişiye açılır. Sayaçlar bot yeniden başlayınca sıfırlanır.":"Botun mesaj içeriği erişimi kapalı. Slash komutlarını kullanabilirsin.";
  // Seçilen ön eklerle örnek komut yazar.
  // Çağıran: drawShortcuts.
  const examples=()=>{el("shortExample").textContent=[prefix.value,alt.value].filter(Boolean).map(p=>p+"yardım casino").join("   ·   ");};
  prefix.onchange=alt.onchange=examples;examples();
  // Etiketli onay kutusu kurar.
  // Çağıran: drawShortcuts.
  function check(name,checked){
    const label=item("label",""),box=item("input","");
    box.type="checkbox";box.checked=checked;
    label.append(box,document.createTextNode(" "+name));return label;
  }
  const channels=Object.entries(rooms).sort((a,b)=>a[1].localeCompare(b[1],"tr"));
  el("shortRooms").replaceChildren(...channels.map(([id,name])=>{
    const label=check("# "+name,c.channels.includes(id));
    label.firstChild.value=id;
    return label;
  }));
  el("shortNames").replaceChildren(...names.map(n=>{
    const line=item("div","","flowPair"),input=item("input","");
    input.value=c.aliases[n]||"";input.placeholder="Kısayol ekle";input.maxLength=48;input.setAttribute("aria-label",n+" kısayolları");
    line.append(check("/"+n,!c.disabled.includes(n)),input);
    return line;
  }));
  settle("shortForm",()=>request("shortcuts"));
  // Açık komutları, kısayolları ve genel ayarları tek pakette kaydeder.
  // Kullandığı: request.
  el("shortForm").onsubmit=e=>{
    e.preventDefault();
    const aliases={},disabled=[];
    Array.from(el("shortNames").children).forEach((line,k)=>{
      if(!line.firstChild.firstChild.checked)disabled.push(names[k]);
      const value=line.lastChild.value.trim();
      if(value)aliases[names[k]]=value;
    });
    request("shortcutsSave",{config:{aliases,disabled,enabled:el("shortEnabled").checked,fold:el("shortFold").checked,delete:el("shortDelete").checked,prefix:prefix.value,alt:alt.value,wait:el("shortWait").valueAsNumber,ttl:el("shortTtl").valueAsNumber,channels:Array.from(el("shortRooms").querySelectorAll("input:checked"),x=>x.value)}});
  };
}

// Bot durumu. Ekranlar kaydedilene kadar bu taslakta tutulur.
let pres=null,screens=[],pinnedScreen=null,shown=null,lastField=null;
// Bot durumu taslağını ve önizlemesini temizler. Oturum kapanınca eski bilgi kalmaması için
// kullanılır.
// Çağıran: reset.
function clearPresence(){
  pres=pinnedScreen=shown=lastField=null;screens=[];
  el("presBody").hidden=true;el("presLoading").hidden=false;
  for(const id of ["presStates","presEvery","presScreens","presTokens","presPresets","presCount","presName","presBubble","presText","presDetail","presKind","presIcon","presBio","presPage","bioCount"])el(id).replaceChildren();
  el("bioText").value="";
  el("presAvatar").getContext("2d").clearRect(0,0,128,128);
}
// İki durum ekranının aynı olup olmadığını alanlarına bakarak bulur.
// Çağıran: addScreen.
const sameScreen=(a,b)=>["kind","text","detail","url"].every(k=>a[k]===b[k]);
// Bot durumu sayfasındaki küçük düğmeleri erişilebilir adlarıyla kurar.
// Çağıran: drawPresence, drawScreens.
function presButton(text,title,action){
  const b=item("button",text);b.type="button";
  if(title){b.title=title;b.setAttribute("aria-label",title);}
  b.onclick=action;
  return b;
}
// Botun adını, resmini, hazır ekranlarını ve kayıtlı durumunu sayfaya yükler. Düzenlenen formu
// ezmez.
// Çağıran: request.
// Kullandığı: canFill, settle, presButton, drawScreens, addScreen, insertToken ve 2 yer daha.
function drawPresence(data){
  pres=data;
  el("presLoading").hidden=true;el("presBody").hidden=false;
  el("presName").textContent=data.name;
  drawAvatar(data.avatar);
  el("presTokens").replaceChildren(...Object.entries(data.values).map(([key,value])=>presButton("{"+key+"}","Şu anki değer: "+value,()=>insertToken("{"+key+"}"))));
  el("presPresets").replaceChildren(...data.presets.map(p=>presButton(data.kinds[p.kind][0]+" "+p.text,"",()=>addScreen({...p}))));
  if(canFill("presenceForm")){
    // Durum formunu kayıtlı ekranlara döndürür. Kopya kullandığı için taslak, gelen veriyi
    // değiştirmez.
    // Çağıran: drawPresence.
    // Kullandığı: settle, drawScreens, previewPresence.
    const fill=()=>{
      const c=data.config;
      screens=c.items.map(x=>({...x}));
      pinnedScreen=shown=screens[c.pick]||null;
      if(c.rotate)shown=screens[0]||null;
      el("presEvery").replaceChildren(...data.every.map(n=>new Option(n+" dakikada bir",n)));
      el("presEvery").value=c.every;el("presMode").value=c.rotate?"1":"0";
      el("presStates").replaceChildren(...Object.entries(data.states).map(([key,name])=>{
        const label=item("label",""),box=item("input","");
        box.type="radio";box.name="presState";box.value=key;box.checked=key===c.status;box.onchange=previewPresence;
        label.append(box,item("span",name));return label;
      }));
      drawScreens();
      settle("presenceForm",fill);
    };
    fill();
  }
  if(canFill("bioForm")){
    // Profil açıklamasını forma getirir. Discord'dan okunamadıysa alanı kilitler.
    // Çağıran: drawPresence.
    // Kullandığı: settle, previewPresence.
    const fill=()=>{
      el("bioText").value=data.bio||"";
      el("bioText").disabled=data.bio===null;
      el("bioNote").textContent=data.bio===null?"Discord’dan okunamadı. Biraz sonra yenile.":"Bot profilindeki “Hakkımda” bölümünde görünür.";
      previewPresence();
      settle("bioForm",fill);
    };
    fill();
  }
}
// Durum ekranlarını sırası, türü ve metin alanlarıyla yeniden çizer.
// Çağıran: fill, addScreen, sayfa açılışı.
// Kullandığı: presButton, previewPresence.
function drawScreens(){
  const rotate=el("presMode").value==="1";
  if(!screens.includes(pinnedScreen))pinnedScreen=screens[0]||null;
  if(!screens.includes(shown))shown=pinnedScreen;
  lastField=null;
  el("presEveryBox").hidden=!rotate;
  el("presScreens").replaceChildren(...screens.map((s,n)=>{
    const card=item("div","","screenRow"),head=item("div","","screenHead"),nth=n+1+". ekran";
    const pick=item("label","","screenPick"),radio=item("input","");
    radio.type="radio";radio.name="presPick";radio.checked=s===pinnedScreen;
    // Dönüşüm kapalıyken gösterilecek ekranı seçer.
    // Kullandığı: previewPresence.
    radio.onchange=()=>{pinnedScreen=shown=s;previewPresence();};
    radio.setAttribute("aria-label",nth+" gösterilsin");
    pick.append(radio,item("span","Göster"));pick.hidden=rotate;
    const kind=item("select","");
    kind.setAttribute("aria-label",nth+" türü");
    kind.append(...Object.entries(pres.kinds).map(([key,[icon,name]])=>new Option(icon+" "+name,key)));
    kind.value=s.kind;
    // Ekranı yukarı veya aşağı taşır ve klavye odağını yeni yerine götürür.
    // Çağıran: drawScreens.
    const move=step=>{
      screens.splice(n,1);screens.splice(n+step,0,s);
      drawScreens();
      const row=el("presScreens").children[n+step];
      (row.querySelector(step<0?".up:enabled":".down:enabled")||row.querySelector("select")).focus();
    };
    const up=presButton("↑",nth+" yukarı taşı",()=>move(-1)),down=presButton("↓",nth+" aşağı taşı",()=>move(1));
    up.className="up";down.className="down";
    up.disabled=!n;down.disabled=n===screens.length-1;
    head.append(rotate?item("span",String(n+1),"place"):pick,kind,up,down,presButton("🗑",nth+" sil",()=>{screens.splice(n,1);drawScreens();el("presAdd").focus();}));
    // Ekranın bir metin alanını kurup taslağa bağlar.
    // Çağıran: drawScreens.
    // Kullandığı: previewPresence.
    const field=(key,label,max,required)=>{
      const f=item("input","");
      f.value=s[key];f.placeholder=label;f.maxLength=max;f.required=required;
      f.setAttribute("aria-label",nth+" · "+label);
      // Yazılan değeri taslağa alır ve önizler.
      // Kullandığı: previewPresence.
      f.oninput=()=>{s[key]=f.value;shown=s;previewPresence();};
      // Yer tutucunun ekleneceği son alanı hatırlar. Bağlantı alanına yer tutucu eklenmez.
      // Kullandığı: previewPresence.
      f.onfocus=()=>{lastField=key==="url"?null:f;shown=s;previewPresence();};
      return f;
    };
    const text=field("text","Metin",128,true),detail=field("detail","Alt satır · isteğe bağlı",128,false),url=field("url","https://twitch.tv/kanal",200,false);
    url.type="url";
    // Türe uymayan alanlar gizlenir, yanlış seçimden dönünce yazılan kaybolmaz.
    // Yalnızca seçilen etkinlik türünün kullandığı alanları gösterir.
    // Çağıran: drawScreens.
    const fit=()=>{
      detail.hidden=s.kind==="custom";
      url.hidden=url.disabled=s.kind!=="streaming";url.required=!url.hidden;
    };
    // Etkinlik türünü değiştirir ve alanları yeniden düzenler.
    // Kullandığı: previewPresence, fit.
    kind.onchange=()=>{s.kind=kind.value;shown=s;fit();previewPresence();};
    fit();
    card.append(head,text,detail,url);
    return card;
  }));
  el("presEmpty").hidden=screens.length>0;
  const full=screens.length>=pres.limit;
  el("presCount").textContent=screens.length+" / "+pres.limit;
  for(const b of [el("presAdd"),...el("presPresets").children])b.disabled=full;
  previewPresence();
}
// Yeni durum ekranı ekler. Aynı hazır ekran varsa ikinci kez eklemek yerine onu açar.
// Çağıran: drawPresence, #presAdd.onclick.
// Kullandığı: sameScreen, drawScreens.
function addScreen(screen){
  // Aynı hazır ekran zaten varsa onu seç.
  const found=screen.text&&screens.find(x=>sameScreen(x,screen));
  if(!found){if(screens.length>=pres.limit)return;screens.push(screen);}
  shown=found||screen;
  drawScreens();
  el("presScreens").children[screens.indexOf(shown)].querySelector("input:not([type=radio])").focus();
}
// Yer tutucuyu son kullanılan metin alanına ekler ve uzunluk sınırını korur.
// Çağıran: drawPresence.
function insertToken(token){
  const f=lastField;
  if(!f)return say("Önce bir ekran metnine dokun.");
  if(f.value.length-(f.selectionEnd-f.selectionStart)+token.length>f.maxLength)return;
  f.setRangeText(token,f.selectionStart,f.selectionEnd,"end");
  f.oninput();f.focus();
}
// Botun Discord'da nasıl görüneceğini kaydetmeden gösterir. Görünmez durumda etkinliği gizler.
// Çağıran: fill, drawScreens, field, turn ve 1 yer daha.
function previewPresence(){
  if(!pres)return;
  // Metindeki yer tutucuları botun güncel değerleriyle doldurur.
  // Çağıran: previewPresence.
  const fill=text=>text.replace(/\{([^{}]+)\}/g,(all,key)=>Object.hasOwn(pres.values,key)?pres.values[key]:all);
  const state=el("presStates").querySelector("input:checked")?.value||"online",s=shown;
  el("presDot").dataset.state=state;
  // Görünmezken Discord etkinliği de göstermez.
  const visible=s&&s.text.trim()&&state!=="invisible",custom=visible&&s.kind==="custom";
  el("presBubble").hidden=!custom;el("presActivity").hidden=!visible||custom;
  el("presBubble").textContent=custom?fill(s.text):"";
  if(visible&&!custom){
    const [icon,name]=pres.kinds[s.kind];
    el("presKind").textContent=name;el("presIcon").textContent=icon;
    el("presText").textContent=fill(s.text);el("presDetail").textContent=fill(s.detail);
  }
  const at=screens.indexOf(s);
  el("presPage").textContent=state==="invisible"?"Görünmez modda etkinlik gizlenir":screens.length?"Ekran "+(at+1)+" / "+screens.length:"Etkinlik yok";
  el("presPrev").disabled=el("presNext").disabled=screens.length<2;
  el("presBio").textContent=el("bioText").value;
  el("bioCount").textContent=el("bioText").value.length+" / 400";
}
// Botun resmini önizlemeye çizer. Resim yoksa veya açılamıyorsa adının ilk harfini kullanır.
// Çağıran: drawPresence.
async function drawAvatar(data){
  const c=el("presAvatar").getContext("2d");
  if(!data){
    c.fillStyle="#5265f0";c.fillRect(0,0,128,128);
    c.fillStyle="#fff";c.font="700 60px sans-serif";c.textAlign="center";c.textBaseline="middle";
    c.fillText(Array.from(pres.name)[0]||"H",64,68);
    return;
  }
  try{
    const img=await createImageBitmap(new Blob([Uint8Array.from(atob(data),x=>x.charCodeAt(0))]));
    if(session)c.drawImage(img,0,0,128,128);
    img.close();
  }catch{drawAvatar(null);}
}
// Önizlenen ekranı değiştirir ve listenin sonunda başa döner.
// Çağıran: #presPrev.onclick, #presNext.onclick.
// Kullandığı: previewPresence.
const turn=step=>{shown=screens[(screens.indexOf(shown)+step+screens.length)%screens.length];previewPresence();};
// Önceki durum ekranını gösterir.
// Kullandığı: turn.
el("presPrev").onclick=()=>turn(-1);
// Sonraki durum ekranını gösterir.
// Kullandığı: turn.
el("presNext").onclick=()=>turn(1);
el("presMode").onchange=drawScreens;
// Boş bir durum ekranı ekler.
// Kullandığı: addScreen.
el("presAdd").onclick=()=>addScreen({kind:"playing",text:"",detail:"",url:""});
el("bioText").oninput=previewPresence;
// Ekranları, dönüş süresini ve çevrimiçi durumunu kaydeder.
// Kullandığı: request.
el("presenceForm").onsubmit=e=>{
  e.preventDefault();
  request("presenceSave",{config:{items:screens,status:el("presStates").querySelector("input:checked").value,rotate:el("presMode").value==="1",every:Number(el("presEvery").value),pick:Math.max(0,screens.indexOf(pinnedScreen))}});
};
// Botun profil açıklamasını kaydeder.
// Kullandığı: request.
el("bioForm").onsubmit=e=>{e.preventDefault();request("bioSave",{bio:el("bioText").value});};
// Sunucu sistemleri. Her form tek ayarı gönderir, sunucu yanıtı bütün sayfayı yeniler.
// Sistem ayarını eski hatayı temizleyip sunucuya gönderir.
// Çağıran: #sysTranscript.onclick, sayfa açılışı, #sysRaidOff.onclick, #sysStarOff.onclick.
// Kullandığı: request.
const sysSave=(op,data={})=>{el("sysError").textContent="";request("systemsSave",{op,...data});};
// Önemli sistem değişikliğini önce onaya sunar.
// Çağıran: #sysStrip.onclick, drawSystems, drawCup, sayfa açılışı.
// Kullandığı: review.
const sysReview=(title,detail,op,data)=>{el("sysError").textContent="";review(title,detail,"systemsSave",{op,...data});};
// Sayı alanını okur. Boş alanı sıfırdan ayırmak için null döndürür.
// Çağıran: sayfa açılışı.
const sysNumber=(form,key)=>form.elements[key].value===""?null:Number(form.elements[key].value);
// Renk örneğini ve adını yan yana çizer.
// Çağıran: drawTheme, drawOrder.
function tone(tag,name,color){
  // Etiketler çocuklarını alt alta dizer, nokta ve ad bu yüzden tek parçada durur.
  const line=item(tag,""),text=item("span",""),dot=item("span","● ");
  dot.style.color=color||"inherit";
  if(!color)dot.style.opacity=".3";
  text.append(dot,name);
  line.append(text);
  return line;
}
// Statü, seviye ve kilit renklerinin bütün bölümlerini yeniler. Başka bir kayıt, henüz
// kaydedilmemiş formu ezmez.
// Çağıran: drawSystems.
// Kullandığı: drawTheme, drawTints, drawLevels, drawLocks.
function drawLooks(looks,op){
  const fresh=(...ops)=>!op||ops.includes(op);
  drawTheme(looks);
  drawTints(looks,fresh("clubStyle","clubTheme"));
  drawLevels(looks,fresh("levelColors"));
  drawRoles(looks,fresh("roleColors","clubTheme","clubStyle"));
  drawLocks(looks);
  const blend=el("sysProduct").elements.blend;
  blend.disabled=!looks.gradient;
  el("blendNote").textContent=looks.gradient?"":"Geçişli renkler bu sunucuda kapalı. Discord bunu takviye düzeyine göre açar.";
}
// Seçilen temanın açık statü rollerinde nasıl görüneceğini gösterir.
// Çağıran: drawLooks.
// Kullandığı: sysOptions, tone.
function drawTheme({themes,tints,gradient}){
  const x=el("sysTheme").elements;
  sysOptions(x.theme,themes);
  x.blend.disabled=!gradient;
  const show=()=>{
    const tones=themes.find(t=>t[0]===x.theme.value)?.[2]||{};
    el("themeList").replaceChildren(...(tints.length?tints.map(([code,name])=>tone("span",name,tones[code])):[item("p","Önce Topluluk rolleri bölümünden statü rolü oluştur.")]));
  };
  x.theme.onchange=show;
  show();
  el("sysTheme").querySelector("button").disabled=!tints.length;
}
// Seçilen statü rolünün rengini forma yazar. Renksiz rolde önerilen renk hazır gelir.
// Çağıran: drawLooks.
// Kullandığı: sysOptions.
function drawTints({tints,gradient},refill){
  const form=el("sysTint"),x=form.elements;
  form.hidden=!tints.length;
  sysOptions(x.code,tints,"Rol seç");
  const sync=()=>{
    x.color.disabled=x.plain.checked;
    x.blend.disabled=!gradient||x.plain.checked;
    x.second.disabled=x.blend.disabled||!x.blend.checked;
  };
  const fill=()=>{
    const [,,main,second,hoist,hint]=tints.find(r=>r[0]===x.code.value)||["","","","",false,"#9274ff"];
    x.color.value=main||hint;
    x.second.value=second||hint;
    x.plain.checked=Boolean(x.code.value)&&!main;
    x.blend.checked=Boolean(second);
    x.hoist.checked=hoist;
    sync();
  };
  x.code.onchange=fill;
  x.plain.onchange=x.blend.onchange=sync;
  if(refill||!x.code.value)fill();
  else sync();
}
// Renksiz rolleri önerilen renkleriyle listeler. Kaldırılan işaret ve değişen renk, başka bir kayıt
// sayfayı yenilediğinde korunur.
// Çağıran: drawSystems.
// Kullandığı: item, lower.
let autoEdits=new Map();
function drawAuto({rows,levels,follow,limit},order,op){
  const fresh=!op||op==="autoColors",x=el("sysAuto").elements;
  if(fresh)autoEdits=new Map();
  const old=autoEdits;
  autoEdits=new Map(rows.map(([id,,color],i)=>[id,old.get(id)||{on:i<limit,color}]));
  const note=()=>{
    const count=[...autoEdits.values()].filter(v=>v.on).length;
    el("autoNote").textContent=!rows.length?"Boyanacak renksiz rol yok.":count>limit?"Tek seferde en fazla "+limit+" rol seç.":count+" rol boyanacak.";
  };
  el("autoRows").hidden=!rows.length;
  el("autoRows").replaceChildren(...rows.map(([id,name,,kind])=>{
    const state=autoEdits.get(id),line=item("div","","autoLine"),on=item("input",""),color=item("input",""),label=item("label",name);
    on.type="checkbox";on.id="auto"+id;on.checked=state.on;label.htmlFor=on.id;
    label.append(item("small",kind));
    color.type="color";color.value=state.color;color.setAttribute("aria-label",name+" rengi");
    on.onchange=()=>{state.on=on.checked;note();};
    color.oninput=()=>{state.color=color.value;};
    line.append(on,label,color);
    return line;
  }));
  el("autoLevelBox").hidden=!levels;
  el("autoLevels").textContent=levels?"Seviye renklerini aç · "+levels.map(l=>l.join(" ")).join(", "):"";
  if(fresh){x.open.checked=true;x.follow.checked=follow;}
  // Seviye rolleri yeni açıldığı için sıra ancak kayıttan sonra önizlenebilir.
  const pending=Boolean(order.rows?.length)&&!order.ready;
  el("autoOrder").hidden=!pending;
  el("autoOrder").onclick=()=>{el("orderBox").open=true;el("orderNote").scrollIntoView({block:"center"});};
  note();
  if(op==="autoColors"&&pending)el("autoNote").textContent="Kaydedildi. Üyelerin seçtiği renk üstte kalsın diye şimdi rol sırasını incele.";
}
// Her statü için sunucudaki rolleri seçtirir. Yalnızca değişen satırlar gönderilir.
// Çağıran: drawSystems.
// Kullandığı: item, lower.
let linkEdits={};
function drawLinks({codes,roles},refill){
  if(refill)linkEdits={};
  // Rolün bağlı olduğu veya seçildiği statüler aynı anda ikinci kez seçilemez.
  const now=code=>code[0] in linkEdits?linkEdits[code[0]]:code[2];
  const set=(code,rid)=>{if(rid===code[2])delete linkEdits[code[0]];else linkEdits[code[0]]=rid;};
  for(const id of Object.keys(linkEdits))if(linkEdits[id]&&!roles.some(r=>r[0]===linkEdits[id]&&!r[2]))delete linkEdits[id];
  // Adın başındaki simge, boşluk ve büyük harf farkı eşleşmeyi bozmaz.
  const plain=name=>lower(name).replace(/[^\p{L}\p{N}]/gu,"");
  const draw=(text="")=>{
    const taken=new Set(codes.map(now).filter(Boolean));
    el("linkRows").replaceChildren(...codes.map(code=>{
      const line=item("label","","linkLine"+(code[0] in linkEdits?" changed":"")),box=document.createElement("select");
      box.append(new Option("Bağlı değil",""),...roles.map(([id,name,problem])=>{
        const option=new Option(name+(problem?" · "+problem:""),id);
        option.disabled=id!==code[2]&&(Boolean(problem)||(taken.has(id)&&id!==now(code)));
        return option;
      }));
      box.value=now(code);
      box.onchange=()=>{set(code,box.value);draw();};
      line.append(item("span",code[1]),box);
      return line;
    }));
    const count=Object.keys(linkEdits).length;
    el("linkNote").textContent=text||(count?count+" statü değişecek.":"");
  };
  el("linkHint").onclick=()=>{
    let found=0;
    for(const code of codes){
      const taken=new Set(codes.map(now));
      const match=roles.filter(r=>!r[2]&&r[0]!==code[2]&&!taken.has(r[0])&&plain(r[1])===plain(code[1]));
      // Birden fazla aday varsa kararı kurucu verir.
      if(!(code[0] in linkEdits)&&match.length===1){set(code,match[0][0]);found++;}
    }
    draw(found?"":"Aynı adı taşıyan başka uygun rol yok. Listeden kendin seç.");
  };
  draw();
}
// Bütün rolleri Discord sırasıyla renk seçicileriyle listeler. Yalnızca değişen renkler gönderilir.
// Çağıran: drawLooks.
// Kullandığı: item, tone, sysReview.
let roleEdits=new Map();
function drawRoles({roles},refill){
  if(refill)roleEdits=new Map();
  // Silinen veya artık değiştirilemeyen rolün bekleyen rengi gönderilmesin.
  for(const id of roleEdits.keys())if(!roles.some(r=>r[0]===id&&!r[4]))roleEdits.delete(id);
  const note=()=>{el("rolesNote").textContent=roleEdits.size?roleEdits.size+" rol değişecek.":"";};
  const paint=(id,main)=>{
    // Eski renge dönülürse geçiş de korunur, yeni renk tek renk olur.
    const old=roles.find(r=>r[0]===id)[2];
    if(main===old)roleEdits.delete(id);
    else roleEdits.set(id,[main,""]);
  };
  const draw=()=>{
    el("roleRows").replaceChildren(...roles.map(([id,name,old,second,problem])=>{
      const main=roleEdits.has(id)?roleEdits.get(id)[0]:old;
      const line=tone("div",name+(second&&!roleEdits.has(id)?" · geçişli":""),main);
      line.className="roleLine"+(roleEdits.has(id)?" changed":"");
      if(problem){line.append(item("small",problem));return line;}
      const box=item("input",""),clear=item("button",main?"Renksiz":old?"Geri al":"Renksiz");
      box.type="color";box.value=main||"#99aab5";box.setAttribute("aria-label",name+" rengi");
      box.onchange=()=>{paint(id,box.value);draw();};
      clear.type="button";clear.disabled=!main&&!old;
      clear.setAttribute("aria-label",name+" · "+clear.textContent);
      clear.onclick=()=>{paint(id,main?"":old);draw();};
      line.append(box,clear);
      return line;
    }));
    note();
  };
  const hints=roles.filter(r=>r[5]&&!r[2]&&!r[4]);
  el("rolesHint").hidden=!hints.length;
  el("rolesHint").onclick=()=>{for(const r of hints)paint(r[0],r[5]);draw();};
  draw();
}
// Kademelerin seviye alanlarını çizer.
// Çağıran: drawLooks.
// Kullandığı: tone.
function drawLevels({levels,tiers},refill){
  el("levelState").textContent=levels.active?"Etkin":"Kapalı";
  el("levelsOff").hidden=!levels.active;
  el("levelsOff").onclick=()=>sysReview("Seviye renkleri kapatılsın mı?","Roller birkaç dakika içinde üyelerden alınır, silinmez.","levelColors",{active:false,levels:levels.levels});
  if(!refill&&el("levelRows").childElementCount)return;
  el("levelRows").replaceChildren(...tiers.map(([name,color],i)=>{
    const label=tone("label",name,color),box=item("input","");
    box.type="number";box.min=2;box.max=1000;box.value=levels.levels[i]??"";
    label.append(box);
    return label;
  }));
}
// Koşullu palet renklerini listeler, seçim alanını yeniler.
// Çağıran: drawLooks.
// Kullandığı: sysRows, sysOptions.
function drawLocks({locks}){
  const text=(rule,level)=>rule==="boost"?"Takviye yapanlar":"Seviye "+level;
  sysRows("lockList",locks.filter(r=>r[2]!=="open").map(([name,,rule,level])=>[name,text(rule,level),"Herkese aç",()=>sysSave("paletteLock",{name,rule:"open"})]),"Bütün renkler herkese açık.");
  const x=el("sysLock").elements;
  sysOptions(x.name,locks.map(r=>[r[0],r[0]]),"Renk seç");
  x.rule.onchange=()=>{x.level.disabled=x.rule.value!=="level";};
  x.rule.onchange();
}
// Renk seçme koşulunu ve koşul dışında kalacak üye sayısını gösterir.
// Çağıran: drawSystems.
// Kullandığı: sysNumber, sysReview.
function drawColorRule(rule,refill){
  const form=el("sysAccess"),x=form.elements;
  el("accessState").textContent=rule.active?"Koşullu":"Herkese açık";
  if(refill){x.staff.checked=rule.staff;x.boost.checked=rule.boost;x.need.value=rule.need??"";}
  const lost=()=>{
    const need=sysNumber(form,"need");
    return rule.holders.filter(([staff,boost,level])=>!(x.staff.checked&&staff||x.boost.checked&&boost||need&&level>=need)).length;
  };
  const note=()=>{
    const above=rule.visible.filter(r=>r[1]).map(r=>r[0]),left=rule.visible.filter(r=>!r[1]).map(r=>r[0]);
    el("accessNote").textContent=rule.problem||[
      lost()?"Renk seçmiş "+lost()+" üye koşulun dışında, renkleri kalkar.":"Renk seçmiş üyelerin hepsi koşulu karşılıyor.",
      x.staff.checked&&above.length?above.join(", ")+" botun üstünde. Seçilen renk görünsün diye rengini Discord’dan kaldır.":"",
      rule.active&&rule.staff&&left.length?left.join(", ")+" yeniden renklendirilmiş. Koşulu tekrar uygula.":""
    ].filter(Boolean).join(" ");
  };
  for(const box of [x.staff,x.boost,x.need])box.oninput=note;
  note();
  el("accessOff").hidden=!rule.active;
  el("accessOff").onclick=()=>sysReview("Renk seçimi herkese açılsın mı?","Bütün kayıtlı üyeler /renk kullanabilir. Yetkili rolleri kendi rengine döner.","colorAccess",{active:false});
  form.onsubmit=e=>{
    e.preventDefault();
    sysReview("Renk seçme koşulu uygulansın mı?",[
      lost()?lost()+" üyenin seçtiği renk birkaç dakika içinde kalkar ve geri alınca geri gelmez.":"",
      x.staff.checked?"Yetkili renkleri yetkisiz ayrı rollere taşınır, yetkili rollerinin kendisi renksiz görünür. İzinler ve üyelerin yetkisi değişmez. Rol sırası da düzenlenir.":""
    ].filter(Boolean).join(" ")||"Koşul hemen geçerli olur.","colorAccess",{active:true,staff:x.staff.checked,boost:x.boost.checked,need:sysNumber(form,"need")});
  };
}
// Önerilen rol sırasını yukarıdan aşağıya çizer. Sıra doğruysa düğmeyi gizler.
// Çağıran: drawSystems.
// Kullandığı: item, sysReview.
function drawOrder(order){
  const rows=order.rows||[];
  el("orderNote").textContent=order.problem||[order.ready?"Sıra doğru.":"Sıra düzenlenmeli. Önce önerilen sırayı incele.",order.warning].filter(Boolean).join(" ");
  el("orderBox").hidden=!rows.length;
  el("orderList").replaceChildren(...rows.map(([name,color,kind])=>tone("li",name+(kind?" · "+kind:""),color)));
  el("orderApply").hidden=!rows.length||order.ready;
  el("orderApply").onclick=()=>sysReview("Rol sırası düzenlensin mi?","Üye renkleri statü, seviye ve market renklerinin üstüne taşınır. Yetkili rolleri kendi aralarındaki sırayı korur.","roleOrder",{stamp:order.stamp});
}
// Seçim listesini yeniler ve hâlâ varsa eski seçimi korur.
// Çağıran: drawSystems, drawCup.
function sysOptions(select,rows,first){
  const keep=select.value;
  select.replaceChildren(...(first?[new Option(first,"")]:[]),...rows.map(([id,name])=>new Option(name,id)));
  if([...select.options].some(o=>o.value===keep))select.value=keep;
}
// Ürün, takip ve uyarı kademesi gibi listeleri işlem düğmeleriyle çizer.
// Çağıran: drawSystems.
function sysRows(id,rows,empty){
  el(id).replaceChildren(...(rows.length?rows.map(([text,detail,label,act])=>{
    const line=item("div","","flowLine"),names=item("span",text),button=item("button",label);
    if(detail)names.append(document.createElement("br"),item("small",detail));
    button.onclick=act;
    line.append(names,button);
    return line;
  }):[item("p",empty)]));
}
// Sunucu sistemleri sayfasındaki bütün kartları son ayarlarla yeniler. Ekleme başarılıysa ilgili
// formu boşaltır.
// Çağıran: request.
// Kullandığı: sysSave, sysReview, sysOptions, sysRows, drawBanter, drawCup ve 1 yer daha.
function drawSystems(s,op){
  el("publisherBox").hidden=!s.applications;
  const list=el("publisherList");
  list.replaceChildren();
  for(const a of s.applications||[]){
    const box=item("article"),buttons=item("div","","actions");
    const channel=item("a",a.platform+" · "+a.target);
    channel.href=({kick:"https://kick.com/",twitch:"https://www.twitch.tv/",youtube:"https://www.youtube.com/channel/"})[a.platform]+encodeURIComponent(a.target);
    channel.target="_blank";channel.rel="noopener noreferrer";
    box.append(item("strong",a.name+" · "+a.uid),item("p",a.bio),channel,item("p",a.schedule+" · "+a.theme));
    for(const approve of [true,false]){
      const button=item("button",approve?"Onayla":"Reddet",approve?"primary":"");
      button.onclick=()=>sysReview(approve?"Yayıncı başvurusu onaylansın mı?":"Başvuru reddedilsin mi?",a.name+" · "+a.uid+" · "+channel.textContent+(approve?" • Yayıncı erişimi ve otomatik takip açılır.":""),"publisherReview",{uid:a.uid,ticket:a.ticket,approve});
      buttons.append(button);
    }
    box.append(buttons);list.append(box);
  }
  if(!list.childElementCount)list.append(item("p","Bekleyen başvuru yok."));
  const roles=s.club||[];
  el("clubSummary").textContent="Hazır roller · "+(roles.filter(r=>r[2]).map(r=>r[1]).join(", ")||"Henüz yok");
  sysOptions(el("sysClub").elements.code,roles.filter(r=>!r[2]),"Rol seç");
  sysOptions(el("sysGrant").elements.code,roles.filter(r=>r[2]&&r[3]),"Statü seç");
  drawLooks(s.looks,op);
  drawLinks(s.links||{codes:[],roles:[]},!op||op==="clubLink");
  drawOrder(s.order||{});
  drawColorRule(s.access||{holders:[],visible:[]},!op||op==="colorAccess");
  drawAuto(s.auto||{rows:[],levels:null,follow:false,limit:0},s.order||{},op);
  el("clubHub").onclick=()=>sysReview("Yayın Merkezi kurulsun mu?","Yayıncı ve Partner Yayıncı gerektirir. Üyelere canlı yayınlar, duyurular, klipler, takvim, sohbet ve ses odası açılır. Kulis yalnızca yayıncılara açılır. Mevcut kanallar korunur.","clubHub",{});
  // Sistemin etkin veya kapalı olduğunu rozete yazar.
  // Çağıran: drawSystems.
  const badge=(id,on)=>{el(id).textContent=on?"Etkin":"Kapalı";};
  if({shopAdd:1,feedAdd:1,cupCreate:1}[op])el({shopAdd:"sysProduct",feedAdd:"sysFeed",cupCreate:"sysCupNew"}[op]).reset();
  badge("sysStripState",s.strip);
  el("sysStrip").textContent=s.strip?"Kapat":"Etkinleştir";
  el("sysStrip").className=s.strip?"":"primary";
  // Yetkili korumasını, etkisini açıklayan onaydan sonra değiştirir.
  // Kullandığı: sysReview.
  el("sysStrip").onclick=()=>s.strip?sysReview("Yetkili koruması kapatılsın mı?","Bot artık kimsenin rolünü otomatik almaz.","strip",{active:false}):sysReview("Yetkili koruması açılsın mı?","60 saniyede 3 silme, atma veya yasaklama yapan yetkilinin rolleri alınır. Sunucu sahibi ve muaf rol etkilenmez.","strip",{active:true});
  el("sysRaidState").textContent=s.raid?"Özel":"Varsayılan";
  const raid=el("sysRaid").elements;
  // Başka bir kayıt, henüz kaydedilmemiş alanları ezmesin.
  if(s.raid&&(!op||op==="raid")){raid.count.value=s.raid.count;raid.seconds.value=s.raid.seconds;raid.emergency.checked=s.raid.emergency;raid.timeout.value=s.raidTimeout;}
  el("sysRaidOff").hidden=!s.raid;
  sysRows("sysSteps",s.steps.map(([n,,text])=>[n+". uyarı",text,"Kaldır",()=>sysReview("Kademe kaldırılsın mı?",n+". uyarı · "+text,"warnStep",{count:n,penalty:0})]),"Henüz kademe yok.");
  if(!op||op==="warnDays")el("sysDays").elements.days.value=s.warnDays;
  badge("sysTranscriptState",s.transcript&&s.transcriptReady);
  el("sysTranscriptNote").textContent=!s.transcriptReady?"Döküm için özel destek logunu ve mesaj içeriği erişimini ayarla.":s.transcript?"Kapanan talebin son 500 mesajı özel destek loguna eklenir. Üyeye kapatmadan önce bildirilir.":"Kapanan taleplerin mesajları kaydedilmez.";
  el("sysTranscript").textContent=s.transcript?"Kapat":"Aç";
  // Destek talebi dökümünü açar veya kapatır.
  // Kullandığı: sysSave.
  el("sysTranscript").onclick=()=>sysSave("transcript",{active:!s.transcript});
  sysRows("sysShop",s.shop.map(([id,name,price,icon,text])=>[icon+" "+name+" · "+number.format(price)+" BC",text,"Kaldır",()=>sysReview("Ürün satıştan kalksın mı?",name+" · Daha önce alanlarda kalır.","shopRemove",{id})]),"Henüz özel ürün yok. Hazır temalar satışta kalır.");
  sysOptions(el("sysProduct").elements.role,s.roles);
  for(const id of ["sysCupNew","sysFeed","sysStar"])sysOptions(el(id).elements.channel,s.channels.map(([id,name])=>[id,"#"+name]));
  sysOptions(el("sysFeed").elements.role,s.mentions,"Etiketleme yok");
  sysOptions(el("sysBind").elements.feed,s.feeds.filter(r=>r[1]!=="youtube").map(r=>[String(r[0]),r[1]+" · "+r[2]]),"Yayın seç");
  sysRows("sysFeeds",s.feeds.map(([id,platform,name,channel])=>[name,(platform==="kick"?"Kick":platform==="twitch"?"Twitch":"YouTube")+" → #"+channel,"Kaldır",()=>sysReview("Takip kaldırılsın mı?",name,"feedRemove",{id})]),"Takip edilen hesap yok.");
  badge("sysStarState",s.star);
  if(s.star&&(!op||op==="star")){el("sysStar").elements.channel.value=s.star[0];el("sysStar").elements.stars.value=s.star[1];}
  el("sysStarOff").hidden=!s.star;
  // Başka bir kart kaydedilince yarım kalan cevap metinlerini silme.
  if(!op||op==="banter")drawBanter(s.banter);
  badge("sysBanterState",s.banter.enabled&&s.banter.intent);
  drawCup(s.cup);
  sysKind();
}
// Botun sohbet cevaplarını, sıklığını ve konuşabileceği kanalları forma yükler.
// Çağıran: drawSystems.
function drawBanter(b){
  const form=el("sysBanter").elements;
  el("banterNote").textContent=b.intent?"Hasan Basri etiketlendiğinde veya adı geçtiğinde bu listeden cevap verir. Destek, kayıt, log ve not kanallarında konuşmaz.":"Botun mesaj içeriği erişimi kapalı. Açmadan bu özellik çalışmaz.";
  form.active.checked=b.enabled;
  form.level.replaceChildren(...b.levels.map(([key,name])=>new Option(name,key)));
  form.level.value=b.level;
  el("banterRooms").replaceChildren(...(b.rooms.length?b.rooms.map(([id,name,on])=>{
    const label=item("label","","check"),box=item("input","");
    box.type="checkbox";box.value=id;box.checked=on;
    label.append(box,document.createTextNode(" # "+name));
    return label;
  }):[item("p","Botun yazabildiği uygun kanal yok.")]));
  el("banterReplies").replaceChildren(...b.replies.map(([kind,note,lines,custom])=>{
    const box=item("details",""),text=item("textarea","");
    text.value=lines.join("\n");text.rows=6;text.dataset.kind=kind;text.setAttribute("aria-label",kind+" cevapları");
    box.append(item("summary",kind[0].toLocaleUpperCase("tr-TR")+kind.slice(1)+" · "+lines.length+(custom?" · Düzenlendi":"")),item("p",note),text);
    return box;
  }));
}
// Açık turnuvanın kaydını veya bekleyen maçlarını yönetim düğmeleriyle gösterir.
// Çağıran: drawSystems.
// Kullandığı: sysReview, sysOptions.
function drawCup(cup){
  el("sysCupNew").hidden=Boolean(cup);
  if(!cup){el("sysCup").replaceChildren(item("p","Açık turnuva yok."));return;}
  const open=cup.state==="kayıt",actions=item("div","","actions"),cancel=item("button","İptal et");
  const parts=[item("p",cup.title+" · "+(open?"Kayıt "+cup.count+" / "+cup.capacity:cup.matches.length+" maç bekliyor"))];
  if(open){
    const start=item("button","Başlat","primary");
    // Turnuva kaydını kapatıp eşleşmeleri başlatmadan önce onay ister.
    // Kullandığı: sysReview.
    start.onclick=()=>sysReview("Turnuva başlasın mı?","Kayıtlar kapanır ve eşleşmeler belirlenir.","cupStart");
    actions.append(start);
  }else{
    for(const [a,left,b,right] of cup.matches){
      const line=item("div","","flowPair");
      for(const [id,name,other] of [[a,left,right],[b,right,left]]){
        const button=item("button",name+" kazandı");
        // Maçın kazananını onaydan sonra kaydeder.
        // Kullandığı: sysReview.
        button.onclick=()=>sysReview("Sonuç kaydedilsin mi?",name+", "+other+" karşısında kazandı.","cupResult",{winner:id});
        line.append(button);
      }
      parts.push(line);
    }
    const label=item("label","Yanlış sonucu düzelt · gerçek kazanan"),select=item("select",""),fix=item("button","Düzelt");
    sysOptions(select,cup.players);
    label.append(select);
    // Son maçta yanlış girilen kazananı düzeltir.
    // Kullandığı: sysReview.
    fix.onclick=()=>sysReview("Son maçın sonucu değişsin mi?",select.selectedOptions[0].text+" kazanan olarak yazılacak.","cupFix",{winner:select.value});
    parts.push(label);
    actions.append(fix);
  }
  // Turnuvayı ödül vermeden iptal etmeden önce onay ister.
  // Kullandığı: sysReview.
  cancel.onclick=()=>sysReview("Turnuva iptal edilsin mi?","Ödül verilmez ve maç odaları kapanır.","cupCancel");
  actions.append(cancel);
  el("sysCup").replaceChildren(...parts,actions);
}
// Seçilen türe ait alanları göster. Gizli alan zorunlu kalmaz.
// Ürün veya ceza türüne göre gereken alanları açar. Gizlenen süre alanı gönderimi engellememesi
// için kapatılır.
// Çağıran: drawSystems, sayfa açılışı.
function sysKind(){
  const product=el("sysProduct"),kind=product.elements.kind.value;
  for(const field of product.querySelectorAll("[data-kind]"))field.hidden=field.dataset.kind!==kind;
  product.querySelector("[data-days]").hidden=kind==="title";
  product.elements.days.disabled=kind==="title";
  const blend=product.elements.blend;
  product.elements.second.disabled=kind!=="color"||blend.disabled||!blend.checked;
  const step=el("sysStep"),timed=step.elements.kind.value==="minutes";
  el("sysMinutes").hidden=!timed;
  step.elements.minutes.disabled=!timed;
}
el("sysProduct").elements.blend.onchange=el("sysProduct").elements.kind.onchange=el("sysStep").elements.kind.onchange=sysKind;
// sysForm: Sistem formlarını ortak gönderme yoluna bağlar.
// Çağıran: sayfa açılışı.
// el(id).onsubmit: Sayfanın yenilenmesini önleyip formu kendi kaydetme işlevine verir.
function sysForm(id,send){el(id).onsubmit=e=>{e.preventDefault();send(e.target,e.target.elements);};}
sysForm("sysRaid",(f,x)=>sysSave("raid",{active:true,count:sysNumber(f,"count"),seconds:sysNumber(f,"seconds"),timeout:sysNumber(f,"timeout"),emergency:x.emergency.checked}));
// Özel baskın sınırlarını kaldırıp varsayılana döner.
// Kullandığı: sysSave.
el("sysRaidOff").onclick=()=>sysSave("raid",{active:false});
sysForm("sysStep",(f,x)=>{
  const data={count:sysNumber(f,"count"),penalty:x.kind.value==="minutes"?sysNumber(f,"minutes"):x.kind.value};
  sysReview("Kademe kaydedilsin mi?",data.count+". uyarıda · "+x.kind.selectedOptions[0].text+(x.kind.value==="minutes"?" · "+data.penalty+" dakika":""),"warnStep",data);
});
sysForm("sysDays",f=>sysSave("warnDays",{days:sysNumber(f,"days")}));
sysForm("sysProduct",(f,x)=>sysSave("shopAdd",{name:x.name.value,kind:x.kind.value,role:x.role.value,color:x.color.value,color2:x.second.disabled?"":x.second.value,price:sysNumber(f,"price"),days:sysNumber(f,"days"),stock:sysNumber(f,"stock"),sale:sysNumber(f,"sale")}));
sysForm("sysCupNew",(f,x)=>sysReview("Turnuva kayıtları açılsın mı?","#"+x.channel.selectedOptions[0]?.text.slice(1)+" kanalına kayıt kartı gönderilir.","cupCreate",{title:x.title.value,channel:x.channel.value,capacity:sysNumber(f,"capacity"),prize:sysNumber(f,"prize"),teams:x.teams.checked,third:x.third.checked,rooms:x.rooms.checked}));
sysForm("sysClub",(f,x)=>sysReview("Yeni rol oluşturulsun mu?",x.code.selectedOptions[0].text+" yönetim izni olmadan, statü rolüyse hazır rengiyle oluşturulur.","clubCreate",{code:x.code.value}));
sysForm("sysGrant",(f,x)=>sysReview(x.mode.selectedOptions[0].text+" · "+x.code.selectedOptions[0].text,x.uid.value+(x.mode.value==="clubRemove"?"":Number(x.days.value)?" · "+x.days.value+" gün":" · Süresiz"),x.mode.value,{code:x.code.value,uid:x.uid.value,days:sysNumber(f,"days")}));
sysForm("sysTint",(f,x)=>sysSave("clubStyle",{code:x.code.value,main:x.plain.checked?"":x.color.value,second:x.second.disabled?"":x.second.value,hoist:x.hoist.checked}));
sysForm("sysTheme",(f,x)=>sysReview(x.theme.selectedOptions[0].text+" teması uygulansın mı?","Açık statü rollerinin rengi değişir. Üyelerin kendi seçtiği renkler aynı kalır. İşlem geçmişinden geri alabilirsin.","clubTheme",{theme:x.theme.value,blend:x.blend.checked&&!x.blend.disabled}));
sysForm("sysLevels",()=>sysReview("Seviye renkleri açılsın mı?","Eksik roller yetkisiz oluşturulur. Dağıtım birkaç dakika sürebilir.","levelColors",{active:true,levels:Array.from(el("levelRows").querySelectorAll("input"),i=>i.value===""?null:Number(i.value))}));
sysForm("sysAuto",(f,x)=>{
  const picks=Object.fromEntries([...autoEdits].filter(([,v])=>v.on).map(([id,v])=>[id,v.color])),count=Object.keys(picks).length;
  const open=x.open.checked&&!el("autoLevelBox").hidden;
  sysReview("Otomatik renkler uygulansın mı?",[count?count+" rol listedeki rengiyle boyanır.":"",open?"Eksik seviye rolleri yetkisiz oluşturulur ve birkaç dakika içinde üyelere dağıtılır.":"",x.follow.checked?"Sonradan açtığın renksiz roller de boyanır.":"","Renkleri işlem geçmişinden geri alabilirsin."].filter(Boolean).join(" "),"autoColors",{picks,open,follow:x.follow.checked});
});
sysForm("sysLink",(f,x)=>{
  const count=Object.keys(linkEdits).length;
  if(!count){el("linkNote").textContent="Önce bir statünün rolünü değiştir.";return;}
  sysReview(count+" statünün rolü değişsin mi?","Bot bundan sonra seçtiğin rolleri verir ve süresi dolunca geri alır. Rolün açtığı kanallar statüyü alan üyeye de açılır. Yayıncı rollerine Yayın Merkezi erişimi eklenir."+(x.move.checked?" Eski rolü taşıyan üyelere yeni rol de verilir.":""),"clubLink",{links:{...linkEdits},move:x.move.checked});
});
sysForm("sysRoles",()=>{
  if(!roleEdits.size){el("rolesNote").textContent="Önce bir rolün rengini değiştir.";return;}
  sysReview(roleEdits.size+" rolün rengi değişsin mi?","Yalnızca renkler değişir. İşlem geçmişinden geri alabilirsin.","roleColors",{colors:Object.fromEntries(roleEdits)});
});
sysForm("sysLock",(f,x)=>sysSave("paletteLock",{name:x.name.value,rule:x.rule.value,level:x.rule.value==="level"?sysNumber(f,"level"):0}));
sysForm("sysBind",(f,x)=>sysReview("Yayın bağlantısı değişsin mi?",x.feed.selectedOptions[0].text+" · "+(x.uid.value||"Kaldır"),"clubBind",{id:Number(x.feed.value),uid:x.uid.value}));
sysForm("sysFeed",(f,x)=>sysSave("feedAdd",{platform:x.platform.value,target:x.target.value,channel:x.channel.value,role:x.role.value}));
sysForm("sysStar",(f,x)=>sysSave("star",{active:true,channel:x.channel.value,stars:sysNumber(f,"stars")}));
// Yıldız panosunu kapatır.
// Kullandığı: sysSave.
el("sysStarOff").onclick=()=>sysSave("star",{active:false});
sysForm("sysBanter",(f,x)=>sysSave("banter",{active:x.active.checked,level:x.level.value,channels:Array.from(el("banterRooms").querySelectorAll("input:checked"),b=>b.value),replies:Object.fromEntries(Array.from(el("banterReplies").querySelectorAll("textarea"),t=>[t.dataset.kind,t.value.split("\n")]))}));
