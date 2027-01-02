// Yönetim ekranları: üyeler, başvurular, talepler, çekilişler, kanallar ve kurulum.
// Sunucu bu dosyayı app.js sonuna ekler. item, el, show ve settle oradan gelir.
const managePages=["watch","previews","designer","changelog","roster","applications","tickets","reports","draws","channels","setup","stats","look","access","staffHome","work","team","cases","records","calendar","banned"];
const rosterFilters=[["all","Tümü"],["online","Aktif"],["offline","Çevrimdışı"],["new","Yeni katılan"],["timeout","Kısıtlı"],["voice","Seste"],["guest","Kayıtsız"],["nocard","Kartı boş"],["staff","Yetkili"],["banned","Yasaklı"]];
let live=null,liveTimer=null,deskCache=null,setupData=null,setupId=null,wantedSetup=null;
let rosterKind="all",rosterWait=null,rosterRun=0,rosterPage=0,memberId=null,talkRow=null,talkMore=false,finderWait=null,finderRun=0,moving=false;

// İstekler birbirini beklemez. Hata metni çağıran ekranda gösterilir.
// Yönetim ekranlarının API isteklerini gönderir ve hata mesajlarını tek yerde hazırlar. Eski
// oturumdan geç gelen yanıt yeni oturumu kapatmaz.
// Çağıran: app.js #sessionRenew.onclick, app.js #expiryRenew.onclick, control, pulseLive ve 40 yer
// daha.
// Kullandığı: app.js reset, app.js send, paintLive.
async function call(action,data={}){
  const auth=session;
  let result;
  try{result=await send(action,data,auth);}
  catch{throw Error("Bağlantı kesildi. İnternetini kontrol edip yeniden dene.");}
  if([401,403].includes(result.status)){
    // Geç gelen eski yanıt, yeni açılan oturumu kapatmasın.
    if(session&&session===auth){
      reset();
      if(remote)location.replace("/?login=expired");
      else el("message").textContent="Oturum sona erdi. /webpanel ile yeni kod al.";
    }
    throw Error("Oturum sona erdi.");
  }
  const body=await result.json().catch(()=>({}));
  if(!result.ok)throw Error(body.problem||"İşlemin tamamlandığı doğrulanamadı. Tekrarlamadan önce sonucu kontrol et.");
  if(!session)throw Error("Oturum sona erdi.");
  if(body.live)paintLive(body.live);
  return body;
}
// Pencere açıkken sayfadaki bildirim arkada kalır. O durumda üst katman kullanılır.
// Kısa bildirimi gösterir. Pencere açıksa bildirimi onun üstünde açar.
// Çağıran: app.js #sessionRenew.onclick, app.js #expiryRenew.onclick, failed, ask ve 13 yer daha.
// Kullandığı: hush.
function say(text,seconds=4){
  text=text.replace(/\s*\n\s*/g," · ");
  clearTimeout(successTimer);
  const toast=el("toast"),above=Boolean(document.querySelector("dialog[open]"));
  hush();
  (above?toast:el("message")).textContent=text;
  if(above)toast.showPopover();
  successTimer=setTimeout(hush,seconds*1000);
}
// Sayfadaki ve pencere üstündeki bildirimi kapatır.
// Çağıran: say, resetManage.
function hush(){
  el("message").textContent="";
  el("toast").textContent="";
  if(el("toast").matches(":popover-open"))el("toast").hidePopover();
}
// İşlem hatasını yalnızca oturum hâlâ açıksa bildirir.
// Çağıran: app.js #sessionRenew.onclick, guard, #talkForm.onsubmit, newDraw ve 3 yer daha.
// Kullandığı: say.
const failed=err=>{if(session)say(err.message,7);};
// Arka planda çalışan işlemin hatasını ortak bildirime bağlar.
// Çağıran: paintLive, loadPage, loadRoster, #rosterQuery.oninput ve 19 yer daha.
// Kullandığı: failed.
const guard=promise=>promise.catch(failed);

// Küçük yapı taşları
// Zaman damgasını Türkiye saatine göre tarih ve saate çevirir.
// Çağıran: drawMember, drawApplications, drawReports, drawTickets ve 9 yer daha.
const when=ts=>ts?new Date(ts*1000).toLocaleString("tr-TR",{timeZone:"Europe/Istanbul",dateStyle:"medium",timeStyle:"short"}):"—";
// Geçen veya kalan süreyi kısa biçimde yazar.
// Çağıran: memberRow, drawMember, drawApplications, drawReports ve 6 yer daha.
function ago(ts){
  if(!ts)return "—";
  const gap=Math.round(Date.now()/1000-ts),size=Math.abs(gap);
  const [n,unit]=size<60?[0,""]:size<3600?[Math.floor(size/60),"dk"]:size<86400?[Math.floor(size/3600),"sa"]:size<86400*60?[Math.floor(size/86400),"gün"]:size<86400*700?[Math.floor(size/2592000),"ay"]:[Math.floor(size/31536000),"yıl"];
  if(!unit)return "şimdi";
  return n+" "+unit+(gap>0?" önce":" kaldı");
}
// Verilen işi yapan düğmeyi kurar. Form içinde yanlışlıkla gönderim yapmaması için türünü button
// yapar.
// Çağıran: memberLink, paintGuide, drawQuick, loadRoster ve 44 yer daha.
// Kullandığı: icons.js dress.
function press(text,act,cls=""){
  const button=item("button",text,cls);
  button.type="button";
  button.onclick=act;
  // Üye adı taşıyan düğmelerde addaki emoji korunur.
  return cls==="plainLink"?button:dress(button);
}
// Boş olmayan parçaları ortak kutuda toplar.
// Çağıran: control, memberRow, drawMember, drawApplications ve 43 yer daha.
function group(cls,...nodes){
  const box=item("div","",cls);
  box.append(...nodes.filter(Boolean));
  return box;
}
// Üye resmini kurar. Resim yoksa veya yüklenemezse adın ilk harfini gösterir.
// Çağıran: drawApplications, drawReports, drawTickets, showEntrants ve 9 yer daha.
function photo(url,name,size=""){
  // Resmin yerine kullanılacak harfi hazırlar.
  // Çağıran: photo.
  const letter=()=>{const x=item("span",Array.from(name||"?")[0].toLocaleUpperCase("tr-TR"),"face "+size);x.setAttribute("aria-hidden","true");return x;};
  if(!url)return letter();
  const image=document.createElement("img");
  image.className="face "+size;
  image.alt="";
  image.loading="lazy";
  image.referrerPolicy="no-referrer";
  // Açılmayan resmi harfle değiştirir.
  // Kullandığı: letter.
  image.onerror=()=>image.replaceWith(letter());
  image.src=url;
  return image;
}
// Durum bilgisini küçük renkli etikete çevirir.
// Çağıran: memberRow, drawMember, drawApplications, drawReports ve 6 yer daha.
// Kullandığı: icons.js dress.
const tag=(text,tone="")=>dress(item("span",text,"pill "+tone));
// Üyenin adını ayrıntı kartını açan bağlantıya çevirir.
// Çağıran: app.js details, drawMember, drawApplications, drawReports ve 1 yer daha.
// Kullandığı: press, openMember.
function memberLink(id,name){
  const known=people.find(p=>p[0]===id);
  return press(name||known?.[1]||id,()=>openMember(id),"plainLink");
}
// Boş listede gösterilecek açıklamayı kurar.
// Çağıran: control, loadRoster, openMember, loadMember ve 27 yer daha.
const empty=text=>item("p",text,"emptyNote");

// Form alanları. Sunucudaki Field tanımından çizilir.
// Sunucudaki alan tanımından uygun form öğesini ve değer okuyucuyu kurar. Kurulum ve ortak soru
// penceresi bunu kullanır.
// Çağıran: controls, live.js openMock, staff.js drawAccess.
// Kullandığı: call, group, empty, memberRow.
function control(def,value,lists={}){
  const label=item("label","","field"),caption=item("span",def.label);
  if(value===undefined||value===null)value=def.default??(def.kind==="bool"?false:def.kind==="chats"?[]:"");
  let input,read,found;
  // Seçim listesi kurar. Silinmiş rol veya kanalı ilk seçeneğe çevirmek yerine kullanıcıyı uyarır.
  // Çağıran: control.
  const pick=(rows,blank)=>{
    input=document.createElement("select");
    if(blank)input.append(new Option(blank,""));
    input.append(...rows.map(([id,name])=>new Option(name,id)));
    // Silinmiş seçim sessizce ilk seçeneğe dönmesin.
    if(value&&!rows.some(([id])=>id===value))input.append(new Option("⚠️ Artık yok · yeniden seç",value));
    input.value=value||(blank?"":rows[0]?.[0]??"");
    // Listeden seçilen değeri okur.
    read=()=>input.value;
  };
  if(def.kind==="bool"){
    label.classList.add("check");
    input=document.createElement("input");
    input.type="checkbox";
    input.checked=value;
    // Onay kutusunun açık olup olmadığını okur.
    read=()=>input.checked;
  }else if(def.kind==="int"){
    label.classList.add("short");
    input=document.createElement("input");
    input.type="number";
    input.inputMode="numeric";
    input.min=def.low;input.max=def.high;input.step=1;
    input.value=value;
    // Sayı alanını okur ve boş değeri null bırakır.
    read=()=>input.value===""?null:Number(input.value);
  }else if(def.kind==="area"){
    input=document.createElement("textarea");
    input.rows=def.high>300?5:3;
    input.maxLength=def.high;
    input.value=value;
    // Uzun metni okur.
    read=()=>input.value;
  }else if(def.kind==="chats"){
    input=item("div","","checkList");
    input.append(...(lists.chat||[]).map(([id,name])=>{
      const line=item("label","","check"),box=document.createElement("input");
      box.type="checkbox";box.value=id;box.checked=value.includes(id);
      line.append(box,item("span",name));
      return line;
    }));
    // İşaretlenen kanalların kimliklerini toplar.
    read=()=>[...input.querySelectorAll("input:checked")].map(box=>box.value);
  }else if(def.kind==="choice")pick(def.options||[],"");
  else if(def.kind==="text"){
    input=document.createElement("input");
    input.type="text";
    input.maxLength=def.high;
    input.value=value;
    // Kısa metni okur.
    read=()=>input.value;
  }else if(def.kind==="moment"){
    input=document.createElement("input");
    input.type="datetime-local";
    input.value=value;
    // Tarih ve saati Türkiye saatiyle yazılmış metin olarak okur.
    read=()=>input.value;
  }else if(def.kind==="member"){
    let chosen="",wait=null,run=0;
    input=document.createElement("input");
    input.type="search";
    input.maxLength=64;
    input.placeholder="Ad veya kimlik yaz";
    input.autocomplete="off";
    found=item("div","","pickList");
    // Üyeyi yazma durunca arar ve son aramanın sonuçlarını gösterir.
    // Kullandığı: call, empty, memberRow.
    input.oninput=()=>{
      chosen="";
      clearTimeout(wait);
      const turn=++run,q=input.value.trim();
      found.replaceChildren();
      if(!q)return;
      wait=setTimeout(async()=>{
        try{
          const {members}=await call("members",{q,filter:"all",quiet:true});
          if(turn!==run)return;
          found.replaceChildren(...members.rows.slice(0,5).map(m=>memberRow(m,()=>{chosen=m.id;input.value=m.name;found.replaceChildren();})));
          if(!members.rows.length)found.replaceChildren(empty("Eşleşen üye yok."));
        }catch(err){if(turn===run)found.replaceChildren(empty(err.message));}
      },200);
    };
    // Seçilen üyenin kimliğini, seçim yapılmadıysa yazılan metni verir.
    read=()=>chosen||input.value.trim();
  }else pick(lists[def.kind]||[],def.required?"Seç":"Seçilmedi");
  if(def.required&&"required" in input)input.required=true;
  if(def.kind==="chats"){
    const box=item("fieldset","","field");
    box.append(item("legend",def.label),input);
    return {node:box,read};
  }
  if(def.kind==="bool"){
    caption.append(...(def.hint?[item("small",def.hint)]:[]));
    label.append(input,caption);
  }else{
    label.append(caption,input);
    if(def.hint)label.append(item("small",def.hint));
  }
  // Hazır değerler yazı alanını doldurur, kişi isterse üstünde değişiklik yapar.
  if(def.picks?.length)found=group("chips picks",...def.picks.map(([text,ready])=>press(text,()=>{input.value=ready;input.focus();})));
  if(!found)return {node:label,read};
  // Sonuç düğmeleri etiketin içinde kalırsa dokunuş yazı alanına gider.
  return {node:group("",label,found),read};
}
// Birden çok alanı kurar ve değerlerini birlikte okunur hâle getirir.
// Çağıran: ask, drawSetupGroup.
// Kullandığı: control.
function controls(defs,values={},lists={}){
  const parts=defs.map(def=>[def.key,control(def,values[def.key],lists)]);
  // Bütün alanların değerini adlarına göre tek nesnede toplar.
  return {nodes:parts.map(([,part])=>part.node),read:()=>Object.fromEntries(parts.map(([key,part])=>[key,part.read()]))};
}
// Hazır sebepleri, yazı alanını dolduran düğme satırlarına çevirir.
// Çağıran: drawReports, drawMember.
const picksOf=(texts=[])=>texts.map(text=>[text,text]);
let askRun=0;
// Onay penceresi. İşlem başarısız olursa yazılanlar korunur ve hata pencerede görünür.
// Form, onay ve önizlemeyi birleştiren ortak pencereyi açar. Yönetim işlemlerinin çoğu buradan onay
// alır.
// Çağıran: toggleEmergency, simple, drawMember, moveMember ve 17 yer daha.
// Kullandığı: say, controls, live.js askPreview.
function ask({title,text="",fields=[],values={},lists={},ok="Onayla",danger=false,preview=null},run){
  const dialog=el("ask"),form=el("askForm"),button=el("askOk");
  const inputs=controls(fields,values,lists),turn=++askRun;
  // Vazgeçilen işlem geç biterse sonradan açılan pencereye dokunmaz.
  // Çağıran: ask.
  const current=()=>turn===askRun&&dialog.open;
  el("askTitle").textContent=title;
  el("askText").textContent=text;
  el("askError").textContent="";
  el("askFields").replaceChildren(...inputs.nodes);
  button.textContent=ok;
  button.className=danger?"danger":"primary";
  button.disabled=false;
  // İşlemi bir kez başlatır. Hata olursa pencereyi kapatmaz, yazılanları korur.
  // Kullandığı: say.
  form.onsubmit=async e=>{
    e.preventDefault();
    if(button.disabled)return;
    button.disabled=true;
    el("askError").textContent="";
    try{
      const note=await run(inputs.read());
      if(current())dialog.close();
      if(note)say(note);
    }catch(err){if(current())el("askError").textContent=err.message;else failed(err);}
    finally{if(turn===askRun)button.disabled=false;}
  };
  dialog.showModal();
  askPreview(preview,inputs.read);
}
// Kapatma düğmesini ilgili pencereye bağlar.
for(const [id,box] of [["askCancel","ask"],["sheetClose","sheet"],["talkClose","talk"],["finderClose","finder"]])el(id).onclick=()=>el(box).close();
// Pencerenin dışına dokunmak kapatır. Form penceresi yazılanlar silinmesin diye açık kalır.
for(const id of ["sheet","talk","finder"])el(id).addEventListener("click",e=>{if(e.target===el(id))el(id).close();});
// Üye penceresi kapanınca seçili üyeyi unutur.
el("sheet").onclose=()=>{memberId=null;};
// Görüşme kapanınca seçili talebi unutur ve arka planda yenilenmesini durdurur.
el("talk").onclose=()=>{talkRow=null;talkMore=false;};

// Canlı sayılar
// Canlı bekleyen iş sayılarını menüye ve başlığa yazar. Açık listenin sayısı değiştiyse listeyi de
// yeniler.
// Çağıran: call, staff.js paintStaff.
// Kullandığı: guard, paintGuide, loadDesk, home.js paintNow, home.js paintNotices, live.js
// paintStrip ve 1 yer daha.
function paintLive(next){
  const before=live;
  live=next;
  for(const node of document.querySelectorAll("[data-count]")){
    const n=next[node.dataset.count]||0;
    node.textContent=n>99?"99+":String(n);
    node.hidden=!n;
  }
  for(const fold of document.querySelectorAll("#tabs details")){
    const sum=[...fold.querySelectorAll("[data-count=pending],[data-count=tickets],[data-count=reports],[data-count=appeals]")].reduce((n,node)=>n+(next[node.dataset.count]||0),0),badge=fold.querySelector("[data-sum]");
    badge.textContent=sum>99?"99+":String(sum);
    badge.hidden=!sum;
  }
  if(staff)return paintStaffLive(next,before);
  paintStrip(next);
  paintGuide(next.setup);
  paintNow(next.attention);
  paintNotices(next.notices);
  const waiting=next.pending+next.waiting+next.reports+next.appeals;
  document.title=(waiting?"("+waiting+") ":"")+"Hasan Basri · Yönetim";
  el("emergencyNote").hidden=!next.emergency;
  for(const key of ["members","pending","tickets","draws"]){
    const node=el("metrics").querySelector('[data-tile="'+key+'"] b');
    if(node&&next[key]!=null)node.textContent=number.format(next[key]);
  }
  if(!before)return;
  const moved=next.workMark!==before.workMark,changed={applications:"pending",tickets:"tickets",reports:"reports",draws:"draws"};
  for(const [page,key] of Object.entries(changed))if(!el(page).hidden&&(next[key]!==before[key]||moved&&page!=="draws"))guard(loadDesk(page,true));
  if(!el("cases").hidden&&(moved||next.appeals!==before.appeals))guard(loadCases());
  if(!el("work").hidden&&moved)guard(loadWork(true));
  if(!el("team").hidden&&moved)guard(loadTeam(true));
}
// Kurulum listesi. Bütün adımlar bitince veya kurucu gizleyince görünmez.
// Kurulum rehberi tercihinin sunucuya özel saklama anahtarını verir.
// Çağıran: guideHidden, #guideHide.onclick.
const guideKey=()=>"hb:kurulum:"+el("dock").dataset.guild;
let guideClosed=null;
// Rehberin bu sunucuda gizlenip gizlenmediğini okur.
// Çağıran: paintGuide.
// Kullandığı: guideKey.
function guideHidden(){if(guideClosed===guideKey())return true;try{return localStorage.getItem(guideKey())==="1";}catch{return false;}}
// Kurulum adımlarını tamamlanma oranı ve ayar düğmeleriyle çizer.
// Çağıran: paintLive.
// Kullandığı: app.js show, icons.js mark, press, guideHidden, openSetup.
function paintGuide(steps){
  const done=steps.filter(s=>s[4]).length,text=JSON.stringify(steps);
  el("setupGuide").hidden=done===steps.length||guideHidden();
  // Odak kaybolmasın diye liste yalnızca değişince yeniden çizilir.
  if(el("guideRows").dataset.state===text)return;
  el("guideRows").dataset.state=text;
  el("guideTitle").textContent="Kurulum %"+Math.round(100*done/steps.length)+" tamam";
  el("guideMeter").max=steps.length;el("guideMeter").value=done;
  el("guideRows").replaceChildren(...steps.map(([icon,title,hint,target,ready])=>{
    const row=item("div","",ready?"guideRow ready":"guideRow"),body=item("div","");
    const sign=mark(ready?"✅":icon);
    body.append(item("strong",title),item("small",ready?"Tamamlandı":hint));
    row.append(sign,body);
    if(!ready){
      const go=press("Ayarla",()=>target==="publish"?show("publish"):openSetup(target));
      go.setAttribute("aria-label",title+" adımını ayarla");
      row.append(go);
    }
    return row;
  }));
}
// Kurulum rehberini gizler ve tercihi saklar.
// Kullandığı: say, guideKey.
el("guideHide").onclick=()=>{
  guideClosed=guideKey();
  try{localStorage.setItem(guideKey(),"1");}catch{/* Depolama kapalıysa yalnızca bu oturumda gizlenir. */}
  el("setupGuide").hidden=true;
  say("Kurulum listesi gizlendi. Discord’da /yardım ile yeniden görebilirsin.",6);
};
// Canlı sayıları ve açık görüşmeyi yeniler. Gizli sekmede istek göndermez.
// Çağıran: sayfa açılışı, manageReady, toggleEmergency, staff.js paintStaff.
// Kullandığı: call, loadTalk.
async function pulseLive(){
  if(!session||document.hidden)return;
  try{
    await call("live");
    if(talkRow)await loadTalk(true);
  }catch{/* Bağlantı gelince bir sonraki turda yenilenir. */}
}
document.addEventListener("visibilitychange",()=>{if(!document.hidden)pulseLive();});
// Kurucu panelinin menüsünü, canlı yenilemesini ve bildirim dinleyicisini başlatır.
// Çağıran: app.js paint.
// Kullandığı: app.js show, pulseLive, drawQuick, home.js drawPins, home.js listen.
function manageReady(s){
  el("dock").hidden=el("finderOpen").hidden=el("quickBox").hidden=el("bell").hidden=false;
  document.body.classList.add("managed");
  el("dock").dataset.guild=s.guildId;
  drawQuick();
  drawPins();
  if(liveTimer)return;
  liveTimer=setInterval(pulseLive,15000);
  listen();
  const hash=location.hash.slice(1),page=movedPages[hash]||hash;
  history.replaceState({page:"overview"},"",location.pathname+location.search);
  if(page!=="overview"&&document.querySelector('#tabs button[data-page="'+CSS.escape(page)+'"]:not([hidden])'))show(page);
}
// Oturum kapanınca bütün yönetim sayfalarını, pencereleri ve zamanlayıcıları sıfırlar.
// Çağıran: app.js reset.
// Kullandığı: hush, stats.js resetStats, home.js resetHome, live.js resetLive, look.js resetLook,
// design.js resetDesign ve 1 yer daha.
function resetManage(){
  resetStats();
  resetLive();
  resetLook();
  resetHome();
  resetDesign();
  resetStaff();
  resetArchive();
  resetWork();
  resetForms();
  clearInterval(liveTimer);clearTimeout(rosterWait);clearTimeout(finderWait);
  live=liveTimer=deskCache=setupData=setupId=wantedSetup=memberId=talkRow=null;
  rosterRun++;finderRun++;rosterKind="all";
  document.title="Hasan Basri · Yönetim";
  document.body.classList.remove("managed");
  for(const id of ["ask","sheet","talk","finder"])el(id).close();
  el("askForm").onsubmit=el("talkForm").onsubmit=null;
  el("rosterQuery").value=el("finderQuery").value=el("channelQuery").value=el("talkBody").value="";
  for(const id of ["askTitle","askText","askError","askFields","sheetBody","talkTitle","talkMeta","talkActions","talkLines","finderRows","quickActions","rosterFilters","rosterInfo","rosterRows","presetRows","talkPreset","replyStats","appWaiting","appRecent","ticketRows","ticketPast","drawRows","drawPast","talkingRows","channelRows","eventRows","setupGrid","setupHead","setupForm","setupExtra","guideRows"])el(id).replaceChildren();
  delete el("guideRows").dataset.state;
  for(const node of document.querySelectorAll("[data-count]"))node.hidden=true;
  hush();
  delete el("dock").dataset.guild;
  for(const id of ["dock","finderOpen","quickBox","emergencyNote","setupGroup","setupGuide"])el(id).hidden=true;
}

// Gezinme. Telefonun geri tuşu önce açık pencereyi, sonra önceki sayfayı kapatır.
// Sayfa değişimini alt menüye ve tarayıcı geçmişine işler, ardından gereken veriyi yükler.
// Çağıran: app.js show.
// Kullandığı: loadPage.
function openManage(id,key){
  for(const button of document.querySelectorAll("#dock button[data-dock]"))button.setAttribute("aria-current",button.dataset.dock===id?"page":"false");
  if(!session)return;
  setupId=id==="setup"?wantedSetup:null;
  wantedSetup=null;
  // Açık sayfaya yeniden basmak geri tuşunu boşa düşürmesin.
  const past=history.state,same=past?.page===id&&(past.key||null)===(key||null)&&(past.setup||null)===setupId;
  if(!moving)history[same?"replaceState":"pushState"]({page:id,key,setup:setupId},"","#"+id);
  if(id!=="setup")baselines.delete("setupForm");
  if(managePages.includes(id))loadPage(id);
}
window.addEventListener("popstate",e=>{
  if(!session)return;
  const open=document.querySelector("dialog[open]"),state=e.state||{page:"overview"};
  if(open||dirtyForm()){
    history.pushState(currentPage(),"","#"+currentPage().page);
    if(open)open.close();else held();
    return;
  }
  moving=true;
  wantedSetup=state.setup||null;
  try{show(state.page,state.key||null);}finally{moving=false;}
});
// Açık sayfanın geri tuşuyla dönülebilecek bilgilerini verir.
// Çağıran: sayfa açılışı, home.js drawPins.
function currentPage(){
  const page=[...document.querySelectorAll(".page")].find(p=>!p.hidden)?.id||"overview";
  return {page,key:page==="plugin"?plugin:null,setup:setupId};
}
// Sayfa adını onu yükleyen işleve bağlar.
// Çağıran: openManage, reloadManage.
// Kullandığı: guard, loadRoster, loadDesk, loadSetup, stats.js loadStats, home.js loadHistory ve 8
// yer daha.
function loadPage(id,quiet=false){
  if(id==="setup"&&setupData)drawSetup();
  return loadParts(id,quiet).catch(err=>{
    if(session&&!quiet&&!el(id).hidden)loadFailed(err.message,()=>held()||reloadManage());
  });
}
// Sayfanın verisini isteyen işlevi çalıştırır.
// Çağıran: loadPage.
// Kullandığı: loadRoster, loadSetup, loadDesk, live.js startWatch, live.js loadGallery ve 8 yer daha.
function loadParts(id,quiet){
  if(id==="watch")return startWatch();
  if(id==="previews")return loadGallery();
  if(id==="roster")return loadRoster();
  if(id==="setup")return loadSetup(true);
  if(id==="stats")return loadStats();
  if(id==="look")return loadLook();
  if(id==="designer")return loadDesigner();
  if(id==="changelog")return loadHistory();
  if(id==="access")return loadAccess();
  if(id==="staffHome")return loadStaffHome();
  if(id==="work")return loadWork();
  if(id==="team")return loadTeam();
  if(id==="cases")return loadCases();
  if(id==="records")return loadLogs();
  if(id==="calendar")return loadCalendar();
  if(id==="banned")return loadBanned();
  return loadDesk(id,quiet);
}
// Açık yönetim sayfasını kayıtlı veriyle yeniler ve yenileme düğmesine bunu yaptığını bildirir.
// Çağıran: app.js #refresh.onclick.
// Kullandığı: loadPage.
function reloadManage(){
  const page=managePages.find(id=>!el(id).hidden);
  if(!page)return false;
  if(page==="setup")baselines.delete("setupForm");
  if(page==="look")baselines.delete("lookForm");
  if(page==="designer")baselines.delete("designForm");
  loadPage(page);
  return true;
}
// Alt menüdeki düğmeyi kendi sayfasına bağlar.
// Kullandığı: app.js show.
for(const button of document.querySelectorAll("#dock button[data-dock]"))button.onclick=()=>show(button.dataset.dock);
// Alt menüden yan menüyü açar veya kapatır.
// Kullandığı: app.js menuOpen.
el("dockMenu").onclick=()=>menuOpen(el("shade").hidden);
// Hızlı aramayı açar.
// Kullandığı: openFinder.
el("finderOpen").onclick=()=>openFinder();

// Hızlı işlemler
const quickList=[
  ["🔎","Üye bul","ban, sustur, uyar, rol",()=>openFinder()],
  ["📣","Mesaj gönder","duyuru yaz",()=>composer("send")],
  ["🎉","Çekiliş aç","ödül",()=>newDraw()],
  ["📊","Oylama aç","anket",()=>composer("poll")],
  ["📅","Etkinlik duyur","takvim",()=>composer("event")],
  ["🔒","Kanal kilitle","aç, yavaş mod, temizle",()=>show("channels")],
  ["🎨","Mesaj tasarla","embed, kart, şablon, düğme",()=>show("designer")],
  ["🚨","Acil durum","moderatörleri durdur",()=>toggleEmergency()]
];
// Yetkilinin aramada gördüğü işlemler. İlk satır kurucu listesindeki gibi aramanın kendisidir.
const staffQuick=[
  ["🔎","Üye bul","sustur, uyar, sicil",()=>openFinder()],
  ["📋","İş kuyruğu","bekleyen, geciken, sahipsiz",()=>show("work")],
  ["🤝","İşlerimi devret","vardiya, nöbet",()=>guard(handOver())],
  ["✏️","Not bırak","ekip, devir",()=>guard(leaveNote())],
  ["📅","İzin gir","tatil, dönüş",()=>guard(editLeave())]
];
// Sık yapılan işlemlerin düğmelerini çizer.
// Çağıran: manageReady.
// Kullandığı: icons.js mark, press.
function drawQuick(){
  el("quickActions").replaceChildren(...quickList.map(([icon,title,,act])=>{
    const button=press("",act,"quick");
    button.append(mark(icon),item("strong",title));
    return button;
  }));
}
// Acil durumu etkisini anlatan onaydan sonra değiştirir.
// Çağıran: sayfa açılışı.
// Kullandığı: app.js paint, call, ask, pulseLive.
function toggleEmergency(){
  const on=Boolean(live?.emergency);
  ask({title:on?"Acil durum kapatılsın mı?":"Acil durum açılsın mı?",text:on?"Moderatör işlemleri ve başvurular yeniden açılır.":"Moderatör komutları, yeni başvurular ve talepler sen kapatana kadar durur.",ok:on?"Kapat":"Aç",danger:!on},async()=>{
    const data=await call("set",{key:"emergency",value:!on});
    paint(data.state);
    await pulseLive();
    return on?"Acil durum kapandı.":"Acil durum açıldı.";
  });
}
el("emergencyOff").onclick=toggleEmergency;

// Üyeler
// Üyeleri arama, rol, sıralama ve süzgece göre yükler. more verilirse sonraki sayfayı ekler. Geç
// gelen eski sonucu göstermez.
// Çağıran: loadPage, #rosterQuery.oninput, #rosterMore.onclick, memberAct ve 1 yer daha.
// Kullandığı: call, guard, press, empty, memberRow.
async function loadRoster(more=false){
  const run=++rosterRun,page=more?rosterPage+1:0;
  el("rosterGrant").hidden=!can("member","roleAdd");
  el("rosterFilters").replaceChildren(...rosterFilters.filter(([key])=>!staff||!["banned","nocard"].includes(key)).map(([key,title])=>{
    const button=press(title,()=>{rosterKind=key;guard(loadRoster());});
    button.setAttribute("aria-pressed",String(rosterKind===key));
    return button;
  }));
  let members;
  try{({members}=await call("members",{q:el("rosterQuery").value.trim().slice(0,64),filter:rosterKind,sort:el("rosterSort").value,role:el("rosterRole").value||null,page}));}
  catch(err){
    // Önceki filtrenin üyeleri yeni filtrenin sonucu gibi görünmesin.
    if(run===rosterRun&&session){el("rosterInfo").textContent="";el("rosterMore").hidden=true;el("rosterRows").replaceChildren(empty(err.message));}
    return;
  }
  if(run!==rosterRun)return;
  rosterPage=page;
  const role=el("rosterRole").value;
  if(members.roles)el("rosterRole").replaceChildren(new Option("Tüm roller",""),...members.roles.map(([id,name])=>new Option("@"+name,id)));
  el("rosterRole").value=role;
  el("rosterRole").disabled=el("rosterSort").disabled=rosterKind==="banned";
  if(!more)el("rosterRows").replaceChildren();
  el("rosterRows").append(...members.rows.map(m=>memberRow(m)));
  const shown=el("rosterRows").childElementCount;
  el("rosterInfo").textContent=number.format(members.total)+" kişi"+(members.total>shown?" · ilk "+number.format(shown)+" kişi gösteriliyor":"");
  el("rosterMore").hidden=shown>=members.total||!members.rows.length;
  if(!shown)el("rosterRows").replaceChildren(empty(rosterKind==="banned"?"Yasaklı hesap yok.":"Eşleşen üye yok."));
}
// Üyeyi resmi, durumu ve etiketleriyle satıra çizer. Tıklama işi başka ekranlarca değiştirilebilir.
// Çağıran: control, loadRoster, drawFinder, staff.js loadBanned.
// Kullandığı: ago, press, group, tag, openMember, live.js face.
function memberRow(m,open=()=>openMember(m.id)){
  const button=press("",open,"memberRow");
  const body=group("grow",item("strong",m.name),item("small","@"+m.username+(m.joined?" · "+ago(m.joined)+" katıldı":"")+(m.banned?" · "+m.banned:"")));
  button.append(face(m),body,...[m.bot&&tag("Bot"),m.timeout&&tag("🔇 "+ago(m.timeout),"warn"),m.voice&&tag("🔊 "+m.voice,"good"),m.banned&&tag("Yasaklı","bad")].filter(Boolean));
  return button;
}
// Üye aramasını yazma durunca başlatır.
// Kullandığı: guard, loadRoster.
el("rosterQuery").oninput=()=>{clearTimeout(rosterWait);rosterWait=setTimeout(()=>guard(loadRoster()),250);};
for(const id of ["rosterRole","rosterSort"])el(id).onchange=()=>guard(loadRoster());
// Listenin sonraki sayfasını ekler.
// Kullandığı: guard, loadRoster.
el("rosterMore").onclick=()=>guard(loadRoster(true));
// Üyeyi ve rolü listeden seçtirip rolü verir veya alır. Rolün uygunluğunu sunucu denetler.
// Kullandığı: ask, memberAct.
el("rosterGrant").onclick=()=>{
  const roles=[...el("rosterRole").options].slice(1).map(o=>[o.value,o.text]);
  ask({title:"Rol ver veya al",text:"Yalnızca Üye rolünün altındaki, ek izni olmayan roller kabul edilir.",fields:[{key:"member",label:"Üye",kind:"member",required:true},{key:"role",label:"Rol",kind:"role",required:true},{key:"mode",label:"İşlem",kind:"choice",options:[["roleAdd","Rolü ver"],["roleRemove","Rolü al"]]}],values:{role:el("rosterRole").value},lists:{role:roles},ok:"Uygula"},({mode,...data})=>memberAct(mode,data));
};

// Üye kartı
// Üye penceresini açar ve bilgisini yükler. Geçersiz kimliği yok sayar.
// Çağıran: app.js person, app.js filterLogs, memberLink, memberRow ve 9 yer daha.
// Kullandığı: empty, loadMember.
async function openMember(id){
  if(!/^\d{1,19}$/.test(id))return;
  memberId=id;
  el("sheetBody").replaceChildren(empty("Üye bilgileri yükleniyor…"));
  if(!el("sheet").open)el("sheet").showModal();
  await loadMember();
}
// Üye kartını yeniler. Bu sırada başka üye açıldıysa eski sonucu göstermez.
// Çağıran: openMember, memberAct.
// Kullandığı: call, empty, drawMember.
async function loadMember(){
  const id=memberId;
  try{
    const {member}=await call("member",{id});
    if(memberId===id)drawMember(member);
  }catch(err){
    if(memberId===id)el("sheetBody").replaceChildren(empty(err.message));
  }
}
// İşlemden sonra kartı ve arkasındaki listeyi güncelle.
// Üye işlemini sunucuya yollar, sonra kartı ve açık üye listelerini yeniler.
// Çağıran: simple, drawMember, moveMember, #rosterGrant.onclick, archive.js caseActs.
// Kullandığı: call, guard, loadRoster, loadMember, staff.js loadBanned, archive.js loadCases.
async function memberAct(op,extra={}){
  const {note}=await call("memberAct",{op,member:memberId,...extra});
  if(memberId)await loadMember();
  if(!el("roster").hidden)guard(loadRoster());
  if(!el("banned").hidden)guard(loadBanned());
  if(!el("cases").hidden)guard(loadCases());
  return note;
}
const reasonField={key:"reason",label:"Sebep",kind:"text",low:1,high:180,required:true};
// XP, coin ve davet miktarı için sınırlı sayı alanı tanımlar.
// Çağıran: drawMember.
const amountField=(label,hint,low=-10000000)=>({key:"amount",label,kind:"int",low,high:10000000,required:true,hint});
// Üye kartındaki bilgileri ayrıntı satırlarına çevirir. Bot hesabında ve ayrılan üyede kart yoktur.
// Çağıran: drawMember.
function cardFacts(m){
  const c=m.record?.values;
  return c?[["Yaş",c.age?String(c.age):"Belirtilmedi"],["Cinsiyet",c.gender||"Belirtilmedi"],["Doğum günü",c.birthday||"Belirtilmedi"],["Oyunlar",c.games.join(", ")||"Belirtilmedi"]]:[];
}
// Üyenin bilgilerini, rollerini, sicilini ve yetkiye göre açılan işlemlerini çizer.
// Çağıran: loadMember.
// Kullandığı: app.js can, app.js link, icons.js mark, guard, when, ago ve 11 yer daha.
function drawMember(m){
  // Yalnızca sebep isteyen üye işleminin penceresini hazırlar.
  // Çağıran: drawMember.
  // Kullandığı: ask, memberAct.
  const simple=(title,ok,op,danger,text="")=>()=>ask({title:m.name+" "+title,text,fields:[reasonFor(op)],ok,danger,preview:op==="warn"&&{kind:"warn"}},v=>memberAct(op,v));
  const acts=[];
  // Sebep alanına bu işlemde sık yazılan sebepleri ekler.
  // Çağıran: drawMember.
  // Kullandığı: picksOf.
  const reasonFor=op=>({...reasonField,picks:picksOf(m.reasons[op])});
  // İşlemi, kullanıcının buna yetkisi varsa düğme listesine ekler.
  // Çağıran: drawMember.
  // Kullandığı: app.js can.
  const add=(op,...entry)=>{if(can("member",op))acts.push(entry);};
  if(m.present&&m.manageable){
    if(!m.registered)add("approve","✅","Onayla",()=>ask({title:m.name+" onaylansın mı?",text:"Üye rolü verilir. Kayıt sistemi açıksa Kayıtsız rolü kaldırılır.",ok:"Onayla"},()=>memberAct("approve")));
    add("warn","⚠️","Uyar",simple("uyarılsın mı?","Uyar","warn",false,(m.warnings?"Şu anda "+m.warnings+" geçerli uyarısı var. ":"")+"Uyarı siciline işlenir ve özel mesajla bildirilir. Uyarı kademeleri uygulanır."));
    if(can("member",m.timeout?"untimeout":"timeout"))acts.push(m.timeout?["🔊","Kısıtlamayı kaldır",simple("yeniden konuşabilsin mi?","Kaldır","untimeout",false)]:["🔇","Sustur",()=>ask({title:m.name+" susturulsun mu?",fields:[{key:"minutes",label:"Süre",kind:"choice",options:[["5","5 dakika"],["15","15 dakika"],["60","1 saat"],["360","6 saat"],["1440","1 gün"],["4320","3 gün"],["10080","7 gün"]].filter(([n])=>!staff||Number(n)<=staff.maxMinutes)},reasonFor("timeout"),...(staff?[]:[{key:"quarantine",label:"Karantina rolünü ekle",kind:"bool",hint:"Sunucuda izinleri boş bir Karantina rolü olmalı."}])],values:{minutes:"60"},ok:"Sustur",danger:true},v=>memberAct("timeout",{...v,minutes:Number(v.minutes)}))]);
    add("kick","🚪","At",simple("sunucudan çıkarılsın mı?","Çıkar","kick",true,"Yeni bir davetle geri dönebilir."));
    add("ban","🔨","Yasakla",()=>ask({title:m.name+" yasaklansın mı?",text:"Yasağı buradan kaldırabilirsin.",fields:[reasonFor("ban"),{key:"erase",label:"Mesajları",kind:"choice",options:[["0","Kalsın"],["3600","Son 1 saati sil"],["86400","Son 1 günü sil"],["604800","Son 7 günü sil"]],hint:"Bütün kanallardan silinir ve geri alınamaz."}],values:{erase:"0"},ok:"Yasakla",danger:true},v=>memberAct("ban",{...v,erase:Number(v.erase)})));
    add("note","📝","Not ekle",simple("için not ekle","Kaydet","note",false,"Notu yalnızca yetkililer görür."));
    add("nick","✏️","Takma ad",()=>ask({title:"Takma adı değiştir",fields:[{key:"name",label:"Takma ad",kind:"text",low:1,high:32,hint:"Boş bırakırsan takma ad kaldırılır."}],values:{name:m.nick},ok:"Kaydet"},v=>memberAct("nick",v)));
    if(m.voice&&can("member","move"))acts.push(["🎧","Odaya taşı",()=>guard(moveMember(m))],["📴","Sesten çıkar",()=>ask({title:m.name+" ses kanalından çıkarılsın mı?",ok:"Çıkar"},()=>memberAct("disconnect"))]);
  }
  // Üye kartı, XP, coin, davet ve özel mesaj yalnızca kurucuda.
  if(m.present&&!m.bot&&!staff){
    acts.unshift(["🪪","Kartı düzenle",()=>editCard(m)]);
    if(!m.owner)acts.push(["💌","Özel mesaj",()=>ask({title:m.name+" adlı üyeye yaz",text:"Mesaj bot hesabından gider.",fields:[{key:"body",label:"Mesaj",kind:"area",low:1,high:1500,required:true}],ok:"Gönder",preview:{kind:"dm"}},v=>memberAct("dm",v))]);
    acts.push(["🪙","Basri Coin",()=>ask({title:"Cüzdanı düzenle",text:"Cüzdanda "+number.format(m.wallet)+" BC var.",fields:[amountField("Tutar","Eklemek için 500, düşmek için -500 yaz."),{...reasonField,high:100}],ok:"Uygula"},v=>memberAct("coins",v))]);
    acts.push(["⭐","XP",()=>ask({title:"XP düzenle",text:"Toplam "+number.format(m.xp)+" XP · Seviye "+m.level,fields:[amountField("Miktar","Eklemek için 100, düşmek için -100 yaz.")],ok:"Uygula"},v=>memberAct("xp",v))]);
    acts.push(["🔗","Davet bonusu",()=>ask({title:"Davet bonusu",text:"Gerçek davetlere eklenir.",fields:[{...amountField("Ek davet sayısı","0 bonusu kaldırır.",0),high:10000}],values:{amount:m.invites[2]},ok:"Kaydet"},v=>memberAct("invites",v))]);
  }
  if(m.banned)add("unban","🕊️","Yasağı kaldır",simple("için yasak kalksın mı?","Kaldır","unban",false,m.banned));
  const head=group("sheetHead",face(m,"big"),group("grow",item("h2",m.name),item("small","@"+m.username+" · "+m.id)));
  const pills=group("pills",m.owner&&tag("👑 Kurucu"),m.staff&&tag("Yetkili"),m.bot&&tag("Bot"),m.present&&!m.bot&&tag(m.registered?"Onaylı üye":"Kayıtsız",m.registered?"good":"warn"),!m.present&&tag("Sunucuda değil"),m.banned&&tag("Yasaklı","bad"),m.timeout&&tag("🔇 "+ago(m.timeout),"warn"),m.voice&&tag("🔊 "+m.voice,"good"),m.warnings>0&&tag(m.warnings+" geçerli uyarı","warn"));
  const grid=group("actGrid",...acts.map(([icon,title,act])=>{const b=press("",act,"act");b.append(mark(icon),item("strong",title));return b;}));
  const facts=group("facts",...[["Seviye",staff?String(m.level):m.level+" · "+number.format(m.xp)+" XP"],...(staff?[]:[["Basri Coin",number.format(m.wallet)+" + "+number.format(m.bank)+" banka"]]),["Puanlı mesaj",number.format(m.messages)],["Ses",m.voiceHours.toLocaleString("tr-TR")+" saat"],["Katılım",m.joined?when(m.joined):"—"],["Hesap açılışı",when(m.created)],...(staff?[]:[["Davetleri",m.invites[1]+" etkin / "+m.invites[0]+(m.invites[2]?" + "+m.invites[2]+" bonus":"")],["Davet eden",m.inviter],...cardFacts(m)])].map(([name,value])=>{
    const cell=group("",item("small",name));
    cell.append(Array.isArray(value)?memberLink(...value):item("strong",value||"Bilinmiyor"));
    return cell;
  }));
  const parts=[head,pills];
  if(m.present&&!m.manageable&&!m.owner&&!m.bot)parts.push(empty(staff?"Bu hesaba işlem yapamazsın. Yetkililer, üst roller ve kendi hesabın kapalıdır.":"Bu üyenin rolü botun rolüne eşit veya üstünde, ya da temel roller seçilmemiş. Ceza işlemleri kapalı."));
  parts.push(grid,facts);
  if(m.roles){
    const chips=group("pills",...m.roles.map(r=>{
      const chip=item("span",r.name+(r.until?" · "+ago(r.until):""),"pill");
      if(r.color)chip.style.borderColor=r.color;
      if(r.removable&&m.manageable){
        const x=press("×",()=>ask({title:r.name+" rolü alınsın mı?",text:m.name,ok:"Rolü al"},()=>memberAct("roleRemove",{role:r.id})));
        x.setAttribute("aria-label",r.name+" rolünü al");
        chip.append(x);
      }
      return chip;
    }));
    if(!staff&&m.manageable&&m.assign.length)chips.append(press("+ Rol ver",()=>ask({title:"Rol ver",text:"Üye rolünün altındaki ek izinsiz roller listelenir.",fields:[{key:"role",label:"Rol",kind:"choice",options:m.assign},{key:"minutes",label:"Süre · dakika",kind:"int",low:1,high:43200,hint:"Boş bırakırsan rol süresiz kalır."}],ok:"Ver"},v=>memberAct("roleAdd",v)),"small"));
    parts.push(item("h3","Roller"),chips);
  }
  parts.push(item("h3","Sicil"));
  parts.push(...(m.cases.length?m.cases.map(c=>{
    const line=group("caseLine",group("grow",item("strong","#"+c.id+" · "+c.action+(c.status==="Tamamlandı"?"":" · "+c.status)),item("p",c.reason),item("small",c.actor+" · "+when(c.created))));
    if(c.revoke)line.append(press("Uyarıyı sil",()=>ask({title:"#"+c.id+" numaralı uyarı silinsin mi?",text:"Kayıt geçmişte İptal edildi olarak kalır.",ok:"Uyarıyı sil"},()=>memberAct("revoke",{case:c.id})),"small"));
    return line;
  }):[empty("Sicili temiz.")]));
  const profile=link("Discord profilini aç ↗","https://discord.com/users/"+m.id);
  parts.push(group("deskActs",!staff&&!m.bot&&press("📊 Ayrıntılı istatistik",()=>openStats(m.id)),profile));
  el("sheetBody").replaceChildren(...parts);
}
// Üyenin isim, yaş, cinsiyet, doğum günü, oyun ve renk bilgilerini tek formda düzenler. Üye
// kayıtsızsa kaydı da yapılır.
// Çağıran: drawMember.
// Kullandığı: ask, memberAct.
function editCard(m){
  const {values,genders,games,colors}=m.record,pairs=list=>list.map(x=>[x,x]),joins=!m.registered&&!m.owner;
  ask({title:m.name+" · Üye kartı",text:joins?"Bu üye kayıtsız. Kaydedince Üye rolü de verilir, ayrıca form doldurması gerekmez.":"Yalnızca değiştirdiğin alanlar güncellenir.",fields:[
    {key:"alias",label:"İsim",kind:"text",high:32,hint:"Takma ad sunucudaki biçimle yazılır. Boş bırakırsan takma ad değişmez."},
    {key:"age",label:"Yaş",kind:"int",low:1,high:120},
    {key:"gender",label:"Cinsiyet",kind:"choice",options:[["","Belirtilmedi"],...pairs(genders)]},
    {key:"birthday",label:"Doğum günü",kind:"text",high:10,hint:"Gün ve ay yeter. Örneğin 25.12"},
    {key:"color",label:"İsim rengi",kind:"choice",options:pairs(colors)},
    {key:"games",label:"Oyunlar",kind:"chats"}
  ],values,lists:{chat:pairs(games)},ok:joins?"Kaydet ve üye yap":"Kaydet"},v=>memberAct("card",v));
}
// Üyeyi başka ses odasına taşır. Yetkili yalnızca kendisinin de girebildiği odaları görür.
// Çağıran: drawMember.
// Kullandığı: call, ask, memberAct.
async function moveMember(m){
  // Yetkiliye yalnızca kendisinin de girebildiği odalar gelir.
  const lists=staff?{voice:m.rooms}:(await call("desk",{view:"channels"})).desk.lists;
  ask({title:m.name+" taşınsın mı?",fields:[{key:"channel",label:"Hedef ses kanalı",kind:"voice",required:true}],lists,ok:"Taşı"},v=>memberAct("move",v));
}

// Başvuru, talep, çekiliş ve kanal sayfaları aynı istekten beslenir.
// Seçilen yönetim sayfasının verisini alıp uygun çizim işlevine verir.
// Çağıran: paintLive, loadPage, deskAct, #talkForm.onsubmit ve 2 yer daha.
// Kullandığı: call, drawApplications, drawReports, drawTickets, drawDraws, drawChannels.
async function loadDesk(view,quiet=false){
  const {desk}=await call("desk",{view,quiet});
  deskCache=desk;
  ({applications:drawApplications,tickets:drawTickets,reports:drawReports,draws:drawDraws,channels:drawChannels})[view](desk.data);
  paintSpot(view);
}
// Yönetim işlemini sunucuya yollar ve açık listeyi yeniler.
// Çağıran: act, newDraw, drawDraws, composer.
// Kullandığı: call, guard, loadDesk.
async function deskAct(view,op,data={}){
  const {note}=await call("deskAct",{view,op,...data});
  if(!el(view).hidden)guard(loadDesk(view));
  if(!el("calendar").hidden)guard(loadCalendar());
  return note;
}
// Bekleyen başvuruları bilgi ve karar düğmeleriyle, eski kararları ayrı listede çizer.
// Çağıran: loadDesk.
// Kullandığı: say, guard, when, ago, press, group ve 7 yer daha.
function drawApplications({waiting,recent}){
  el("appWaiting").replaceChildren(...waiting.map(a=>{
    // Başvuru işlemine kimlik ve sürüm ekler. Sürüm, iki yetkilinin aynı kaydı farklı hâlleriyle
    // işlemesini önler.
    // Çağıran: write, drawApplications.
    // Kullandığı: deskAct.
    const act=(op,extra={})=>deskAct("applications",op,{id:a.id,rev:a.rev,...extra});
    // Ret, düzeltme veya yetkili notu için metin penceresini hazırlar.
    // Çağıran: drawApplications.
    // Kullandığı: ask, act.
    const write=(title,ok,op,high,text,danger=false,value="")=>()=>ask({title,text,fields:[{key:"text",label:op==="note"?"Not":"Üyeye iletilecek açıklama",kind:"area",low:3,high,required:true}],values:{text:value},ok,danger,preview:op!=="note"&&{kind:op}},v=>act(op,v));
    const card=item("article","","deskCard");
    const user=press("",()=>openMember(a.user),"memberRow");
    card.dataset.ref=a.id;
    user.append(photo(a.avatar,a.name),group("grow",item("strong",a.name),item("small","#"+a.id+" · "+ago(a.created)+(a.account?" · hesap "+ago(a.account)+" açıldı":" · üye bulunamadı"))));
    card.append(user);
    card.append(group("pills",a.claimed&&tag("İnceleyen "+a.claimed),a.voice&&tag("Sesli teyitli","good"),a.correction&&tag("Düzeltme bekleniyor","warn")));
    card.append(group("facts",...[["İsim",a.alias],["Yaş",a.age],["Cinsiyet",a.gender],["Doğum tarihi",a.birthday],["Renk",a.color],["Oyunlar",a.games]].filter(([,v])=>v).map(([k,v])=>group("",item("small",k),item("strong",String(v))))));
    if(a.correction)card.append(item("p","Düzeltme isteği: "+a.correction));
    if(a.note)card.append(item("p","Yetkili notu: "+a.note));
    card.append(group("deskActs",
      press("Onayla",()=>ask({title:a.name+" onaylansın mı?",text:"Üye rolü ve "+a.alias+" adına göre takma ad verilir. Üyeye giden mesaj aşağıda.",ok:"Onayla",preview:{kind:"approval",member:a.user}},()=>act("approve")),"primary"),
      press("Reddet",write(a.name+" reddedilsin mi?","Reddet","reject",240,"Açıklama özel mesajla iletilir. Üye beş dakika sonra yeniden başvurabilir.",true),"danger"),
      press("Düzeltme iste",write("Düzeltme iste","Gönder","correction",500,"Üye bilgilerini güncelleyip yeniden gönderir.",false,a.correction)),
      press("Not",write("Yetkili notu","Kaydet","note",500,"Üye bu notu görmez.",false,a.note)),
      !a.voice&&press("Sesli teyit",()=>ask({title:"Sesli teyit yapıldı mı?",text:a.name+" ile sesli görüşme başvuruya işlenir.",ok:"Kaydet"},()=>act("voice"))),
      press("Üstlen",()=>guard(act("claim").then(say)))));
    return card;
  }));
  if(!waiting.length)el("appWaiting").replaceChildren(empty("Bekleyen başvuru yok."));
  el("appRecent").replaceChildren(...recent.map(([id,uid,name,state,who,reason,at])=>group("caseLine",group("grow",memberLink(uid,name),item("small","#"+id+" · "+who+" · "+when(at)+(reason?" · "+reason:""))),tag(state,state==="Onaylandı"?"good":state==="Reddedildi"?"bad":""))));
  if(!recent.length)el("appRecent").replaceChildren(empty("Henüz karar yok."));
}

// Bekleyen mesaj bildirimlerini, yapılabilecek işlemleri ve eski sonuçları çizer.
// Çağıran: loadDesk.
// Kullandığı: app.js can, app.js link, when, ago, press, group ve 7 yer daha.
function drawReports({waiting,recent,reasons}){
  el("reportRows").replaceChildren(...waiting.map(r=>{
    // Bildirimin kimliğini ekleyip seçilen işlemi yollar.
    // Çağıran: drawReports.
    // Kullandığı: deskAct.
    const act=(op,extra={})=>deskAct("reports",op,{id:r.id,...extra});
    const reason=op=>({key:"reason",label:"Sebep",kind:"area",low:1,high:180,required:true,picks:picksOf(reasons[op])});
    const card=item("article","","deskCard"),user=press("",()=>openMember(r.user),"memberRow");
    card.dataset.ref=r.message;
    user.append(photo(r.avatar,r.name),group("grow",item("strong",r.name),item("small","#"+r.room+" · "+ago(r.created))));
    card.append(user,group("pills",r.claimed&&tag("İlgilenen "+r.claimed),r.by.length>1&&tag(r.by.length+" kişi bildirdi","warn"),r.deleted&&tag("Mesaj silindi"),!r.present&&tag("Sunucudan ayrıldı")));
    card.append(group("",...r.by.map(([name,why,at])=>group("caseLine",group("grow",item("strong",why),item("small",name+" · "+when(at)))))));
    if(!r.deleted)card.append(link("Mesajı Discord’da aç ↗",r.url));
    card.append(group("deskActs",claimFrom("report",r.message,r.claimed),
      can("reports","warn")&&r.present&&press("Uyar",()=>ask({title:r.name+" uyarılsın mı?",text:"Sebep üyeye özel mesajla gider. Bildirim kapanır.",fields:[reason("warn")],ok:"Uyar"},v=>act("warn",v)),"primary"),
      can("reports","timeout")&&r.present&&press("Sustur",()=>ask({title:r.name+" susturulsun mu?",text:"Sebep ve bitiş zamanı üyeye özel mesajla gider. Bildirim kapanır.",fields:[{key:"minutes",label:"Süre · dakika",kind:"int",low:1,high:1440,required:true,picks:[["10 dk",10],["30 dk",30],["1 saat",60],["6 saat",360],["1 gün",1440]]},reason("timeout")],values:{minutes:60},ok:"Sustur",danger:true},v=>act("timeout",v)),"danger"),
      !r.deleted&&press("Mesajı sil",()=>ask({title:"Mesaj silinsin mi?",text:"Mesaj Discord’dan kalıcı olarak silinir. Bildirim açık kalır.",ok:"Mesajı sil",danger:true},()=>act("delete"))),
      press("Bildirimi kapat",()=>ask({title:"Bildirim kapatılsın mı?",text:r.deleted?"Bildirenlere gereken işlemin yapıldığı yazılır.":"Bildirenlere kural ihlali bulunmadığı yazılır.",ok:"Kapat"},()=>act("close")))));
    return card;
  }));
  if(!waiting.length)el("reportRows").replaceChildren(empty("Bekleyen bildirim yok."));
  el("reportPast").replaceChildren(...recent.map(([id,uid,name,state,who,why,at])=>group("caseLine",group("grow",memberLink(uid,name),item("small","#"+id+" · "+who+" · "+when(at)+" · "+why)),tag(state,state==="İşlem yapıldı"?"good":""))));
  if(!recent.length)el("reportPast").replaceChildren(empty("Henüz sonuçlanan bildirim yok."));
}

// Açık ve kapanmış destek taleplerini çizer. Açık görüşme listeden çıktıysa penceresini kapatır.
// Çağıran: loadDesk.
// Kullandığı: icons.js dress, say, when, ago, press, group ve 5 yer daha.
function drawTickets({open,closed,presets,replies}){
  drawPresets(presets);
  el("replyStats").textContent=replies[0]?"Son 30 gün · "+replies[0]+" talebe ilk yanıt ortalama "+Math.max(1,Math.round(replies[1]/60))+" dakikada verildi":"Henüz ilk yanıt ölçülmedi.";
  el("ticketRows").replaceChildren(...open.map(t=>{
    const row=press("",()=>openTalk(t),"memberRow");
    row.append(photo(t.avatar,t.name),group("grow",dress(item("strong",(t.priority?"⚑ ":"")+t.category+" · "+t.name)),item("small",ago(t.opened)+" açıldı · "+(t.handler?"Yetkili "+t.handler:"Yetkili atanmadı")+" · "+ago(t.deadline))),tag(t.answered?"Yanıtlandı":"Yanıt bekliyor",t.answered?"good":"warn"));
    return row;
  }));
  if(!open.length)el("ticketRows").replaceChildren(empty("Açık destek talebi yok."));
  el("ticketPast").replaceChildren(...closed.map(([,name,who,category,at,stars])=>group("caseLine",group("grow",item("strong",category+" · "+name),item("small","Yetkili "+who+" · "+when(at))),stars&&tag("⭐ "+stars+" / 5","good"))));
  if(!closed.length)el("ticketPast").replaceChildren(empty("Son 30 günde kapanan talep yok."));
  if(talkRow){
    const fresh=open.find(t=>t.id===talkRow.id);
    if(fresh){talkRow=fresh;drawTalkHead();}
    else{el("talk").close();say("Talep kapandı.");}
  }
}
// Hazır yanıtları görüşme penceresindeki listeye ve kurucunun düzenleyicisine yazar. Yetkili yalnızca
// listeden seçer, düzenleyiciyi görmez.
// Çağıran: drawTickets.
// Kullandığı: press, group, ask, deskAct, editPreset, empty.
function drawPresets(rows){
  el("talkPreset").replaceChildren(new Option("Hazır yanıt seç",""),...rows.map(([,title,text])=>new Option(title,text)));
  el("talkPreset").hidden=!rows.length;
  el("presetBox").hidden=Boolean(staff);
  if(staff)return;
  el("presetRows").replaceChildren(...rows.map(row=>group("caseLine presetLine",group("grow",item("strong",row[1]),item("p",row[2])),group("deskActs",
    press("Düzenle",()=>editPreset(row),"small"),
    press("Sil",()=>ask({title:"Hazır yanıt silinsin mi?",text:row[1],ok:"Yanıtı sil",danger:true},()=>deskAct("tickets","presetDelete",{id:row[0]})),"small")))));
  if(!rows.length)el("presetRows").replaceChildren(empty("Hazır yanıt yok."));
}
// Yeni veya kayıtlı hazır yanıtın formunu açar.
// Çağıran: drawPresets, #presetNew.onclick.
// Kullandığı: ask, deskAct.
function editPreset([id,title,text]=[null,"",""]){
  ask({title:id?"Hazır yanıtı düzenle":"Yeni hazır yanıt",fields:[{key:"title",label:"Başlık",kind:"text",low:1,high:60,required:true},{key:"text",label:"Metin",kind:"area",low:1,high:1500,required:true}],values:{title,text},ok:"Kaydet"},v=>deskAct("tickets","presetSave",id?{id,...v}:v));
}
// Boş hazır yanıt formunu açar.
// Kullandığı: editPreset.
el("presetNew").onclick=()=>editPreset();
// Talebin görüşme penceresini açıp mesajlarını yükler.
// Çağıran: drawTickets, staff.js openFromHome.
// Kullandığı: empty, loadTalk, drawTalkHead.
async function openTalk(row){
  talkRow=row;
  drawTalkHead();
  el("talkBody").value="";
  el("talkLines").replaceChildren(empty("Görüşme yükleniyor…"));
  el("talk").showModal();
  await loadTalk();
}
// Görüşmeyi yeniler. Kullanıcı eski mesajlara bakıyorsa onu zorla en alta götürmez.
// Çağıran: pulseLive, openTalk, drawTalkHead, #talkForm.onsubmit.
// Kullandığı: icons.js dress, call, when, group, empty.
async function loadTalk(quiet=false){
  const row=talkRow;
  if(!row)return;
  try{
    const {conversation}=await call("conversation",{channel:row.id,quiet});
    if(talkRow?.id!==row.id)return;
    const box=el("talkLines"),bottom=box.scrollHeight-box.scrollTop-box.clientHeight<60||!box.querySelector(".bubble");
    box.replaceChildren(...conversation.notes.map(([who,body,at])=>dress(item("p","📌 "+who+" · "+when(at)+"\n"+body,"staffNote"))),...conversation.messages.map(m=>{
      const line=group("bubble"+(m.mine?" mine":""),item("small",m.name+" · "+when(m.at)),item("p",m.text||(m.files?"":"(boş mesaj)")));
      if(m.files)line.append(dress(item("small","📎 "+m.files+" ek · Discord’da aç")));
      return line;
    }));
    if(!conversation.messages.length)box.append(empty("Henüz mesaj yok."));
    if(bottom)box.scrollTop=box.scrollHeight;
  }catch(err){if(talkRow&&!quiet)el("talkLines").replaceChildren(empty(err.message));}
}
// Talebin başlığını, yetkiye uygun işlemlerini ve yanıt formunu kurar.
// Çağıran: drawTickets, openTalk.
// Kullandığı: app.js can, app.js link, call, say, failed, guard ve 7 yer daha.
function drawTalkHead(){
  const t=talkRow,data=deskCache.data,guildId=el("dock").dataset.guild;
  // Talebin kanal kimliğini ekleyip seçilen işlemi yollar.
  // Çağıran: direct, person, drawTalkHead.
  // Kullandığı: deskAct.
  const act=(op,extra={})=>deskAct("tickets",op,{channel:t.id,...extra});
  // Ek bilgi istemeyen talep işlemini doğrudan başlatır.
  // Çağıran: drawTalkHead.
  // Kullandığı: say, guard, act.
  const direct=op=>()=>guard(act(op).then(say));
  // Talebe eklenecek veya çıkarılacak üyeyi seçtirir.
  // Çağıran: drawTalkHead.
  // Kullandığı: ask, act.
  const person=(title,op,ok)=>()=>ask({title,fields:[{key:"member",label:"Üye",kind:"member",required:true}],ok},v=>act(op,v));
  el("talkTitle").textContent=t.category+" · "+t.name;
  el("talkMeta").textContent=(t.handler?"Yetkili "+t.handler:"Yetkili atanmadı")+" · "+when(t.deadline)+" kapanır"+(t.priority?" · Öncelikli":"");
  el("talkForm").hidden=!can("tickets","reply");
  // Yetkinin kullanamadığı düğmeler çizilmez.
  const buttons=[
    ...(t.handler?[]:[["claim",()=>press("Üstlen",direct("claim"),"primary")]]),
    ["assign",()=>press("Yetkiliye ver",()=>ask({title:"Talebi devret",fields:[{key:"member",label:"Yetkili",kind:"choice",options:data.staff}],ok:"Devret"},v=>act("assign",v)))],
    ["note",()=>press("Not ekle",()=>ask({title:"Yetkili notu",text:"Üye bu notu görmez.",fields:[{key:"text",label:"Not",kind:"area",low:1,high:300,required:true}],ok:"Kaydet"},async v=>{const note=await act("note",v);await loadTalk();return note;}))],
    ["close",()=>press("Kapat",()=>ask({title:"Talep kapatılsın mı?",text:"Özel kanal ve mesajları silinir. Döküm açıksa destek loguna eklenir.",ok:"Talebi kapat",danger:true},()=>act("close")),"danger")],
    ["transfer",()=>press("Konuyu değiştir",()=>ask({title:"Konuyu değiştir",text:"Kanalın geçmişi yeni konunun yetkililerine açılır.",fields:[{key:"topic",label:"Konu",kind:"choice",options:data.topics}],values:{topic:t.category},ok:"Aktar"},v=>act("transfer",v)))],
    ["extend",()=>press("+24 saat",direct("extend"))],
    ["priority",()=>press(t.priority?"Önceliği kaldır":"Öncelik ver",direct("priority"))],
    ["lock",()=>press("Üyeyi sustur",direct("lock"))],
    ["unlock",()=>press("Yazmayı aç",direct("unlock"))],
    ["add",()=>press("Üye ekle",person("Talebe üye ekle","add","Ekle"))],
    ["remove",()=>press("Üye çıkar",person("Talepten üye çıkar","remove","Çıkar"))],
    ["voice",()=>press("Ses odası aç",direct("voice"))]
  ].filter(([op])=>can("tickets",op)).map(([,make])=>make());
  // Sık kullanılan dört işlem görünür kalır, gerisi düğmeyle açılır.
  const rest=buttons.splice(4),more=press(talkMore?"Daha az":"Diğer işlemler",()=>{talkMore=!talkMore;drawTalkHead();el("talkActions").querySelector("[aria-expanded]")?.focus();});
  more.setAttribute("aria-expanded",String(talkMore));
  el("talkActions").replaceChildren(...buttons,...(rest.length?[...(talkMore?rest:[]),more]:[]),
    press("Üye kartı",()=>openMember(t.user)),
    link("Discord’da aç ↗","https://discord.com/channels/"+guildId+"/"+t.id));
  // Boş olmayan yanıtı bir kez gönderir ve görüşmeyi yeniler.
  // Kullandığı: call, failed, guard, loadDesk, loadTalk.
  el("talkForm").onsubmit=async e=>{
    e.preventDefault();
    const body=el("talkBody").value.trim(),button=el("talkSend");
    if(!body||button.disabled)return;
    button.disabled=true;
    try{
      await call("ticketReply",{channel:t.id,body});
      el("talkBody").value="";
      await loadTalk();
      if(!el("tickets").hidden)guard(loadDesk("tickets"));
    }catch(err){failed(err);}
    finally{button.disabled=false;}
  };
}
// Seçilen hazır metni yanıt alanına koyar.
el("talkPreset").onchange=()=>{if(el("talkPreset").value)el("talkBody").value=el("talkPreset").value;el("talkPreset").value="";el("talkBody").focus();};

// Çekilişler
// Kanal ve form listelerini önbellekten verir, yoksa sunucudan alır.
// Çağıran: newDraw, composer.
// Kullandığı: call.
async function formData(view="channels"){
  if(deskCache)return deskCache;
  const {desk}=await call("desk",{view});
  return deskCache=desk;
}
const channelField={key:"channel",label:"Kanal",kind:"chat",required:true};
// Yeni çekiliş için kanal, ödül ve şart formunu açar.
// Çağıran: sayfa açılışı.
// Kullandığı: failed, ask, deskAct, formData.
async function newDraw(){
  try{
    const {forms,lists}=await formData("draws");
    ask({title:"Çekiliş aç",fields:[channelField,...forms.draw],lists,ok:"Yayımla",preview:{kind:"draw"}},({channel,...values})=>deskAct("draws","create",{channel,values}));
  }catch(err){failed(err);}
}
el("drawNew").onclick=newDraw;
// Süren çekilişleri yönetim düğmeleriyle, bitenleri yeniden çekme seçeneğiyle gösterir.
// Çağıran: loadDesk.
// Kullandığı: guard, when, ago, press, group, tag ve 4 yer daha.
function drawDraws({active,past}){
  const {forms,lists}=deskCache;
  el("drawRows").replaceChildren(...active.map(d=>{
    // Çekilişin kimliğini ekleyip seçilen işlemi yollar.
    // Çağıran: drawDraws.
    // Kullandığı: deskAct.
    const card=item("article","","deskCard"),act=(op,extra={})=>deskAct("draws",op,{id:d.id,...extra});
    const rules=d.rules||["",0,0,0];
    card.append(group("headline",item("h2",d.prize),tag(d.over?"Sonuçlanıyor":ago(d.deadline),"good")));
    card.append(group("facts",...[["Kanal","#"+d.room],["Katılan",number.format(d.joined)+(d.capacity?" / "+number.format(d.capacity):"")],["Kazanan",d.winners],["Bitiş",when(d.deadline)],["Şart",[d.roleName&&"@"+d.roleName,d.xp&&number.format(d.xp)+" XP",rules[0]&&"“"+rules[0]+"”",rules[1]&&rules[1]+" gün",rules[2]&&rules[2]+" mesaj",rules[3]&&rules[3]+" dk ses"].filter(Boolean).join(" · ")||"Yok"]].map(([k,v])=>group("",item("small",k),item("strong",String(v))))));
    card.append(group("deskActs",
      press("Şimdi bitir",()=>ask({title:"Çekiliş şimdi bitsin mi?",text:d.prize+" · "+d.joined+" katılımcı arasından "+d.winners+" kazanan seçilir.",ok:"Kazananı seç"},()=>act("finish")),"primary"),
      press("Düzenle",()=>ask({title:"Çekilişi düzenle",fields:forms.drawEdit,values:{prize:d.prize,role:d.role,xp:d.xp},lists,ok:"Kaydet",preview:{kind:"drawEdit",id:d.id}},values=>act("edit",{values}))),
      press("Ek şartlar",()=>ask({title:"Ek katılım şartları",text:"Yeni katılımlara uygulanır ve kanalda duyurulur. Hepsini boşaltırsan kaldırılır.",fields:forms.drawRules,values:{tag:rules[0]||"",days:rules[1],messages:rules[2],voice:rules[3]},ok:"Kaydet",preview:{kind:"drawRules",id:d.id}},values=>act("rules",{values}))),
      press("Katılanlar",()=>guard(showEntrants(d))),
      press("İptal et",()=>ask({title:"Çekiliş iptal edilsin mi?",text:"Kazanan seçilmez.",ok:"İptal et",danger:true},()=>act("cancel")),"danger")));
    return card;
  }));
  if(!active.length)el("drawRows").replaceChildren(empty("Süren çekiliş yok."));
  el("drawPast").replaceChildren(...past.map(([id,prize,winners,joined,at])=>group("caseLine",group("grow",item("strong",prize),item("small","Kazanan "+winners.join(", ")+" · "+joined+" katılımcı · "+when(at))),press("Yeniden çek",()=>ask({title:"Yeni kazanan seçilsin mi?",text:prize+" · Önceki kazananlar hariç tutulur ve sonuç kanalda duyurulur.",ok:"Yeniden çek"},()=>deskAct("draws","reroll",{id})),"small"))));
  if(!past.length)el("drawPast").replaceChildren(empty("Son 7 günde sonuçlanan çekiliş yok."));
}
// Çekilişe katılanları pencerede listeler.
// Çağıran: drawDraws.
// Kullandığı: call, press, group, photo, openMember.
async function showEntrants(d){
  const {entrants}=await call("entrants",{id:d.id});
  memberId=null;
  el("sheetBody").replaceChildren(item("h2",d.prize),item("p",entrants.length+" katılımcı"),...entrants.map(([id,name,avatar])=>{
    const row=press("",()=>openMember(id),"memberRow");
    row.append(photo(avatar,name),group("grow",item("strong",name)));
    return row;
  }));
  el("sheet").showModal();
}

// Kanallar
// Mesaj, oylama veya etkinlik için ortak oluşturma penceresini açar.
// Çağıran: sayfa açılışı, #chSend.onclick, #chPoll.onclick, #chEvent.onclick ve 1 yer daha.
// Kullandığı: failed, ask, deskAct, formData.
async function composer(kind,channel=""){
  const text={send:["Mesaj gönder","Mesaj bot hesabından gider. Etiketler bildirim göndermez.","Gönder"],poll:["Oylama aç","Üyeler Discord’daki oylamadan seçim yapar.","Yayımla"],event:["Etkinlik duyur","Kanala kart gönderilir ve Discord Etkinlikler’e eklenir.","Duyur"]}[kind];
  try{
    const {forms,lists}=await formData();
    ask({title:text[0],text:text[1],fields:[channelField,...forms[kind]],values:{channel},lists,ok:text[2],preview:{kind}},({channel,...values})=>deskAct("channels",kind,{channel,values}));
  }catch(err){failed(err);}
}
// Mesaj yazma penceresini açar.
// Kullandığı: composer.
el("chSend").onclick=()=>composer("send");
// Oylama penceresini açar.
// Kullandığı: composer.
el("chPoll").onclick=()=>composer("poll");
// Etkinlik penceresini açar.
// Kullandığı: composer.
el("chEvent").onclick=()=>composer("event");
// Kanal aramasını yüklenmiş liste üzerinde uygular.
// Kullandığı: drawChannelRows.
el("channelQuery").oninput=()=>{if(deskCache?.view==="channels")drawChannelRows(deskCache.data.rows);};
// Dolu ses odalarını, yaklaşan etkinlikleri ve kanal listesini çizer.
// Çağıran: loadDesk.
// Kullandığı: app.js link, icons.js dress, when, press, group, photo ve 3 yer daha.
function drawChannels({rows,talking,events}){
  el("talkingRows").replaceChildren(...talking.map(([room,members])=>group("talkRoom",dress(item("strong","🔊 "+room+" · "+members.length)),group("pills",...members.map(([id,name,avatar])=>{const b=press("",()=>openMember(id),"pill");b.append(photo(avatar,name,"tiny"),item("span",name));return b;})))));
  if(!talking.length)el("talkingRows").replaceChildren(empty("Şu anda seste kimse yok."));
  el("eventRows").replaceChildren(...events.map(([name,at,url])=>group("caseLine",group("grow",item("strong",name),item("small",when(at))),link("Aç ↗",url))));
  if(!events.length)el("eventRows").replaceChildren(empty("Yaklaşan etkinlik yok."));
  drawChannelRows(rows);
}
// Kanalları kategorilere ayırır ve bot izinlerine göre kullanılabilecek işlemleri gösterir.
// Çağıran: #channelQuery.oninput, drawChannels.
// Kullandığı: app.js lower, icons.js dress, press, group, empty, ask ve 2 yer daha.
function drawChannelRows(rows){
  const q=lower(el("channelQuery").value.trim()),sections=new Map();
  for(const c of rows)if(lower(c.name+" "+c.category).includes(q))sections.set(c.category,[...(sections.get(c.category)||[]),c]);
  el("channelRows").replaceChildren(...[...sections].flatMap(([category,list])=>[item("h3",category),...list.map(c=>{
    // Kanalın kimliğini ekleyip seçilen işlemi yollar.
    // Çağıran: drawChannelRows.
    // Kullandığı: deskAct.
    const act=(op,extra={})=>deskAct("channels",op,{channel:c.id,...extra});
    const line=group("channelLine",group("grow",dress(item("strong",(c.voice?"🔊 ":"# ")+c.name)),item("small",[c.locked&&"Kilitli",c.slow&&"Yavaş mod "+c.slow+" sn",!c.write&&"Bot yazamıyor"].filter(Boolean).join(" · "))));
    line.append(group("deskActs",
      c.manage&&press(c.locked?"🔓 Aç":"🔒 Kilitle",()=>ask({title:"#"+c.name+(c.locked?" açılsın mı?":" kilitlensin mi?"),text:c.locked?"Önceki yazma izni geri gelir.":"Üyeler sen açana kadar yazamaz. Özel rol izinleri korunur.",ok:c.locked?"Aç":"Kilitle"},()=>act(c.locked?"unlock":"lock")),"small"),
      c.manage&&press("Yavaş mod",()=>ask({title:"#"+c.name+" yavaş mod",fields:[{key:"seconds",label:"İki mesaj arası bekleme",kind:"choice",options:[["0","Kapalı"],["5","5 saniye"],["10","10 saniye"],["30","30 saniye"],["60","1 dakika"],["300","5 dakika"],["900","15 dakika"],["3600","1 saat"],["21600","6 saat"]]}],values:{seconds:["0","5","10","30","60","300","900","3600","21600"].includes(String(c.slow))?String(c.slow):"0"},ok:"Uygula"},v=>act("slow",{seconds:Number(v.seconds)})),"small"),
      c.clean&&press("Temizle",()=>ask({title:"#"+c.name+" temizlensin mi?",text:"Son mesajlar kalıcı olarak silinir. Sabitlenen ve 14 günden eski mesajlar korunur.",fields:[{key:"count",label:"Mesaj sayısı",kind:"int",low:1,high:100,required:true,hint:"Filtre seçersen yalnızca eşleşenler sayılır."},{key:"member",label:"Yalnızca bu üye",kind:"member"},{key:"kind",label:"Tür",kind:"choice",options:[["","Hepsi"],["link","Bağlantı"],["file","Görsel veya dosya"],["invite","Discord daveti"],["bot","Bot mesajı"],["mention","Etiket"]]},{key:"text",label:"Geçen kelime",kind:"text",low:2,high:100}],values:{count:10},ok:"Sil",danger:true},v=>act("purge",v)),"small"),
      c.write&&press("Mesaj",()=>composer("send",c.id),"small")));
    return line;
  })]));
  if(!sections.size)el("channelRows").replaceChildren(empty("Eşleşen kanal yok."));
}

// Kurulum
// Kurulum sayfasını istenen bölümle açar.
// Çağıran: app.js drawPlugin, paintGuide, drawSetup, drawFinder ve 1 yer daha.
// Kullandığı: app.js show.
function openSetup(id){wantedSetup=id;show("setup");wantedSetup=null;}
// Kurulum alanlarını, listelerini ve kayıtlı değerleri yükler.
// Çağıran: loadPage, setupAct, drawSetupGroup.
// Kullandığı: call, drawSetup.
async function loadSetup(opened=false){
  const {setup}=await call("setup");
  // Sayfa açılırken eldeki veri hemen çizilir. Yenisi farklıysa ve form değişmediyse yerini alır.
  if(opened&&setupData&&(el("setup").hidden||isDirty("setupForm")||JSON.stringify(setup)===JSON.stringify(setupData)))return;
  setupData=setup;
  drawSetup();
}
// Kurulum bölümlerinin listesini veya seçili bölümün formunu gösterir.
// Çağıran: loadSetup.
// Kullandığı: app.js moduleCard, app.js syncBar, openSetup, drawSetupGroup, live.js setupPreview.
function drawSetup(){
  const current=setupData.groups.find(g=>g.id===setupId);
  el("setupGrid").hidden=Boolean(current);
  el("setupGroup").hidden=!current;
  if(!current)setupPreview(null);
  if(current)return drawSetupGroup(current);
  baselines.delete("setupForm");
  syncBar();
  const sections=[...new Set(setupData.groups.map(g=>g.section))];
  el("setupGrid").replaceChildren(...sections.map(section=>{
    const box=item("section","","moduleGroup"),grid=item("div","","moduleGrid");
    grid.append(...setupData.groups.filter(g=>g.section===section).map(g=>moduleCard(g.icon,g.title,g.hint,g.off?"Modül kapalı":[g.fields.length&&g.fields.length+" ayar",...g.items.map(i=>i.rows.length+" kayıt")].filter(Boolean).join(" · "),()=>openSetup(g.id))));
    box.append(item("h2",section),grid);
    return box;
  }));
}
// Kurulum işlemini kaydeder ve bölümü sunucudaki son hâliyle yeniler.
// Çağıran: drawSetupGroup.
// Kullandığı: call, loadSetup.
async function setupAct(data){
  const {note}=await call("setupSave",{group:setupId,...data});
  baselines.delete("setupForm");
  await loadSetup();
  return note;
}
// Seçili bölümün ayarlarını, kayıt listelerini ve ek işlemlerini çizer.
// Çağıran: drawSetup.
// Kullandığı: app.js settle, app.js held, app.js paint, icons.js dress, call, say ve 11 yer daha.
function drawSetupGroup(g){
  const head=[dress(item("h2",g.icon+" "+g.title)),item("p",g.hint)];
  if(g.off){
    const off=group("offNote",item("span","Bu modül kapalı. Ayarlar saklanır ama çalışmaz."),press("Modülü aç",()=>guard((async()=>{paint((await call("set",{key:g.module,value:true})).state);await loadSetup();say("Modül açıldı.");})())));
    head.push(off);
  }
  el("setupHead").replaceChildren(...head);
  const form=el("setupForm"),inputs=controls(g.fields,g.values,setupData.lists);
  form.hidden=!g.fields.length;
  form.replaceChildren(...inputs.nodes);
  // Kurulum formunu kaydeder ve sonucu bildirir.
  // Kullandığı: say, failed, setupAct.
  form.onsubmit=async e=>{
    e.preventDefault();
    try{say(await setupAct({op:"save",values:inputs.read()}));}catch(err){failed(err);}
  };
  if(g.fields.length)settle("setupForm",()=>drawSetupGroup(g));
  // Alanı olmayan grupta önceki formun kaydı kalırsa sayfa değişmiş sayılır.
  else baselines.delete("setupForm");
  setupPreview(g.id,inputs.read);
  const extra=[];
  for(const list of g.items){
    const box=item("article","","deskCard");
    box.append(group("headline",item("h2",list.title),press("+ Ekle",()=>held()||ask({title:list.title,fields:list.fields,lists:setupData.lists,ok:"Ekle",preview:setupShows(g.id,list.id)&&{kind:"setup",group:g.id,name:list.id}},values=>setupAct({op:"add",name:list.id,values})),"primary")));
    box.append(...(list.rows.length?list.rows.map(([id,name,detail])=>group("caseLine",group("grow",item("strong",name),item("small",detail)),press("Kaldır",()=>held()||ask({title:name+" kaldırılsın mı?",text:detail,ok:"Kaldır",danger:true},()=>setupAct({op:"remove",name:list.id,id})),"small"))):[empty(list.empty)]));
    extra.push(box);
  }
  if(g.actions.length){
    const box=item("article","","deskCard");
    box.append(item("h2","İşlemler"),...g.actions.map(a=>group("caseLine",group("grow",item("strong",a.title),item("small",a.hint)),press("Başlat",()=>held()||ask({title:a.title,text:a.hint,fields:a.fields,lists:setupData.lists,ok:"Başlat",preview:setupShows(g.id,a.id)&&{kind:"setup",group:g.id,name:a.id}},values=>setupAct({op:"run",name:a.id,values})),"small"))));
    extra.push(box);
  }
  el("setupExtra").replaceChildren(...extra);
}
// Kurulum bölümlerinin listesine döner.
// Kullandığı: app.js show.
el("setupBack").onclick=()=>show("setup");

// Genel arama: sayfalar, ayarlar, hızlı işlemler ve üyeler
// Hızlı aramayı temizleyip açar. Ayarlar henüz yüklenmediyse arka planda ister.
// Çağıran: app.js sayfa açılışı, #finderOpen.onclick, sayfa açılışı.
// Kullandığı: call, drawFinder.
function openFinder(){
  if(!session)return;
  el("finderQuery").value="";
  el("finderQuery").placeholder=staff?"Üye, işlem veya sayfa":"Üye, ayar, işlem veya sayfa";
  drawFinder([]);
  el("finder").showModal();
  el("finderQuery").focus();
  if(!setupData&&!staff)call("setup",{quiet:true}).then(r=>{setupData??=r.setup;if(el("finder").open)drawFinder([]);}).catch(()=>{});
}
// Üye, işlem, ayar ve sayfa sonuçlarını tek listede çizer.
// Çağıran: openFinder, #finderQuery.oninput.
// Kullandığı: app.js pageName, app.js show, app.js lower, icons.js mark, press, group ve 4 yer
// daha.
function drawFinder(members){
  // Metnin arama sözcüğünü içerip içermediğini Türkçe harflere göre bakar.
  // Çağıran: drawFinder.
  // Kullandığı: app.js lower.
  const q=lower(el("finderQuery").value.trim()),match=text=>lower(text).includes(q);
  // Arama penceresini kapatıp seçilen işi başlatır.
  // Çağıran: entry, drawFinder.
  const run=act=>()=>{el("finder").close();act();};
  // Sonucu simge, başlık ve açıklamayla düğmeye çevirir.
  // Çağıran: drawFinder.
  // Kullandığı: icons.js mark, press, group, run.
  const entry=(icon,title,detail,act)=>{const b=press("",run(act),"memberRow");b.append(mark(icon,"face"),group("grow",item("strong",title),item("small",detail)));return b;};
  const pages=navButtons().filter(b=>!b.hidden).map(b=>[pageName(b),pageHints[b.dataset.page]||"",()=>show(b.dataset.page)]).filter(([a,b])=>match(a+" "+b));
  const settings=(setupData?.groups||[]).filter(g=>match([g.title,g.hint,...g.fields.map(f=>f.label),...g.items.map(i=>i.title),...g.actions.map(a=>a.title)].join(" ")));
  const quick=(staff?staffQuick:quickList).filter(([,title,words])=>match(title+" "+words));
  // Sonuç varsa bölüm başlığını ekler, boş bölümü göstermez.
  // Çağıran: drawFinder.
  const section=(title,rows)=>rows.length?[item("h3",title),...rows]:[];
  el("finderRows").replaceChildren(
    ...section("Üyeler",members.map(m=>memberRow(m,run(()=>openMember(m.id))))),
    ...section("Hızlı işlemler",quick.map(([icon,title,words,act])=>entry(icon,title,words,act)).slice(q?0:1)),
    ...section("Ayarlar",q?settings.slice(0,8).map(g=>entry(g.icon,g.title,g.hint,()=>openSetup(g.id))):[]),
    ...section("Sayfalar",q?pages.slice(0,8).map(([title,hint,act])=>entry("↗",title,hint,act)):[]));
  if(!el("finderRows").childElementCount)el("finderRows").replaceChildren(empty("Sonuç yok."));
}
// Yerel sonuçları hemen gösterir, en az iki harften sonra üyeleri de sunucuda arar.
// Kullandığı: call, drawFinder.
el("finderQuery").oninput=()=>{
  clearTimeout(finderWait);
  const run=++finderRun,q=el("finderQuery").value.trim().slice(0,64);
  drawFinder([]);
  if(q.length<2)return;
  finderWait=setTimeout(async()=>{
    try{
      const {members}=await call("members",{q,filter:"all",quiet:true});
      if(run===finderRun&&el("finder").open)drawFinder(members.rows.slice(0,8));
    }catch{/* Sayfa ve ayar sonuçları görünmeye devam eder. */}
  },200);
};
// Sonuçlarda ok tuşlarıyla gezinmeyi ve Enter ile ilk sonucu açmayı sağlar.
el("finder").onkeydown=e=>{
  const rows=[...el("finderRows").querySelectorAll("button")],at=rows.indexOf(document.activeElement);
  if(e.key==="ArrowDown"||e.key==="ArrowUp"){
    e.preventDefault();
    const next=at+(e.key==="ArrowDown"?1:-1);
    (rows[next]||(next<0?el("finderQuery"):rows.at(-1)))?.focus();
  }else if(e.key==="Enter"&&e.target===el("finderQuery")){e.preventDefault();rows[0]?.click();}
};
