// İstatistikler sayfası. Sunucu bu dosyayı manage.js sonuna ekler. call, press, group ve empty oradan gelir.
const statPeriods=[["day","Gün"],["week","Hafta"],["month","Ay"],["year","Yıl"],["all","Tüm zamanlar"]];
const weekdays=["Pzt","Sal","Çar","Per","Cum","Cmt","Paz"];
let statAsk={period:"month",date:null,member:null},statData=null,statRun=0,statAll=false;

function statValue(n,unit){
  if(unit!=="time")return number.format(n);
  const h=Math.floor(n/3600),m=Math.floor(n/60)%60;
  return h?number.format(h)+" sa "+m+" dk":m||!n?m+" dk":n+" sn";
}
async function loadStats(){
  const run=++statRun;
  el("statBody").setAttribute("aria-busy","true");
  try{
    const {stats}=await call("stats",{period:statAsk.period,date:statAsk.date,...(statAsk.member?{member:statAsk.member}:{})});
    if(run!==statRun)return;
    statData=stats;statAll=false;
    drawStats();
  }catch(err){
    if(run===statRun&&session)el("statBody").replaceChildren(empty(err.message));
    throw err;
  }finally{if(run===statRun)el("statBody").removeAttribute("aria-busy");}
}
function statGo(change){
  hideTip();
  statAsk={...statAsk,...change};
  if("member" in change)window.scrollTo(0,0);
  guard(loadStats());
}
// Üye penceresinden veya sıralamadan ayrıntı sayfasını aç.
function openStats(id){
  if(held())return;
  statAsk={...statAsk,member:id};
  if(el("sheet").open)el("sheet").close();
  show("stats");
}
const statName=id=>statData.names[id]||id;
const statPerson=id=>press(statName(id),()=>statGo({member:id}),"plainLink");

// Ortak bilgi balonu. Fare, dokunma ve klavye odağında açılır.
function tipFor(node,text){node.dataset.tip=text;node.setAttribute("aria-label",text);return node;}
function showTip(target){
  const tip=el("statTip"),box=target.getBoundingClientRect();
  tip.textContent=target.dataset.tip;
  tip.hidden=false;
  const half=tip.offsetWidth/2,above=box.top-tip.offsetHeight-8;
  tip.style.left=Math.min(Math.max(box.left+box.width/2,half+8),document.documentElement.clientWidth-half-8)+"px";
  tip.style.top=(above>70?above:box.bottom+8)+"px";
}
function hideTip(){el("statTip").hidden=true;}
for(const type of ["pointerover","focusin"])el("statBody").addEventListener(type,e=>{const t=e.target.closest("[data-tip]");if(t)showTip(t);else hideTip();});
for(const type of ["pointerleave","focusout"])el("statBody").addEventListener(type,hideTip);
window.addEventListener("scroll",hideTip,{passive:true});

function statCard(title,note,...nodes){
  const card=item("article","","statCard");
  card.append(dress(item("h2",title)));
  if(note)card.append(item("p",note));
  card.append(...nodes.filter(Boolean));
  return card;
}
// Değere göre uzayan çubuklu satırlar. name düğme veya metin olabilir.
function statRows(rows,unit,note="Bu dönemde kayıt yok."){
  if(!rows.length)return empty(note);
  const peak=Math.max(...rows.map(r=>r.value)),list=item("ol","","statRows");
  list.append(...rows.map(({name,value,small},i)=>{
    const line=item("li",""),track=item("div","","statTrack"),fill=item("i","");
    fill.style.width=Math.max(1,100*value/peak)+"%";
    track.append(fill);
    const label=group("grow",typeof name==="string"?item("strong",name):name,small&&item("small",small));
    line.append(item("span",String(i+1),"statPlace"),label,item("b",statValue(value,unit)),track);
    return line;
  }));
  return list;
}
function statFold(rows,unit,first=10){
  const box=item("div","");
  const paintRows=all=>{
    box.replaceChildren(statRows(all?rows:rows.slice(0,first),unit));
    if(rows.length>first)box.append(press(all?"Kısalt":"Tümünü göster ("+rows.length+")",()=>paintRows(!all),"small"));
  };
  paintRows(false);
  return box;
}
function statRooms(rows,unit){
  const solo=Boolean(statAsk.member),sum=rows.reduce((a,r)=>a+r.value,0);
  return statFold(rows.map(r=>({name:(r.id==="0"?"":unit==="time"?"":"# ")+r.name,value:r.value,small:"%"+Math.round(100*r.value/sum)+(solo?"":" · "+r.people+" üye · En çok "+statName(r.top[0])+" ("+statValue(r.top[1],unit)+")")})),unit);
}
function statEmoji(text){
  const own=/^<(a?):(\w+):(\d+)>$/.exec(text);
  if(!own)return item("span",text,"statEmoji");
  const box=item("span","","statEmoji"),image=document.createElement("img");
  image.src="https://cdn.discordapp.com/emojis/"+own[3]+(own[1]?".gif":".png")+"?size=48";
  image.alt=":"+own[2]+":";image.title=image.alt;image.loading="lazy";image.referrerPolicy="no-referrer";
  image.onerror=()=>image.replaceWith(image.alt);
  box.append(image);
  return box;
}
function statPlot(rows,index,unit){
  const values=rows.map(r=>r[index]),peak=Math.max(...values,0);
  if(!peak)return empty("Bu dönemde kayıt yok.");
  const best=values.indexOf(peak),plot=item("div","","statPlot"),every=Math.ceil(rows.length/8);
  plot.append(...rows.map((r,i)=>{
    const bar=tipFor(item("button",""),r[0]+" · "+statValue(r[index],unit)),fill=item("i","");
    bar.type="button";
    fill.style.height=(r[index]?Math.max(2,100*r[index]/peak):0)+"%";
    bar.append(fill);
    if(i%every===0)bar.append(item("span",r[0]));
    return bar;
  }));
  return group("",item("small","En yüksek · "+rows[best][0]+" · "+statValue(peak,unit)),plot);
}
function statHeat(grid,unit){
  const peak=Math.max(...grid.flat());
  if(!peak)return empty("Bu dönemde kayıt yok.");
  const box=item("div","","statHeat");
  box.append(item("span",""),...Array.from({length:24},(_,h)=>item("span",h%3?"":String(h).padStart(2,"0"))));
  grid.forEach((line,d)=>{
    box.append(item("span",weekdays[d]),...line.map((n,h)=>{
      const cell=tipFor(item("i",""),weekdays[d]+" "+String(h).padStart(2,"0")+".00 · "+statValue(n,unit));
      cell.setAttribute("role","img");
      if(n)cell.style.setProperty("--v",Math.round(12+88*n/peak)+"%");
      return cell;
    }));
  });
  const scroll=item("div","","statScroll");scroll.append(box);
  return group("",scroll,item("small","Açık renk daha yoğun. En yoğun saat · "+statValue(peak,unit)));
}
function statTile(label,value,note){
  const card=item("div","","metric");
  card.append(item("span",label),item("b",value));
  if(note)card.append(item("small",note));
  return card;
}
function statChange(now,before){
  if(before==null)return "";
  if(!before)return now?"Önceki dönemde yoktu":"";
  const n=Math.round(100*(now-before)/before);
  return (n>0?"▲ %"+n:n<0?"▼ %"+-n:"Aynı")+" · önceki döneme göre";
}
const statUnit=key=>statData.metrics.find(m=>m[0]===key);

function drawStats(){
  const s=statData,solo=Boolean(statAsk.member);
  el("statPeriods").replaceChildren(...statPeriods.map(([key,name])=>{
    const b=press(name,()=>statGo({period:key,date:null}));
    b.setAttribute("aria-pressed",String(s.period===key));
    return b;
  }));
  el("statLabel").textContent=s.label;
  el("statPrev").disabled=!s.before;el("statNext").disabled=!s.after;
  el("statPrev").onclick=()=>statGo({date:s.before});
  el("statNext").onclick=()=>statGo({date:s.after});
  el("statCsv").hidden=solo;
  el("statCsv").onclick=statExport;
  el("statOff").hidden=s.on;
  el("statSince").textContent=s.since?"Ayrıntılı kayıt "+s.since.split("-").reverse().join(".")+" tarihinde başladı. XP daha eskiyi de kapsar.":"Ayrıntılı kayıt bu sürümle başlar. İlk mesaj ve ses hareketinden sonra veriler burada görünür.";
  el("statBody").replaceChildren(...(solo?statMember(s):statServer(s)));
}
function statCommon(s,solo){
  const words=(rows,make)=>rows.map(([name,value])=>({name:make(name),value}));
  const pair=group("statGrid",
    statCard("🔊 Ses kanalları",solo?"Hangi kanalda ne kadar kaldı.":"Toplam süre ve kanalda en çok kalan üye.",statRooms(s.voiceRooms,"time")),
    statCard("💬 Yazı kanalları",solo?"Hangi kanala kaç mesaj yazdı.":"Mesaj sayısı ve kanalın en çok yazanı.",statRooms(s.textRooms,"n")));
  const flow=group("statGrid",statCard("Mesaj akışı","",statPlot(s.trend,1,"n")),statCard("Ses akışı","",statPlot(s.trend,2,"time")));
  const hours=group("statGrid",statCard("Mesaj saatleri","Türkiye saati.",statHeat(s.heat.messages,"n")),statCard("Ses saatleri","Türkiye saati.",statHeat(s.heat.voice,"time")));
  const small=group("statGrid three",
    statCard("Mesajda emoji","",statFold(words(s.emoji,statEmoji),"n",5)),
    statCard(solo?"Verdiği tepkiler":"Tepkiler","",statFold(words(s.reactions,statEmoji),"n",5)),
    statCard("Komutlar","",statFold(words(s.commands,x=>"/"+x),"n",5)),
    statCard("Casino oyunları","",statFold(words(s.games,x=>x[0].toLocaleUpperCase("tr-TR")+x.slice(1)),"n",5)));
  return {pair,flow,hours,small};
}
function statServer(s){
  const t=s.totals,p=s.previous||{},{pair,flow,hours,small}=statCommon(s,false);
  const tiles=group("statTiles three",
    statTile("Seste geçen süre",statValue(t.voice,"time"),statChange(t.voice,p.voice)),
    statTile("Mesaj",number.format(t.messages),statChange(t.messages,p.messages)),
    statTile("Aktif üye",number.format(t.people),statChange(t.people,p.people)),
    statTile("Ses oturumu",number.format(t.sessions),statChange(t.sessions,p.sessions)),
    statTile("Aynı anda seste",number.format(s.growth.peakVoice),"En yüksek kişi sayısı"),
    statTile("Katılan / ayrılan",number.format(s.growth.joins)+" / "+number.format(s.growth.leaves),s.growth.peakOnline?"En yüksek çevrimiçi "+number.format(s.growth.peakOnline):""));
  const champions=item("div","","statChampions");
  champions.append(...s.metrics.map(([key,label,unit],i)=>{
    const best=s.people.reduce((a,r)=>r[i+1]>(a?.[i+1]||0)?r:a,null);
    if(!best)return null;
    const card=press("",()=>{el("statMetric").value=key;drawLeaders();el("statMetric").scrollIntoView({block:"center"});},"statChampion");
    card.append(item("small",label),dress(item("strong","👑 "+statName(best[0]))),item("b",statValue(best[i+1],unit)));
    return card;
  }).filter(Boolean));
  const metric=document.createElement("select"),search=document.createElement("input"),list=item("div","");
  metric.id="statMetric";metric.setAttribute("aria-label","Sıralama ölçütü");
  metric.append(...s.metrics.map(([key,label])=>new Option(label,key)));
  search.id="statSearch";search.type="search";search.placeholder="Üye ara";search.setAttribute("aria-label","Sıralamada üye ara");
  list.id="statLeaders";
  metric.onchange=()=>{statAll=false;drawLeaders();};
  search.oninput=drawLeaders;
  const board=statCard("🏆 Sıralama","Ölçüt seç. Ayrıntıları görmek için üyenin adına bas.",group("filters",metric,search),list);
  const friends=statCard("🤝 Seste en çok birlikte olanlar","Aynı odada geçirilen süre. AFK odası sayılmaz.",statFold(s.pairs.map(([a,b,value])=>({name:group("statPair",statPerson(a),item("span","ve"),statPerson(b)),value})),"time"));
  // Liste, sayfaya eklenmeden önce de seçimi okuyabilsin.
  queueMicrotask(drawLeaders);
  return [tiles,group("statGrid",board,statCard("👑 Dönemin enleri","Her ölçütün birincisi. Listeyi açmak için karta bas.",champions.childElementCount?champions:empty("Bu dönemde kayıt yok."))),pair,flow,hours,friends,small];
}
function drawLeaders(){
  if(!statData?.people||!el("statMetric"))return;
  const key=el("statMetric").value,at=statData.metrics.findIndex(m=>m[0]===key)+1,unit=statUnit(key)[2];
  const q=lower(el("statSearch").value.trim());
  const all=statData.people.filter(r=>r[at]>0).sort((a,b)=>b[at]-a[at]);
  const places=new Map(all.map((r,i)=>[r[0],i&&all[i-1][at]===r[at]?null:i+1]));
  let last=1;for(const r of all){const n=places.get(r[0]);if(n)last=n;else places.set(r[0],last);}
  const rows=all.filter(r=>lower(statName(r[0])).includes(q)||r[0]===q),shown=statAll?rows:rows.slice(0,10);
  const list=statRows(shown.map(r=>({name:statPerson(r[0]),value:r[at]})),unit,q?"Eşleşen üye yok.":undefined);
  // Arama yapılınca da üyenin gerçek sırası görünsün.
  list.querySelectorAll(".statPlace").forEach((node,i)=>{node.textContent=places.get(shown[i][0]);});
  el("statLeaders").replaceChildren(list);
  if(rows.length>10)el("statLeaders").append(press(statAll?"Kısalt":"Tümünü göster ("+rows.length+")",()=>{statAll=!statAll;drawLeaders();},"small"));
}
function statMember(s){
  const {pair,flow,hours,small}=statCommon(s,true),v=s.values;
  const day=text=>text.split("-").reverse().join(".");
  const head=group("topActs",press("← Sunucu istatistikleri",()=>statGo({member:null})),press("Üye kartı",()=>openMember(s.id)));
  const tiles=group("statTiles",
    ...["voice","messages","xp","days"].map(key=>statTile(statUnit(key)[1],statValue(v[key],statUnit(key)[2]),v[key]?"Sunucuda #"+s.ranks[key]:"")),
    statTile("En uzun ses oturumu",s.longest?statValue(s.longest[1],"time"):"—",s.longest?when(s.longest[0]):""),
    statTile("En hareketli gün",s.best?day(s.best[0]):"—",s.best?number.format(s.best[1])+" mesaj · "+statValue(s.best[2],"time"):""),
    statTile("Aktiflik serisi",s.streak+" gün","Dönemin en uzun serisi"),
    statTile("En hareketli saat",s.peak===null?"—":String(s.peak).padStart(2,"0")+".00",""));
  const facts=item("div","","statFacts");
  facts.append(...s.metrics.filter(([key])=>v[key]).map(([key,label,unit])=>group("",item("small",label),item("strong",statValue(v[key],unit)),item("small","#"+s.ranks[key]))));
  const people=(rows)=>rows.map(([id,value])=>({name:statPerson(id),value}));
  return [head,item("h2",statName(s.id),"statWho"),tiles,pair,
    group("statGrid",statCard("🤝 Seste en çok kiminle","Aynı odada geçirilen süre.",statFold(people(s.friends),"time")),statCard("↩️ En çok kime yazdı","Yanıt ve etiket sayısı.",statFold(people(s.talks),"n"))),
    flow,hours,statCard("Bütün ölçütler","# işaretli sayı sunucudaki sırasıdır.",facts.childElementCount?facts:empty("Bu dönemde kayıt yok.")),small];
}
// Süreler hesaplamaya uygun kalsın diye dosyada saniye olarak yazılır.
function statExport(){
  const cell=v=>'"'+String(v).replace(/^[=+@\-\t\r]/,"'$&").replaceAll('"','""')+'"';
  const head=["Kimlik","Üye",...statData.metrics.map(([,label,unit])=>label+(unit==="time"?" (saniye)":""))];
  const rows=statData.people.map(([id,...values])=>['="'+id+'"',cell(statName(id)),...values]);
  downloadFile("istatistik-"+statData.period+"-"+statData.start+".csv","\ufeff"+head.map(cell).join(";")+"\r\n"+rows.map(r=>r.join(";")).join("\r\n"),"text/csv");
}
function resetStats(){
  statRun++;statData=null;statAsk={period:"month",date:null,member:null};
  hideTip();
  el("statPrev").onclick=el("statNext").onclick=el("statCsv").onclick=null;
  el("statOff").hidden=true;
  for(const id of ["statPeriods","statLabel","statSince","statBody","statTip"])el(id).replaceChildren();
}
