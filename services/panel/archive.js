// Ceza merkezi, log araması ve yayın takvimi.
// Sunucu bu dosyayı app.js sonuna ekler. item, el, show, call ve ask oradan gelir.
const TSI=10800,CSV_PAGES=50,WAIT_SHOWN=4;
const calKinds={announce:["megaphone","Duyuru"],design:["design","Kart"],draw:["gift","Çekiliş bitişi"],event:["calendar","Etkinlik"]};
const weekDays=["Pzt","Sal","Çar","Per","Cum","Cmt","Paz"];
let caseWait=null,caseRun=0,casePage=0,casePick="",logWait=null,logRun=0,logPage=0,calData=null,calMonth=null,calPick=null;

// Tarih kutusundaki günü Türkiye saatine göre saniyeye çevirir. Bitiş günü aramaya dahil kalsın diye
// ertesi günün başı verilir.
// Çağıran: caseQuery, logQuery.
const daySecond=(id,next=0)=>el(id).value?Date.parse(el(id).value+"T00:00:00+03:00")/1000+next*86400:0;
// Türkiye saatiyle yazılan tarih ve saati saniyeye çevirir.
// Çağıran: app.js #announce.onsubmit, planField kullanan pencereler.
const readMoment=text=>Math.floor(Date.parse(String(text).slice(0,16)+":00+03:00")/1000);
// Saniyeyi tarih kutusunun beklediği Türkiye saatine çevirir.
// Çağıran: calLine, startAnnounce, design.js #designPlan.onclick.
const writeMoment=at=>new Date((at+TSI)*1000).toISOString().slice(0,16);
const planField={key:"due",label:"Yayın zamanı · TSİ",kind:"moment",required:true,hint:"En fazla 30 gün sonrası seçilebilir."};
// Zamanın Türkiye saatine göre kaçıncı gün olduğunu bulur.
// Çağıran: drawCalendar, drawCalendarDay, startAnnounce, loadCalendar, #calToday.onclick.
const dayOf=at=>Math.floor((at+TSI)/86400);

// Ceza merkezi
// Süzgeçlerin değerini isteğe çevirir.
// Çağıran: loadCases.
// Kullandığı: daySecond.
const caseQuery=()=>({q:el("caseQuery").value.trim(),who:casePick,kind:el("caseKind").value,start:daySecond("caseFrom"),end:daySecond("caseTo",1)});
// Cezaları süzgece göre yükler. more verilirse sonraki sayfayı listenin sonuna ekler.
// Çağıran: manage.js loadParts, manage.js paintLive, manage.js memberAct ve süzgeç olayları.
// Kullandığı: manage.js call, caseQuery, caseRow, manage.js empty.
async function loadCases(more=false){
  const run=++caseRun,page=more?casePage+1:0;
  const {cases}=await call("cases",{...caseQuery(),page});
  if(run!==caseRun)return;
  casePage=page;
  const box=el("caseRows");
  if(!more){
    const kind=el("caseKind").value;
    el("caseKind").replaceChildren(...cases.kinds.map(([key,title])=>new Option(title,key)));
    el("caseKind").value=kind;
    el("caseWho").hidden=cases.own;
    el("caseWho").replaceChildren(new Option("Bütün yetkililer",""),...cases.actors.map(([id,name])=>new Option(name,id)));
    if(casePick&&!cases.actors.some(([id])=>id===casePick))el("caseWho").append(new Option("Seçilen yetkili",casePick));
    el("caseWho").value=casePick;
    drawWaiting(cases.waiting);
    box.replaceChildren();
  }
  box.append(...cases.rows.map(caseRow));
  if(!box.childElementCount)box.append(empty("Bu süzgece uyan kayıt yok."));
  const shown=page*cases.size+cases.rows.length;
  el("caseInfo").textContent=(cases.own?"Yalnızca senin işlemlerin · ":"")+number.format(cases.total)+" kayıt"+(cases.total>shown?" · ilk "+number.format(shown)+" kayıt gösteriliyor":"");
  el("caseMore").hidden=shown>=cases.total;
}
// Karar düğmelerini kurar. Her karar, üyeye gidecek bilgiyi anlatan bir onaydan geçer.
// Çağıran: caseRow, drawWaiting.
// Kullandığı: manage.js press, manage.js ask, manage.js memberAct.
function caseActs(c){
  const texts={
    "doğrula":["İhlali doğrula","İhlal doğrulansın mı?","Kayıt üyenin ihlal sayısına eklenir."],
    "iptal":["Kaydı iptal et","Kayıt iptal edilsin mi?","İhlal sayılmaz. Uygulanmış kısıtlama ayrıca kaldırılmaz."],
    "itirazı-reddet":["İtirazı reddet","İtiraz reddedilsin mi?","Kayıt geçerli kalır."]
  };
  const acts=c.decisions.map((decision,at)=>{
    const [label,title,text]=texts[decision];
    return press(label,()=>ask({title,text:c.name+" · #"+c.id+" · "+text+" Karar üyeye özel mesajla bildirilir.",ok:label},()=>memberAct("review",{member:c.target,case:c.id,decision})),at||c.status==="Tamamlandı"&&!c.appealed?"small":"small primary");
  });
  if(c.revoke)acts.push(press("Uyarıyı sil",()=>ask({title:"#"+c.id+" numaralı uyarı silinsin mi?",text:c.name+" · Kayıt geçmişte İptal edildi olarak kalır.",ok:"Uyarıyı sil"},()=>memberAct("revoke",{member:c.target,case:c.id})),"small"));
  return acts;
}
// Tek kaydı üye, işlem, sebep ve yetkiliyle satıra çizer.
// Çağıran: loadCases.
// Kullandığı: caseActs, manage.js group, manage.js memberLink, manage.js photo, manage.js tag,
// manage.js when, app.js link.
function caseRow(c){
  const tone={ban:"bad",kick:"bad",timeout:"warn",warn:"warn",content:"warn"}[c.kind]||"";
  return group("caseLine caseEntry",photo(c.avatar,c.name),
    group("grow",memberLink(c.target,c.name),item("p",c.reason),item("small","#"+c.id+" · "+c.actor+" · "+when(c.created))),
    group("pills",tag(c.action,tone),c.status!=="Tamamlandı"&&tag(c.status),c.appealed&&tag("İtiraz var","warn")),
    group("deskActs",...caseActs(c),c.url&&link("Mesaj ↗",c.url)));
}
// Karar bekleyen içerik incelemelerini ve itirazları sayfanın üstünde kart olarak gösterir. Uzun
// liste asıl kayıtları aşağı itmesin diye kalanı düğmeyle açılır.
// Çağıran: loadCases, drawWaiting.
// Kullandığı: caseActs, manage.js group, manage.js memberLink, manage.js photo, manage.js tag,
// manage.js ago, app.js link.
function drawWaiting(rows,all=spotted?.page==="cases"){
  el("caseWaiting").replaceChildren(...rows.slice(0,all?rows.length:WAIT_SHOWN).map(c=>{
    const card=item("article","","deskCard");
    card.append(...[group("caseLine",photo(c.avatar,c.name),group("grow",memberLink(c.target,c.name),item("small","#"+c.id+" · "+ago(c.created))),tag(c.appealed?"İtiraz":"İnceleme",c.appealed?"bad":"warn")),
      c.claimed&&group("pills",tag("İlgilenen "+c.claimed)),item("p",c.reason),group("deskActs",...caseActs(c),claimFrom("case",c.id,c.claimed),c.url&&link("Mesajı aç ↗",c.url))].filter(Boolean));
    card.dataset.ref=c.id;
    return card;
  }),...(all||rows.length<=WAIT_SHOWN?[]:[press("Bekleyen diğer "+(rows.length-WAIT_SHOWN)+" kaydı göster",()=>drawWaiting(rows,true),"more")]));
  paintSpot("cases");
}
// Yazma durunca aramayı başlatır.
// Kullandığı: manage.js guard, loadCases.
el("caseQuery").oninput=()=>{clearTimeout(caseWait);caseWait=setTimeout(()=>guard(loadCases()),300);};
for(const id of ["caseKind","caseFrom","caseTo"])el(id).onchange=()=>guard(loadCases());
// Seçilen yetkilinin kayıtlarını getirir.
// Kullandığı: manage.js guard, loadCases.
el("caseWho").onchange=()=>{casePick=el("caseWho").value;guard(loadCases());};
// Bütün süzgeçleri boşaltıp listeyi baştan yükler.
// Kullandığı: manage.js guard, clearCases, loadCases.
el("caseClear").onclick=()=>{clearCases();guard(loadCases());};
// Sonraki sayfayı ekler.
// Kullandığı: manage.js guard, loadCases.
el("caseMore").onclick=()=>guard(loadCases(true));
// Ceza süzgeçlerini ilk hâline getirir.
// Çağıran: #caseClear.onclick, resetArchive, staff.js loadStaffHome.
function clearCases(){casePick="";for(const id of ["caseQuery","caseWho","caseKind","caseFrom","caseTo"])el(id).value="";}

// Log araması
// Log süzgeçlerini isteğe çevirir.
// Çağıran: loadLogs, #logCsv.onclick.
// Kullandığı: daySecond.
const logQuery=()=>({q:el("logQuery").value.trim(),kind:el("logKind").value,state:el("logState").value,start:daySecond("logFrom"),end:daySecond("logTo",1)});
// Son yedi günün loglarını süzgece göre yükler. more verilirse sonraki sayfayı ekler.
// Çağıran: manage.js loadParts, logLine ve süzgeç olayları.
// Kullandığı: manage.js call, logQuery, logLine, manage.js empty.
async function loadLogs(more=false){
  const run=++logRun,page=more?logPage+1:0;
  const {logs}=await call("logs",{...logQuery(),page});
  if(run!==logRun)return;
  logPage=page;
  const kind=el("logKind").value,box=el("logRows");
  el("logKind").replaceChildren(new Option("Tüm türler",""),...logs.kinds.map(([key,title])=>new Option(title,key)));
  el("logKind").value=kind;
  if(!more)box.replaceChildren();
  box.append(...logs.rows.map(logLine));
  if(!box.childElementCount)box.append(empty("Bu süzgece uyan kayıt yok."));
  const shown=page*logs.size+logs.rows.length;
  el("logInfo").textContent=number.format(logs.total)+" kayıt"+(logs.total>shown?" · ilk "+number.format(shown)+" kayıt gösteriliyor":"")+" · Son 7 gün"+(logs.texts?"":" · Mesaj metni kaydı kapalı, arama metinlere bakmaz");
  el("logMore").hidden=shown>=logs.total;
}
// Log kaydını kişileri, mesaj metni ve inceleme notuyla çizer.
// Çağıran: loadLogs.
// Kullandığı: manage.js call, manage.js ask, manage.js press, manage.js group, manage.js when,
// app.js link ve 2 yer daha.
function logLine(r){
  const box=item("div","","eventLine");
  box.append(item("strong",r.title||r.kind),item("small",r.kind+(r.room?" · #"+r.room:"")+" · "+when(r.at)));
  if(r.text)box.append(item("blockquote",r.text,"logText"));
  const note=item("p",r.note),check=press(r.note?"İncelendi":"İncele",()=>ask({title:"Kaydı incele",text:r.note?"İncelemeyi kaldırmak için notu boş bırak.":"Notu yalnızca sen görürsün.",fields:[{key:"note",label:"Kurucu notu",kind:"area",low:r.note?0:1,high:200,required:!r.note}],values:{note:r.note},ok:"Kaydet"},async v=>{
    const {reviewed}=await call("reviewLog",{message:r.id,note:v.note});
    r.note=note.textContent=reviewed[1];
    note.hidden=!r.note;
    check.textContent=r.note?"İncelendi":"İncele";
    return r.note?"Kayıt incelendi.":"İnceleme kaldırıldı.";
  }));
  note.hidden=!r.note;
  // Kişinin adına basınca onunla ilgili bütün logları arar.
  // Çağıran: logLine.
  // Kullandığı: manage.js press, manage.js guard, loadLogs.
  const person=(label,who)=>who&&press(label+" · "+who[1],()=>{el("logQuery").value=who[0];guard(loadLogs());},"small");
  box.append(group("deskActs",person("İşlemi yapan",r.actor),person("Üye",r.subject),r.subject&&press("Üye kartı",()=>openMember(r.subject[0]),"small"),check,link("Kaydı aç ↗",r.url)),note);
  return box;
}
// Yazma durunca log aramasını başlatır.
// Kullandığı: manage.js guard, loadLogs.
el("logQuery").oninput=()=>{clearTimeout(logWait);logWait=setTimeout(()=>guard(loadLogs()),300);};
for(const id of ["logKind","logState","logFrom","logTo"])el(id).onchange=()=>guard(loadLogs());
// Sonraki sayfayı ekler.
// Kullandığı: manage.js guard, loadLogs.
el("logMore").onclick=()=>guard(loadLogs(true));
// Süzgece uyan bütün logları sayfa sayfa toplayıp CSV olarak indirir. Hücre başındaki işaretleri
// değiştirerek tablo programında formül çalışmasını önler.
// Kullandığı: manage.js call, manage.js say, manage.js failed, logQuery, app.js downloadFile.
el("logCsv").onclick=async()=>{
  const button=el("logCsv"),query=logQuery(),rows=[];
  button.disabled=true;
  try{
    let total=1;
    for(let page=0;page<CSV_PAGES&&rows.length<total;page++){
      const {logs}=await call("logs",{...query,page});
      total=logs.total;
      if(!logs.rows.length)break;
      rows.push(...logs.rows);
    }
    const cells=rows.map(r=>[new Date(r.at*1000).toISOString(),r.kind,r.title,r.actor?.[1]||"",r.subject?.[1]||"",r.text,r.note,r.url]);
    downloadFile("loglar.csv","\ufeffTarih;Tür;Başlık;Yetkili;Üye;Mesaj;Not;Kart\r\n"+cells.map(line=>line.map(v=>'"'+String(v).replace(/^[=+@\t\r-]/,"'$&").replaceAll('"','""')+'"').join(";")).join("\r\n"),"text/csv");
    say(number.format(rows.length)+" kayıt indirildi."+(rows.length<total?" Kalanı için tarih aralığını daralt.":""));
  }catch(err){failed(err);}
  finally{button.disabled=false;}
};

// Yayın takvimi
// Bekleyen yayınları alır. İlk açılışta bugünün ayını gösterir.
// Çağıran: manage.js loadParts, manage.js deskAct, app.js request, calLine.
// Kullandığı: manage.js call, dayOf, drawCalendar.
async function loadCalendar(){
  calData=(await call("calendar")).calendar;
  calPick??=dayOf(Date.now()/1000);
  calMonth??=new Date(calPick*86400000).toISOString().slice(0,7);
  drawCalendar();
}
// Duyuru metnini tek satırlık düz başlığa çevirir.
// Çağıran: drawCalendar, calLine.
const calTitle=text=>text.replaceAll("**","").replaceAll("\n"," · ").slice(0,160);
// Ayın günlerini, her günün yayınlarını ve renk açıklamasını çizer.
// Çağıran: loadCalendar, turnMonth, #calToday.onclick.
// Kullandığı: dayOf, drawCalendarDay, icons.js glyph, manage.js group, manage.js press.
function drawCalendar(){
  const first=Date.parse(calMonth+"-01T00:00:00Z")/86400000,date=new Date(first*86400000);
  // 1 Ocak 1970 perşembedir, hafta pazartesi başlar.
  const lead=(first+3)%7,days=new Date(Date.UTC(date.getUTCFullYear(),date.getUTCMonth()+1,0)).getUTCDate();
  el("calTitle").textContent=date.toLocaleDateString("tr-TR",{month:"long",year:"numeric",timeZone:"UTC"});
  const today=dayOf(Date.now()/1000),cells=weekDays.map(name=>item("span",name,"calName"));
  for(let day=first-lead;day<first+days||(day-first+lead)%7;day++){
    const items=calData.items.filter(i=>dayOf(i.at)===day),label=new Date(day*86400000);
    const cell=press("",()=>{calPick=day;drawCalendar();},"calCell");
    cell.append(item("span",String(label.getUTCDate()),"calNumber"),...items.slice(0,3).map(i=>{const chip=item("span","","calChip");chip.dataset.kind=i.kind;chip.append(glyph(calKinds[i.kind][0]),item("span",calTitle(i.title)));return chip;}));
    if(items.length>3)cell.append(item("small","+"+(items.length-3)+" daha"));
    cell.classList.toggle("outside",day<first||day>=first+days);
    cell.classList.toggle("today",day===today);
    cell.setAttribute("aria-pressed",String(day===calPick));
    cell.setAttribute("aria-label",label.toLocaleDateString("tr-TR",{day:"numeric",month:"long",weekday:"long",timeZone:"UTC"})+(items.length?" · "+items.length+" kayıt":""));
    cells.push(cell);
  }
  el("calGrid").replaceChildren(...cells);
  el("calLegend").replaceChildren(...Object.entries(calKinds).map(([kind,[icon,title]])=>{const chip=item("span","","calChip");chip.dataset.kind=kind;chip.append(glyph(icon),item("span",title));return chip;}));
  drawCalendarDay();
}
// Seçilen günün kayıtlarını, boşsa sıradaki beş yayını listeler.
// Çağıran: drawCalendar.
// Kullandığı: dayOf, calLine, manage.js empty.
function drawCalendarDay(){
  const items=calData.items.filter(i=>dayOf(i.at)===calPick),next=calData.items.filter(i=>i.at*1000>Date.now()).slice(0,5);
  el("calDay").textContent=new Date(calPick*86400000).toLocaleDateString("tr-TR",{day:"numeric",month:"long",weekday:"long",timeZone:"UTC"});
  el("calRows").replaceChildren(...(items.length?items.map(calLine):[empty("Bu gün için plan yok."),...(next.length?[item("h3","Sıradakiler"),...next.map(calLine)]:[])]));
}
// Takvim kaydını zamanı, kanalı ve yapılabilecek işlemlerle çizer. Çekiliş kendi sayfasında,
// Discord etkinliği Discord'da yönetilir.
// Çağıran: drawCalendarDay.
// Kullandığı: manage.js call, manage.js ask, manage.js press, manage.js group, manage.js when,
// loadCalendar ve 4 yer daha.
function calLine(i){
  // Yayını değiştirir ve takvimi yeniler.
  // Çağıran: calLine.
  // Kullandığı: manage.js call, loadCalendar.
  const act=async(op,more={})=>{const {note}=await call("calendarAct",{op,kind:i.kind,id:i.id,...more});await loadCalendar();return note;};
  const icon=item("span","","calIcon"),title=calTitle(i.title);
  icon.dataset.kind=i.kind;icon.append(glyph(calKinds[i.kind][0]));
  return group("caseLine calLine",icon,
    group("grow",item("strong",title),item("small",[calKinds[i.kind][1],when(i.at),i.room&&"#"+i.room,i.starts&&"başlangıç "+when(i.starts),i.by&&"açan "+i.by].filter(Boolean).join(" · "))),
    group("deskActs",
      i.editable&&press("Zamanı değiştir",()=>ask({title:"Yayın zamanını değiştir",text:title,fields:[planField],values:{due:writeMoment(i.at)},ok:"Kaydet"},v=>act("move",{due:readMoment(v.due)})),"small"),
      i.editable&&press("İptal et",()=>ask({title:"Yayın iptal edilsin mi?",text:title,ok:"Yayını iptal et",danger:true},()=>act("cancel")),"small"),
      i.kind==="draw"&&press("Çekilişi yönet",()=>show("draws"),"small"),
      i.url&&link("Aç ↗",i.url)));
}
// Takvimi önceki veya sonraki aya götürür.
// Çağıran: #calPrev.onclick, #calNext.onclick.
// Kullandığı: drawCalendar.
function turnMonth(step){
  if(!calData)return;
  const [year,month]=calMonth.split("-").map(Number);
  calMonth=new Date(Date.UTC(year,month-1+step,1)).toISOString().slice(0,7);
  drawCalendar();
}
// Önceki ayı gösterir.
// Kullandığı: turnMonth.
el("calPrev").onclick=()=>turnMonth(-1);
// Sonraki ayı gösterir.
// Kullandığı: turnMonth.
el("calNext").onclick=()=>turnMonth(1);
// Bugünü seçip ayını gösterir.
// Kullandığı: dayOf, drawCalendar.
el("calToday").onclick=()=>{
  if(!calData)return;
  calPick=dayOf(Date.now()/1000);
  calMonth=new Date(calPick*86400000).toISOString().slice(0,7);
  drawCalendar();
};
// Duyuru formuna götürür. Seçilen gün ilerideyse saat kutusunu o günün akşamıyla doldurur.
// Çağıran: #calAnnounce.onclick.
// Kullandığı: dayOf, writeMoment.
function startAnnounce(){
  if(!el("due").value&&calPick>dayOf(Date.now()/1000))el("due").value=writeMoment(calPick*86400+20*3600-TSI);
  el("announceBox").scrollIntoView({block:"start"});
  el("body").focus({preventScroll:true});
}
el("calAnnounce").onclick=startAnnounce;
// Mesaj tasarımcısını açar. Kart oradan ileri tarihe planlanır.
// Kullandığı: app.js show.
el("calDesign").onclick=()=>show("designer");
// Çekiliş penceresini açar.
// Kullandığı: manage.js newDraw.
el("calDraw").onclick=()=>newDraw();
// Etkinlik penceresini açar.
// Kullandığı: manage.js composer.
el("calEvent").onclick=()=>composer("event");

// Oturum kapanınca ceza, log ve takvim verisini siler.
// Çağıran: manage.js resetManage.
// Kullandığı: clearCases.
function resetArchive(){
  clearTimeout(caseWait);clearTimeout(logWait);
  caseRun++;logRun++;casePage=logPage=0;
  calData=calMonth=calPick=null;
  clearCases();
  for(const id of ["logQuery","logState","logFrom","logTo"])el(id).value="";
  for(const id of ["caseWaiting","caseRows","caseInfo","caseWho","caseKind","logRows","logInfo","logKind","calTitle","calGrid","calLegend","calDay","calRows"])el(id).replaceChildren();
  el("caseMore").hidden=el("logMore").hidden=true;
}
