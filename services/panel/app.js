"use strict";
const el = id => document.getElementById(id);
let session = "";
let activity=[];
let busy = false;
let timeout;
const number = new Intl.NumberFormat("tr-TR");
function item(tag, text, cls) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  node.textContent = text;
  return node;
}
function reset() {
  clearTimeout(timeout);
  session = "";
  activity=[]; el("xp").value="";
  el("code").value = "";
  el("dashboard").hidden = el("exit").hidden = true;
  el("sign").hidden = false;
  el("confirm").close();
  for (const id of ["guild","metrics","chart","modules","security","history","summary"]) el(id).replaceChildren();
}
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
  activity=s.activity;
  chart();
  el("xp").value=s.xp;
  const labels=Object.fromEntries(s.modules.map(m=>[m.key,m.title]));
  Object.assign(labels,{message_xp:"Mesaj XP",protect:"Koruma",emergency:"Acil durum"});
  el("history").replaceChildren(...s.history.map(([ts,actor,key,value])=>{
    const line=item("p",labels[key]+" · "+(key==="message_xp"?value:value?"Açık":"Kapalı"));
    line.append(item("small",new Date(ts*1000).toLocaleString("tr-TR")+" · "+actor));
    return line;
  }));
  if(!s.history.length) el("history").textContent="Henüz değişiklik yok.";
  el("security").replaceChildren(
    setting("protect","Sohbet koruması",s.protect,"Kurallara aykırı mesajları siler."),
    setting("emergency","Acil durum",s.emergency,"Moderatör işlemlerini ve yeni başvuruları durdurur.")
  );
  el("modules").replaceChildren(...s.modules.map(m => setting(m.key,m.title,m.on)));
}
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
    if (data.state && session) paint(data.state);
    el("message").textContent=action==="set" ? "Değişiklik kaydedildi." : "";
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
