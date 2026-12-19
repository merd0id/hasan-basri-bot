"use strict";
const el = id => document.getElementById(id);
let session = "";
let activity=[];
let busy = false;
let timeout;
const number = new Intl.NumberFormat("tr-TR");
// Metni HTML olarak yorumlamadan yeni DOM düğümüne yaz.
function item(tag, text, cls) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  node.textContent = text;
  return node;
}
// Oturum sona erince ekranı ve yerel durumu temizle.
function reset() {
  clearTimeout(timeout);
  session = "";
  records = people = [];
  el("announce").reset();
  el("greet").reset();
  el("confirm").onclose=null;
  for(const id of ["sample","preview","target","queue","detail","question"]) el(id).replaceChildren();
  for (const id of ["hours","peak","traffic","staff","members","logs","health","leaders","economy","logtype"]) el(id).replaceChildren();
  el("logsearch").value = el("membersearch").value = "";
  el("confirm").returnValue="";
  show("overview");
  activity=[]; el("xp").value="";
  el("code").value = "";
  el("dashboard").hidden = el("exit").hidden = true;
  el("sign").hidden = false;
  el("confirm").close();
  for (const id of ["guild","metrics","chart","modules","security","history","summary"]) el(id).replaceChildren();
}
// Ayarın açık veya kapalı görünümünü oluştur.
function setting(key, title, on, hint) {
  const row = item("div", "", "switch");
  const label = item("div",title);
  if (hint) label.append(item("small",hint));
  const button = item("button",on ? "Açık" : "Kapalı");
  button.setAttribute("role","switch");
  button.setAttribute("aria-checked",String(on));
  button.setAttribute("aria-label",title);
  button.onclick = () => {
    const dialog = el("confirm");
    dialog.returnValue = "";
    el("question").textContent = title + (on ? " kapatılsın mı?" : " açılsın mı?");
    el("detail").textContent = hint || "Değişiklik sunucunun ek özelliklerine hemen uygulanacak.";
    dialog.onclose = () => {
      if (dialog.returnValue === "ok" && session) request("set",{key,value:!on});
    };
    dialog.showModal();
  };
  row.append(label,button);
  return row;
}
// API yanıtından ana ekranı yenile.
function paint(s) {
  el("sign").hidden = true;
  el("dashboard").hidden = el("exit").hidden = false;
  el("version").textContent = "v" + s.version;
  el("guild").textContent = s.name;
  el("metrics").replaceChildren(...[["Toplam üye",s.members],["Kayıt bekleyen",s.pending],["Açık talep",s.tickets],["Aktif çekiliş",s.draws]].map(([name,n]) => {
    const card = item("div","","metric");
    card.append(item("span",name),item("b",n == null ? "—" : number.format(n)));
    return card;
  }));
  for(const id of ["controls","privateStats","heatmap","tabs"]) el(id).hidden=!!s.readonly;
  el("overview").classList.toggle("reader",!!s.readonly);
  if(s.readonly){
    show("overview");
    el("version").textContent="Salt okunur";
    activity=s.activity;
    chart();
    return;
  }
  details(s);
  publishing(s);
  activity=s.activity;
  chart();
  el("xp").value=s.xp;
  const labels=Object.fromEntries(s.modules.map(m=>[m.key,m.title]));
  Object.assign(labels,{log_preview:"Log metni",reader:"Moderatör özeti",weekly_report:"Haftalık rapor",message_xp:"Mesaj XP",protect:"Koruma",emergency:"Acil durum"});
  el("history").replaceChildren(...s.history.map(([ts,actor,key,value])=>{
    const line=item("p",labels[key]+" · "+(key==="message_xp"?value:value?"Açık":"Kapalı"));
    line.append(item("small",new Date(ts*1000).toLocaleString("tr-TR")+" · "+actor));
    return line;
  }));
  if(!s.history.length) el("history").textContent="Henüz değişiklik yok.";
  el("security").replaceChildren(
    setting("log_preview","Log metni",s.log_preview,"Açık kanallarda önbellekteki ilk 280 karakter özel Discord loguna kopyalanır. Hassas metin filtresi her şeyi yakalayamaz."),
    setting("reader","Moderatör özeti",s.reader,"OAuth2 ile yalnızca genel istatistikleri açar."),
    setting("weekly_report","Haftalık rapor",s.weekly_report,"Pazartesi 09.00’dan sonra bot log kanalına gönderilir."),
    setting("protect","Sohbet koruması",s.protect,"Kurallara aykırı mesajları siler."),
    setting("emergency","Acil durum",s.emergency,"Moderatör işlemlerini ve yeni başvuruları durdurur.")
  );
  el("modules").replaceChildren(...s.modules.map(m => setting(m.key,m.title,m.on)));
}
// Seçilen dönem ve ölçütle grafiği tekrar çiz.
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
el("xpform").onsubmit=e=>{e.preventDefault();request("set",{key:"message_xp",value:Number(el("xp").value)});};
// İstekleri tek noktadan gönder. Oturum bilgisini konsola yazma.
async function request(action,more={},state="") {
  if (busy) return;
  busy=true;
  el("message").textContent="Bağlanılıyor…";
  const auth=state || (action==="login" ? el("code").value.trim() : session);
  el("code").value="";
  try {
    const result=await fetch("/api",{method:"POST",redirect:"error",headers:{"Content-Type":"application/json","Authorization":"Bearer "+auth},body:JSON.stringify({action,...more})});
    if ([401,403].includes(result.status)) {
      reset();
      throw Error("Kod veya oturum geçersiz. /webpanel ile yenisini al.");
    }
    if (result.status===409) throw Error("Önce Discord mesaj içeriği erişimini aç.");
    if (!result.ok) throw Error("İşlem doğrulanamadı. Durumu yenile.");
    const data=await result.json();
    if(data.authorize){location.assign(data.authorize);return;}
    if (data.session) {
      session=data.session;
      timeout=setTimeout(()=>{reset(); el("message").textContent="Oturum sona erdi.";},900000);
    }
    if(action==="schedule") el("announce").reset();
    if (data.state && session) paint(data.state);
    el("message").textContent=["set","schedule","cancel","welcome"].includes(action) ? "Değişiklik kaydedildi." : "";
  } catch (err) {
    el("message").textContent=err instanceof TypeError ? "Bağlantı kesildi. SSH tünelini kontrol et." : err.message;
  } finally {
    if (action==="logout") reset();
    busy=false;
  }
}
el("login").onsubmit=e=>{e.preventDefault();request("login");};
el("exit").onclick=()=>request("logout");
el("refresh").onclick=()=>request("status");
window.addEventListener("pagehide",reset);

const params=new URLSearchParams(location.search);
if(location.search){
  history.replaceState(null,"","/");
  if(params.get("code") && params.get("state")) request("oauth",{code:params.get("code")},params.get("state"));
  else el("message").textContent="Discord onayı alınamadı. /webpanel ile yeni kod al.";
}

let records = [], people = [];
// Sekme seçimini ilgili içerik bölümüyle eşleştir.
function show(id) {
  document.querySelectorAll(".page").forEach(page => page.hidden = page.id !== id);
  document.querySelectorAll("#tabs button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.page === id)));
}
document.querySelectorAll("#tabs button").forEach(b => b.onclick = () => show(b.dataset.page));
// Gezinme bağlantısını oluştur.
function link(text, url) {
  const a = item("a", text);
  a.href = url;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  return a;
}
// Hücreleri tek satırda birleştir.
function row(...nodes) {
  const line = item("div", "", "entry");
  line.append(...nodes);
  return line;
}
// Üye satırında kimlik, puan ve bakiyeyi gösterime hazırla.
function person([id,name,xp,coins],index,compact=false) {
  const profile=link(name,"https://discord.com/users/"+id);
  if (!compact) profile.append(item("small",id));
  const result=row(item("span",String(index+1).padStart(2,"0"),"place"), profile, item("b",number.format(xp)+" XP"));
  if (!compact) result.append(item("span",number.format(coins)+" BC","coin"));
  return result;
}
const lower = str => str.toLocaleLowerCase("tr-TR");
// Arama ve sıralamayı sunucudan gelen üye listesine uygula.
function filterMembers() {
  const q=lower(el("membersearch").value.trim()), key=Number(el("sort").value);
  const matches=people.filter(([id,name])=>lower(name+" "+id).includes(q)).sort((a,b)=>b[key]-a[key]);
  el("members").replaceChildren(...matches.map((m,i)=>person(m,i)));
  if (!matches.length) el("members").textContent="Eşleşen üye yok.";
}
// Kategori ve arama alanını birlikte değerlendir.
function filterLogs() {
  const q=lower(el("logsearch").value.trim()), type=el("logtype").value;
  const names=new Map(people.map(([id,name])=>[id,name]));
  const rows=records.filter(([,kind,id])=>(!type || kind===type) && lower(id+" "+(names.get(id)||"")).includes(q));
  el("logs").replaceChildren(...rows.map(([ts,kind,id,url])=>row(
    item("span",kind,"badge"),item("small",new Date(ts*1000).toLocaleString("tr-TR")),
    id?link(names.get(id)||id,"https://discord.com/users/"+id):item("span","—"),
    link("Kaydı aç ↗",url))));
  if (!rows.length) el("logs").textContent="Bu filtreyle gösterilecek kayıt yok.";
}
el("membersearch").oninput=el("sort").onchange=filterMembers;
el("logsearch").oninput=el("logtype").onchange=filterLogs;
// Panel ayrıntılarını gelen veriyle eşitle.
function details(s) {
  const h=s.health, e=s.economy;
  records=s.logs;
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
    cell.onfocus=cell.onclick=()=>{el("peak").textContent=cell.title;};
    return cell;
  }));
  el("peak").textContent=peak?"Zirve · "+hours.indexOf(peak)+".00 · "+number.format(peak)+" mesaj":"Henüz mesaj verisi yok.";
  el("traffic").replaceChildren(...(s.traffic||[]).map(([id,count])=>row(link("#"+(new Map(s.channels).get(id)||id),"https://discord.com/channels/"+s.guildId+"/"+id),item("b",number.format(count)+" mesaj"))));
  el("staff").replaceChildren(...(s.staff||[]).map(([id,n])=>row(link(id,"https://discord.com/users/"+id),item("b",number.format(n)+" kayıt"))));
  if(!el("staff").childElementCount) el("staff").textContent="Henüz kayıt yok.";
  if(s.samples?.length){
    const first=s.samples[0], last=s.samples.at(-1);
    const pings=s.samples.map(r=>r[1]).filter(Number.isFinite);
    el("health").append(item("small",s.samples.length+" saatlik ölçüm · Üye farkı "+(last[3]-first[3])+" · DB farkı "+number.format((last[2]-first[2])/1048576)+" MiB"+(pings.length?" · En yüksek "+Math.max(...pings)+" ms":"")));
  }
  const selected=el("logtype").value;
  const types=[...new Set(records.map(r=>r[1]))];
  el("logtype").replaceChildren(new Option("Tüm kayıtlar",""),...types.map(t=>new Option(t,t)));
  if(types.includes(selected)) el("logtype").value=selected;
  filterMembers();
  filterLogs();
}

// İşlemi göndermeden önce ayrıntıları onay için göster.
function review(title,detail,action,data){
  const d=el("confirm");
  d.returnValue="";
  el("question").textContent=title;
  el("detail").textContent=detail;
  d.onclose=()=>{if(d.returnValue==="ok" && session)request(action,data);};
  d.showModal();
}
// Duyuru ayarlarını ve yayın seçeneklerini güncelle.
function publishing(s){
  const channels=new Map(s.channels || []);
  el("target").replaceChildren(new Option("Kanal seç",""),...Array.from(channels,([id,name])=>new Option("#"+name,id)));
  el("template").value=s.welcome || "";
  el("greet").hidden=!s.welcome;
  el("template").oninput=()=>{el("sample").textContent=el("template").value.replaceAll("{üye}","@YeniÜye").replaceAll("{sunucu}",s.name);};
  el("template").oninput();
  el("body").oninput=()=>{el("preview").textContent=el("body").value || "Mesaj önizlemesi";};
  el("body").oninput();
  el("queue").replaceChildren(...(s.announcements||[]).map(([id,cid,due,text])=>{
    const cancel=item("button","İptal");
    cancel.onclick=()=>review("Duyuru iptal edilsin mi?",text,"cancel",{id});
    return row(item("small",new Date(due*1000).toLocaleString("tr-TR")),item("b","#"+(channels.get(cid)||cid)),item("span",text),cancel);
  }));
  if(!el("queue").childElementCount) el("queue").textContent="Planlanmış duyuru yok.";
}
el("announce").onsubmit=e=>{
  e.preventDefault();
  const due=new Date(el("due").value).getTime();
  if(!Number.isFinite(due) || due<=Date.now() || due>Date.now()+2592000000){
    el("preview").textContent="Önümüzdeki 30 gün içinde bir zaman seç.";return;
  }
  const body=el("body").value.trim();
  review("Duyuru planlansın mı?",el("target").selectedOptions[0].text+" · "+new Date(due).toLocaleString("tr-TR")+" · "+body,"schedule",{body,due:Math.floor(due/1000),channel:el("target").value});
};
el("greet").onsubmit=e=>{
  e.preventDefault();
  review("Karşılama değiştirilsin mi?",el("sample").textContent,"welcome",{body:el("template").value.trim()});
};
