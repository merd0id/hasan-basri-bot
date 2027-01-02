// İş kuyruğu ve Ekip sayfası. Kurucu, yönetici ve moderatör aynı ekranı kullanır.
// Sunucu bu dosyayı app.js sonuna ekler. Hangi işin görüneceğine ve sahibine sunucu karar verir.
const workFilters=[["all","Tümü",()=>true],["free","Sahipsiz",w=>!w.owner&&!w.waiting],["mine","Bende",w=>w.mine],["late","Geciken",w=>w.late]];
let workData=null,workKind="all",teamData=null,spotted=null;

// Kuyruğu sunucudan alır ve sayfayı çizer.
// Çağıran: manage.js loadParts, manage.js paintLive, staff.js paintStaffLive, workAct.
// Kullandığı: manage.js call, drawWork.
async function loadWork(quiet=false){
  workData=(await call("work",{quiet})).work;
  drawWork();
}
// İşin sahibini değiştirir ve açık listeleri yeniler.
// Çağıran: claimWork, releaseWork, giveWork, claimFrom.
// Kullandığı: manage.js call, manage.js guard, loadWork, manage.js loadDesk, archive.js loadCases.
async function workAct(op,w,extra={}){
  const {note}=await call("workAct",{op,kind:w.kind,ref:w.ref,...extra});
  if(!el("work").hidden)guard(loadWork(true));
  if(!el("cases").hidden)guard(loadCases());
  for(const view of ["reports","applications","tickets"])if(!el(view).hidden)guard(loadDesk(view,true));
  return note;
}
// İşi üstlenir. Başkasının işini almadan önce sorar.
// Çağıran: workRow, #work tuşları.
// Kullandığı: manage.js ask, manage.js guard, manage.js say, workAct.
function claimWork(w){
  if(w.mine)return;
  if(!w.owner)return guard(workAct("claim",w).then(say));
  if(!workData.manage)return say("Bu işle "+w.owner+" ilgileniyor.");
  ask({title:"İşi devral",text:"Bu işle "+w.owner+" ilgileniyor. Devralırsan iş senin üstüne geçer.",ok:"Devral"},()=>workAct("claim",w,{take:true}));
}
// Kişinin işini sıraya geri koyar. Yönetici başkasının işini de boşa çıkarabilir.
// Çağıran: workRow, #work tuşları.
// Kullandığı: manage.js ask, manage.js guard, manage.js say, workAct.
function releaseWork(w){
  if(w.mine)return guard(workAct("release",w).then(say));
  if(w.owner&&workData.manage)ask({title:"İş sıraya dönsün mü?",text:"Bu işle "+w.owner+" ilgileniyor.",ok:"Sıraya koy"},()=>workAct("release",w));
}
// İşi başka yetkiliye verir.
// Çağıran: workRow.
// Kullandığı: manage.js ask, workAct.
const giveWork=w=>ask({title:"İşi devret",text:w.label+" · "+w.title,fields:[{key:"member",label:"Yetkili",kind:"choice",options:workData.staff}],ok:"Devret"},v=>workAct("give",w,v));
// Bildirim veya kayıt kartındaki Üstlen düğmesini kurar. Sahibi olan işte düğme çizilmez.
// Çağıran: manage.js drawReports, archive.js drawWaiting.
// Kullandığı: manage.js press, manage.js guard, manage.js say, workAct.
const claimFrom=(kind,ref,owner)=>owner?null:press("Üstlen",()=>guard(workAct("claim",{kind,ref:String(ref)}).then(say)));
// İşi kendi sayfasında açar ve kartını gösterir. Talep doğrudan görüşme penceresinde açılır.
// Çağıran: workLine, drawWork.
// Kullandığı: app.js show, staff.js openFromHome.
async function openWork(w){
  if(w.kind==="ticket")return openFromHome(w.ref);
  spotted={page:w.page,ref:w.ref,end:Date.now()+4000};
  show(w.page);
}
// Kuyruktan açılan işin kartını bulup öne çıkarır. Liste yeniden çizilirse işareti geri koyar.
// Çağıran: manage.js loadDesk, archive.js drawWaiting.
// Kullandığı: manage.js say.
function paintSpot(page){
  if(spotted?.page!==page||Date.now()>spotted.end)return;
  const card=el(page).querySelector('[data-ref="'+CSS.escape(spotted.ref)+'"]');
  if(!card){spotted=null;return say("Bu iş sonuçlanmış.");}
  card.classList.add("spot");
  if(spotted.seen)return;
  spotted.seen=true;
  card.scrollIntoView({block:"center"});
}
// İşin başlığını, üyesini ve süresini açma düğmesi olarak kurar.
// Çağıran: workRow, staff.js loadStaffHome.
// Kullandığı: manage.js press, manage.js group, manage.js ago, manage.js tag, icons.js glyph,
// manage.js guard, openWork.
function workLine(w){
  const button=press("",()=>guard(openWork(w)),"memberRow workLine"),sign=item("span","","face workIcon");
  sign.append(glyph(w.icon));
  button.append(sign,group("grow",item("strong",w.title),item("small",w.label+(w.kind==="ticket"?"":" · "+w.detail)+" · "+w.name+" · "+ago(w.created))),
    group("pills",w.late&&tag("Gecikti","bad"),w.priority&&tag("Öncelikli","warn"),...w.tags.map(text=>tag(text)),w.waiting&&tag(w.kind==="ticket"?"Yanıtlandı":"Üye bekleniyor","good"),w.owner&&tag(w.mine?"Sende":w.owner)));
  return button;
}
// Kuyruk satırına sahiplik düğmelerini ekler.
// Çağıran: drawWork.
// Kullandığı: workLine, claimWork, releaseWork, giveWork.
function workRow(w){
  const manage=workData.manage,row=group("workRow",workLine(w),group("deskActs",
    !w.owner&&press("Üstlen",()=>claimWork(w),"small primary"),
    w.owner&&!w.mine&&manage&&press("Devral",()=>claimWork(w),"small"),
    w.mine&&press("Bırak",()=>releaseWork(w),"small"),
    (w.mine||manage)&&workData.staff.length>0&&press("Devret",()=>giveWork(w),"small")));
  row.dataset.key=w.kind+":"+w.ref;
  return row;
}
// Süzgeci, satırları ve boş durumu çizer. Yenilemede klavye odağı aynı satırda kalır.
// Çağıran: loadWork.
// Kullandığı: manage.js press, manage.js empty, workRow.
function drawWork(){
  const held=document.activeElement?.closest("#workRows .workRow"),key=held?.dataset.key,at=held?[...el("workRows").children].indexOf(held):0;
  el("workFilters").replaceChildren(...workFilters.map(([id,title,test])=>{
    const n=workData.rows.filter(test).length,button=press(title+(n?" "+n:""),()=>{workKind=id;drawWork();});
    button.setAttribute("aria-pressed",String(workKind===id));
    return button;
  }));
  const rows=workData.rows.filter(workFilters.find(([id])=>id===workKind)[2]);
  el("workRows").replaceChildren(...rows.map(workRow));
  el("workInfo").textContent=workData.total>workData.rows.length?"Sıradaki ilk "+workData.rows.length+" iş gösteriliyor. Toplam "+number.format(workData.total)+" iş var.":"";
  if(!rows.length)el("workRows").replaceChildren(empty(workKind==="all"?"Bekleyen iş yok.":"Bu süzgece uyan iş yok."));
  if(!held)return;
  const all=[...el("workRows").querySelectorAll(".workRow")];
  (all.find(row=>row.dataset.key===key)||all[Math.min(at,all.length-1)])?.querySelector("button").focus();
}
// Kuyrukta klavyeyle gezinmeyi sağlar. Yazı alanında veya pencere açıkken çalışmaz.
// Kullandığı: claimWork, releaseWork.
window.addEventListener("keydown",e=>{
  if(!session||!workData||el("work").hidden||e.ctrlKey||e.metaKey||e.altKey||document.querySelector("dialog[open]")||e.target.closest("input,select,textarea"))return;
  const key=e.key.toLocaleLowerCase("en"),rows=[...el("workRows").querySelectorAll(".workRow")];
  const at=rows.indexOf(document.activeElement?.closest(".workRow"));
  const step={j:1,arrowdown:1,k:-1,arrowup:-1}[key];
  if(step){
    if(!rows.length)return;
    e.preventDefault();
    rows[Math.max(0,Math.min(rows.length-1,at+step))].querySelector("button").focus();
    return;
  }
  const w=at<0?null:workData.rows.find(row=>row.kind+":"+row.ref===rows[at].dataset.key);
  if(!w)return;
  if(key==="u"){e.preventDefault();claimWork(w);}
  if(key==="b"){e.preventDefault();releaseWork(w);}
});

// Ekip
// İzinleri, notları ve yetkiye göre ekip tablosunu yükler.
// Çağıran: manage.js loadParts, teamAct, staff.js paintStaffLive, manage.js paintLive.
// Kullandığı: manage.js call, drawTeam.
async function loadTeam(quiet=false){
  teamData=(await call("team",{quiet})).team;
  drawTeam();
}
// Ekip işlemini yollar ve sayfayı yeniler.
// Çağıran: editLeave, handOver, leaveNote, drawTeam.
// Kullandığı: manage.js call, manage.js guard, loadTeam.
async function teamAct(op,data={}){
  const {note}=await call("teamAct",{op,...data});
  if(!el("team").hidden)guard(loadTeam(true));
  return note;
}
// Ekip listesi gereken formu hızlı aramadan da açabilmek için veriyi hazırlar.
// Çağıran: editLeave, handOver, leaveNote.
// Kullandığı: manage.js call.
const teamReady=async()=>teamData??=(await call("team",{quiet:true})).team;
// İzin tarihlerini sorar. Yönetici ve kurucu başkasının iznini de girebilir.
// Çağıran: drawTeam, #teamLeave.onclick, manage.js staffQuick.
// Kullandığı: manage.js ask, archive.js readMoment, archive.js writeMoment, teamReady, teamAct.
async function editLeave(row=null){
  const data=await teamReady(),now=Math.floor(Date.now()/1000);
  ask({title:"İzin gir",text:"İzin başlayınca üstündeki işler sıraya döner. Bu sürede kimse sana iş devredemez.",
    fields:[...(data.manage&&!row?[{key:"user",label:"Yetkili",kind:"choice",options:[["","Ben"],...data.staff]}]:[]),{key:"start",label:"Başlangıç · TSİ",kind:"moment",required:true},{key:"end",label:"Dönüş · TSİ",kind:"moment",required:true,hint:"En fazla 90 gün sonrası seçilebilir."},{key:"note",label:"Not",kind:"text",low:0,high:120,hint:"Bütün ekip görür."}],
    values:{start:writeMoment(row?.start||now),end:writeMoment(row?.end||now+86400),note:row?.note},ok:"Kaydet"},
  v=>teamAct("leave",{user:row?.user||v.user||"",start:readMoment(v.start),end:readMoment(v.end),note:v.note}));
}
// Kişinin bütün işlerini seçilen yetkiliye veya sıraya verir.
// Çağıran: #teamGive.onclick, manage.js staffQuick.
// Kullandığı: manage.js ask, teamReady, teamAct.
async function handOver(){
  const data=await teamReady();
  ask({title:"İşlerimi devret",text:"Seçtiğin kişinin bakamadığı işler sıraya döner.",fields:[{key:"target",label:"Kime",kind:"choice",options:[["","Sıraya dönsün"],...data.staff]},{key:"body",label:"Devir notu",kind:"area",low:0,high:500,hint:"Kimse seçilmezse notu bütün ekip görür."}],ok:"Devret"},v=>teamAct("handover",v));
}
// Ekibe veya tek kişiye not bırakır.
// Çağıran: #teamNote.onclick, manage.js staffQuick.
// Kullandığı: manage.js ask, teamReady, teamAct.
async function leaveNote(){
  const data=await teamReady();
  ask({title:"Not bırak",text:"Not 14 gün sonra silinir.",fields:[{key:"target",label:"Kime",kind:"choice",options:[["","Bütün ekip"],...data.staff]},{key:"body",label:"Not",kind:"area",low:1,high:500,required:true}],ok:"Bırak"},v=>teamAct("note",v));
}
// Saniyeyi dakika, saat veya gün olarak yazar.
// Çağıran: drawTeam, teamTable.
const span=n=>n==null?"—":n<3600?Math.max(1,Math.round(n/60))+" dk":n<86400?(n/3600).toLocaleString("tr-TR",{maximumFractionDigits:1})+" sa":(n/86400).toLocaleString("tr-TR",{maximumFractionDigits:1})+" gün";
// Ekip üyelerinin otuz günlük sayılarını ve üstündeki işleri tabloda gösterir.
// Çağıran: drawTeam.
// Kullandığı: manage.js press, manage.js group, manage.js photo, manage.js when, span.
function teamTable(rows,open){
  const table=item("table","","teamTable"),head=item("tr","");
  head.append(...["Yetkili","Üstünde","İlk yanıt","Ceza","Bildirim","Talep","Başvuru"].map(name=>{const th=item("th",name);th.scope="col";return th;}));
  table.append(head,...rows.map(r=>{
    const line=item("tr",""),who=item("td",""),button=press("",()=>open(r.id),"memberRow");
    button.append(photo(r.avatar,r.name),group("grow",item("strong",r.name),item("small",r.title+(r.away?" · izinli, dönüş "+when(r.away):""))));
    who.append(button);
    line.append(who,item("td",number.format(r.open)),item("td",span(r.reply)),...["punish","reports","tickets","applications"].map(key=>item("td",number.format(r[key]))));
    return line;
  }));
  return group("tableWrap",table);
}
// Ekip sayfasının özetini, tablosunu, izinlerini ve notlarını çizer.
// Çağıran: loadTeam.
// Kullandığı: staff.js panelBox, teamTable, span, manage.js ask, manage.js press, manage.js group,
// manage.js photo, manage.js tag, manage.js empty, editLeave, teamAct.
function drawTeam(){
  const t=teamData,s=t.stats;
  el("teamGive").disabled=!t.mine;
  el("teamStats").replaceChildren(...(s?[["Geciken iş",number.format(s.late)],["Sahipsiz iş",number.format(s.unclaimed)],["Ortalama ilk yanıt",span(s.reply)],["İzindeki yetkili",number.format(s.away)]].map(([label,value])=>{const box=group("metric",item("small",label),item("b",value));return box;}):[]));
  el("teamBoard").replaceChildren(...(t.team?[panelBox("İş dağılımı","Son 30 gün",teamTable(t.team,id=>{clearCases();casePick=id;show("cases");}))]:[]));
  el("teamLeaves").replaceChildren(...(t.leaves.length?t.leaves.map(l=>group("caseLine",photo(l.avatar,l.name),group("grow",item("strong",l.name),item("small",when(l.start)+" – "+when(l.end)+(l.note?" · "+l.note:""))),l.now&&tag("İzinde","warn"),
    l.editable&&group("deskActs",press("Değiştir",()=>guard(editLeave(l)),"small"),press("Bitir",()=>ask({title:l.name+" için izin bitsin mi?",text:"Yeniden iş devralabilir.",ok:"İzni bitir"},()=>teamAct("back",{user:l.user})),"small")))):[empty("Kayıtlı izin yok.")]));
  el("teamNotes").replaceChildren(...(t.notes.length?t.notes.map(n=>group("caseLine",group("grow",item("p",n.body),item("small",n.author+" → "+(n.target||"Bütün ekip")+" · "+when(n.created))),
    n.removable&&press("Kaldır",()=>guard(teamAct("done",{id:n.id}).then(say)),"small"))):[empty("Not yok.")]));
}
el("teamLeave").onclick=()=>guard(editLeave());
el("teamGive").onclick=()=>guard(handOver());
el("teamNote").onclick=()=>guard(leaveNote());
// Oturum kapanınca kuyruk ve ekip bilgisini temizler.
// Çağıran: manage.js resetManage.
function resetWork(){
  workData=teamData=spotted=null;
  workKind="all";
  for(const id of ["workFilters","workRows","workInfo","teamStats","teamBoard","teamLeaves","teamNotes"])el(id).replaceChildren();
}
