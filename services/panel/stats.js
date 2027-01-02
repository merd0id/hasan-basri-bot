// İstatistikler sayfası. Sunucu bu dosyayı manage.js sonuna ekler. call, press, group ve empty oradan gelir.
const statPeriods=[["day","Gün"],["week","Hafta"],["month","Ay"],["year","Yıl"],["all","Tüm zamanlar"]];
const weekdays=["Pzt","Sal","Çar","Per","Cum","Cmt","Paz"];
const statViews=[["server","Etkinlik"],["members","Üye profili"]];
let statAsk={view:"server",period:"month",date:null,member:null},statData=null,statRun=0,statAll=false;

// Sayıyı veya süreyi okunur Türkçe metne çevirir.
// Çağıran: statRows, statRooms, statPlot, statHeat ve 2 yer daha.
function statValue(n,unit){
  if(unit!=="time")return number.format(n);
  const h=Math.floor(n/3600),m=Math.floor(n/60)%60;
  return h?number.format(h)+" sa "+m+" dk":m||!n?m+" dk":n+" sn";
}
// Seçilen dönem ve üyenin istatistiğini yükler. Hızlı geçişlerde geç kalan eski yanıtı kullanmaz.
// Çağıran: manage.js loadPage, statGo.
// Kullandığı: manage.js call, manage.js empty, drawStats.
async function loadStats(){
  const run=++statRun;
  el("statBody").setAttribute("aria-busy","true");
  try{
    const {stats}=await call("stats",statAsk.view==="members"?{view:"members"}:{period:statAsk.period,date:statAsk.date,...(statAsk.member?{member:statAsk.member}:{})});
    if(run!==statRun)return;
    statData=stats;statAll=false;
    drawStats();
  }catch(err){
    if(run===statRun&&session)el("statBody").replaceChildren(empty(err.message));
    throw err;
  }finally{if(run===statRun)el("statBody").removeAttribute("aria-busy");}
}
// Dönem, tarih veya üye seçimini değiştirip istatistiği yeniler.
// Çağıran: statPerson, drawStats, #statPrev.onclick, #statNext.onclick ve 1 yer daha.
// Kullandığı: manage.js guard, loadStats, hideTip.
function statGo(change){
  hideTip();
  statAsk={...statAsk,...change};
  if("member" in change)window.scrollTo(0,0);
  guard(loadStats());
}
// Üye penceresinden veya sıralamadan ayrıntı sayfasını aç.
// Üye kartından o üyenin istatistik sayfasını açar.
// Çağıran: manage.js drawMember.
// Kullandığı: app.js held, app.js show.
function openStats(id){
  if(held())return;
  statAsk={...statAsk,view:"server",member:id};
  if(el("sheet").open)el("sheet").close();
  show("stats");
}
// Üyenin adını, bilinmiyorsa kimliğini verir.
// Çağıran: statPerson, statRooms, statServer, drawLeaders ve 2 yer daha.
const statName=id=>statData.names[id]||id;
// Üyenin adını kendi istatistiğini açan düğmeye çevirir.
// Çağıran: statServer, drawLeaders, people.
// Kullandığı: manage.js press, statGo, statName.
const statPerson=id=>press(statName(id),()=>statGo({member:id}),"plainLink");

// Ortak bilgi balonu. Fare, dokunma ve klavye odağında açılır.
// Grafik parçasına bilgi balonu ve erişilebilir ad ekler.
// Çağıran: statPlot, statHeat.
function tipFor(node,text){node.dataset.tip=text;node.setAttribute("aria-label",text);return node;}
// Bilgi balonunu ekranın dışına taşmayacak biçimde konumlandırır.
// Çağıran: sayfa açılışı.
function showTip(target){
  const tip=el("statTip"),box=target.getBoundingClientRect();
  tip.textContent=target.dataset.tip;
  tip.hidden=false;
  const half=tip.offsetWidth/2,above=box.top-tip.offsetHeight-8;
  tip.style.left=Math.min(Math.max(box.left+box.width/2,half+8),document.documentElement.clientWidth-half-8)+"px";
  tip.style.top=(above>70?above:box.bottom+8)+"px";
}
// Bilgi balonunu gizler.
// Çağıran: statGo, sayfa açılışı, resetStats.
function hideTip(){el("statTip").hidden=true;}
for(const type of ["pointerover","focusin"])el("statBody").addEventListener(type,e=>{const t=e.target.closest("[data-tip]");if(t)showTip(t);else hideTip();});
for(const type of ["pointerleave","focusout"])el("statBody").addEventListener(type,hideTip);
window.addEventListener("scroll",hideTip,{passive:true});

// İstatistik bölümünün ortak kart yapısını kurar.
// Çağıran: statCommon, statServer, statMember.
// Kullandığı: icons.js dress.
function statCard(title,note,...nodes){
  const card=item("article","","statCard");
  card.append(dress(item("h2",title)));
  if(note)card.append(item("p",note));
  card.append(...nodes.filter(Boolean));
  return card;
}
// Değere göre uzayan çubuklu satırlar. name düğme veya metin olabilir.
// Değerleri sıra numarası ve orantılı çubukla listeler.
// Çağıran: paintRows, drawLeaders.
// Kullandığı: manage.js group, manage.js empty, statValue.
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
// Uzun sıralamanın ilk satırlarını gösterir ve tamamını açma düğmesi ekler.
// Çağıran: statRooms, statCommon, statServer, statMember.
// Kullandığı: manage.js press, statRows.
function statFold(rows,unit,first=10){
  const box=item("div","");
  // Kısa veya tam listeyi çizer.
  // Çağıran: statFold.
  // Kullandığı: manage.js press, statRows.
  const paintRows=all=>{
    box.replaceChildren(statRows(all?rows:rows.slice(0,first),unit));
    if(rows.length>first)box.append(press(all?"Kısalt":"Tümünü göster ("+rows.length+")",()=>paintRows(!all),"small"));
  };
  paintRows(false);
  return box;
}
// Kanal kullanımını toplam içindeki payı ve en etkin üyesiyle listeler.
// Çağıran: statCommon.
// Kullandığı: statValue, statName, statFold.
function statRooms(rows,unit){
  const solo=Boolean(statAsk.member),sum=rows.reduce((a,r)=>a+r.value,0);
  return statFold(rows.map(r=>({name:(r.id==="0"?"":unit==="time"?"":"# ")+r.name,value:r.value,small:"%"+Math.round(100*r.value/sum)+(solo?"":" · "+r.people+" üye · En çok "+statName(r.top[0])+" ("+statValue(r.top[1],unit)+")")})),unit);
}
// Normal emojiyi yazıyla, Discord'a yüklenen emojiyi küçük resimle gösterir.
// Çağıran: statCommon.
function statEmoji(text){
  const own=/^<(a?):(\w+):(\d+)>$/.exec(text);
  if(!own)return item("span",text,"statEmoji");
  const box=item("span","","statEmoji"),image=document.createElement("img");
  image.src="https://cdn.discordapp.com/emojis/"+own[3]+(own[1]?".gif":".png")+"?size=48";
  image.alt=":"+own[2]+":";image.title=image.alt;image.loading="lazy";image.referrerPolicy="no-referrer";
  // Emoji resmi yüklenemezse adını yazar.
  image.onerror=()=>image.replaceWith(image.alt);
  box.append(image);
  return box;
}
// Dönemin mesaj veya ses akışını çubuklarla çizer.
// Çağıran: statCommon.
// Kullandığı: manage.js group, manage.js empty, statValue, tipFor.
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
// Haftanın günlerini ve saatlerini yoğunluğa göre renklendirir.
// Çağıran: statCommon.
// Kullandığı: manage.js group, manage.js empty, statValue, tipFor.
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
  return group("",scroll,item("small","Renk belirginleştikçe yoğunluk artar. En yoğun saat · "+statValue(peak,unit)));
}
// Tek sayı ve açıklamasından oluşan kutu kurar.
// Çağıran: statServer, statMember.
function statTile(label,value,note){
  const card=item("div","","metric");
  card.append(item("span",label),item("b",value));
  if(note)card.append(item("small",note));
  return card;
}
// Değerin önceki döneme göre değişimini yazıya çevirir.
// Çağıran: statServer.
function statChange(now,before){
  if(before==null)return "";
  if(!before)return now?"Önceki dönemde yoktu":"";
  const n=Math.round(100*(now-before)/before);
  return (n>0?"▲ %"+n:n<0?"▼ %"+-n:"Aynı")+" · önceki döneme göre";
}
// Ölçütün adını ve birimini gelen veriden bulur.
// Çağıran: drawLeaders, statMember.
const statUnit=key=>statData.metrics.find(m=>m[0]===key);

// İstatistik sayfasının dönem düğmelerini, tarih geçişini ve gövdesini çizer.
// Çağıran: loadStats.
// Kullandığı: manage.js press, statGo, statServer, statMember, statExport.
function drawStats(){
  const s=statData,solo=Boolean(statAsk.member),profile=s.view==="members";
  el("statViews").replaceChildren(...statViews.map(([key,name])=>{
    const b=press(name,()=>statGo({view:key,member:null}));
    b.setAttribute("aria-pressed",String((key==="members")===profile));
    return b;
  }));
  el("statFlow").hidden=el("statPulse").hidden=profile;
  if(profile){el("statBody").replaceChildren(...statProfile(s));return;}
  el("statPeriods").replaceChildren(...statPeriods.map(([key,name])=>{
    const b=press(name,()=>statGo({period:key,date:null}));
    b.setAttribute("aria-pressed",String(s.period===key));
    return b;
  }));
  el("statLabel").textContent=s.label;
  el("statPrev").disabled=!s.before;el("statNext").disabled=!s.after;
  // Önceki döneme geçer.
  // Kullandığı: statGo.
  el("statPrev").onclick=()=>statGo({date:s.before});
  // Sonraki döneme geçer.
  // Kullandığı: statGo.
  el("statNext").onclick=()=>statGo({date:s.after});
  el("statCsv").hidden=solo;
  el("statCsv").onclick=statExport;
  el("statOff").hidden=s.on;
  el("statSince").textContent=s.since?"Ayrıntılı kayıt "+s.since.split("-").reverse().join(".")+" tarihinde başladı. XP daha eskiyi de kapsar.":"Ayrıntılı kayıt bu sürümle başlar. İlk mesaj ve ses hareketinden sonra veriler burada görünür.";
  el("statBody").replaceChildren(...(solo?statMember(s):statServer(s)));
}
// Sunucu ve üye sayfasında ortak olan kanal, akış, saat ve kullanım kartlarını hazırlar.
// Çağıran: statServer, statMember.
// Kullandığı: manage.js group, statCard, statFold, statRooms, statEmoji, statPlot ve 1 yer daha.
function statCommon(s,solo){
  // Ad ve değer çiftlerini ortak sıralama satırlarına çevirir.
  // Çağıran: statCommon.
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
// Sunucunun toplamlarını, birincilerini, sıralamasını ve ortak ses sürelerini çizer.
// Çağıran: drawStats.
// Kullandığı: icons.js dress, manage.js press, manage.js group, manage.js empty, statValue,
// statName ve 7 yer daha.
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
  // Sıralama ölçütünü değiştirir ve listeyi kısa hâline döndürür.
  // Kullandığı: drawLeaders.
  metric.onchange=()=>{statAll=false;drawLeaders();};
  search.oninput=drawLeaders;
  const board=statCard("🏆 Sıralama","Ölçüt seç. Ayrıntıları görmek için üyenin adına bas.",group("filters",metric,search),list);
  const friends=statCard("🤝 Seste en çok birlikte olanlar","Aynı odada geçirilen süre. AFK odası sayılmaz.",statFold(s.pairs.map(([a,b,value])=>({name:group("statPair",statPerson(a),item("span","ve"),statPerson(b)),value})),"time"));
  // Liste, sayfaya eklenmeden önce de seçimi okuyabilsin.
  queueMicrotask(drawLeaders);
  return [tiles,group("statGrid",board,statCard("👑 Dönemin enleri","Her ölçütün birincisi. Listeyi açmak için karta bas.",champions.childElementCount?champions:empty("Bu dönemde kayıt yok."))),pair,flow,hours,friends,small];
}
// Üyeleri seçilen ölçüte göre sıralar. Eşit değerlere aynı sıra verir ve arama yapılınca gerçek
// sırayı korur.
// Çağıran: statServer.
// Kullandığı: app.js lower, manage.js press, statName, statPerson, statRows, statUnit.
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
// Seçilen üyenin toplamlarını, sıralarını ve en çok iletişim kurduğu kişileri çizer.
// Çağıran: drawStats.
// Kullandığı: manage.js when, manage.js press, manage.js group, manage.js empty, manage.js
// openMember, statValue ve 8 yer daha.
function statMember(s){
  const {pair,flow,hours,small}=statCommon(s,true),v=s.values;
  // Tarihi gün, ay ve yıl sırasına çevirir.
  // Çağıran: statMember.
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
  // Üye kimliklerini isimli sıralama satırlarına çevirir.
  // Çağıran: statMember.
  // Kullandığı: statPerson.
  const people=(rows)=>rows.map(([id,value])=>({name:statPerson(id),value}));
  return [head,item("h2",statName(s.id),"statWho"),tiles,pair,
    group("statGrid",statCard("🤝 Seste en çok kiminle","Aynı odada geçirilen süre.",statFold(people(s.friends),"time")),statCard("↩️ En çok kime yazdı","Yanıt ve etiket sayısı.",statFold(people(s.talks),"n"))),
    flow,hours,statCard("Bütün ölçütler","# işaretli sayı sunucudaki sırasıdır.",facts.childElementCount?facts:empty("Bu dönemde kayıt yok.")),small];
}
// Cinsiyet renklerinin anahtarı. Aynı adlar ipucunda ve sayılarda da geçer.
// Çağıran: statProfile.
function statLegend(names){
  const box=item("div","","statLegend");
  box.append(...names.map((name,i)=>{const one=item("span",name);one.dataset.part=i;return one;}));
  return box;
}
// Cinsiyete göre bölünen yatay çubukları çizer. full açıkken her satır tam genişliktir, kapalıyken
// uzunluk en kalabalık satıra göre ölçülür.
// Çağıran: statProfile.
// Kullandığı: tipFor.
function statStack(rows,names,note,full=false){
  const sum=r=>r.slice(1).reduce((a,b)=>a+b,0),peak=Math.max(...rows.map(sum),0);
  if(!peak)return empty(note);
  const list=item("ol","","statRows statStack");
  list.append(...rows.map(r=>{
    const line=item("li",""),bar=item("div","","statSplit"),all=sum(r);
    bar.style.width=(full?100:100*all/peak)+"%";
    bar.append(...r.slice(1).map((n,i)=>{
      if(!n)return "";
      const part=tipFor(item("button",""),r[0]+" · "+names[i]+" · "+number.format(n)+" üye (%"+Math.round(100*n/all)+")");
      part.type="button";part.dataset.part=i;part.style.flexGrow=n;
      return part;
    }));
    line.append(item("strong",r[0]),item("b",number.format(all)),bar);
    return line;
  }));
  return list;
}
// Her grubun üye başına ortalama sesini ve mesajını tabloda karşılaştırır.
// Çağıran: statProfile.
function statHabits(rows,head){
  if(!rows.length)return empty("Bilgisini yazan üye olunca görünür.");
  const table=item("table","","statTable"),top=item("tr","");
  top.append(...[head,"Üye","Ses","Mesaj"].map(text=>{const th=item("th",text);th.scope="col";return th;}));
  table.append(top,...rows.map(([label,n,seconds,messages])=>{
    const line=item("tr",""),name=item("th",label);name.scope="row";
    line.append(name,item("td",number.format(n)),item("td",statValue(seconds,"time")),item("td",number.format(messages)));
    return line;
  }));
  return table;
}
// Kayıtlı üyelerin cinsiyet, yaş, oyun, üyelik süresi ve takviye dağılımını çizer.
// Çağıran: drawStats.
// Kullandığı: statTile, statCard, statLegend, statStack, statHabits, statRows.
function statProfile(s){
  const a=s.answered,names=s.genders,add=list=>list.reduce((x,y)=>x+y,0);
  const share=n=>s.total?"Üyelerin %"+Math.round(100*n/s.total)+" kadarı":"";
  const known=s.gender.slice(0,3),sum=add(known),top=s.games[0];
  const tiles=group("statTiles three",
    statTile("Kayıtlı üye",number.format(s.total),"Üye rolünü taşıyanlar"),
    statTile("Ortalama yaş",s.age?number.format(s.age.mean):"—",s.age?"Ortanca "+number.format(s.age.median)+" · En küçük "+s.age.low+" · En büyük "+s.age.high:"Yaş bilgisi yok"),
    statTile("En çok oynanan",top?top[0]:"—",top?number.format(add(top.slice(1)))+" üye seçti":"Oyun seçen üye yok"),
    statTile("Cinsiyeti bilinen",number.format(a.gender),share(a.gender)),
    statTile("Yaşı bilinen",number.format(a.age),share(a.age)),
    statTile("Oyunu bilinen",number.format(a.games),share(a.games)));
  const sexes=item("div","","statSexes");
  sexes.append(...names.map((name,i)=>{
    const one=item("div",""),label=item("span",name);label.dataset.part=i;
    one.append(label,item("b",number.format(s.gender[i])),item("small",i<3&&sum?"%"+Math.round(100*s.gender[i]/sum):""));
    return one;
  }));
  const gender=statCard("Cinsiyet","Yüzdeler bilgisini yazan üyelere göredir.",sum?statStack([["Bilgisini yazanlar",...known]],names,"",true):empty("Henüz cinsiyet bilgisi yok."),sexes);
  const ages=statCard("Yaş aralıkları","Yaşı bilinen üyeler, cinsiyete göre renkli.",statLegend(names),statStack(s.bands,names,"Henüz yaş bilgisi yok."));
  const games=statCard("🎮 En çok oynanan oyunlar","Üyelerin formda, profilde veya rol olarak seçtiği oyunlar. Bir üye birden çok oyun seçebilir.",statLegend(names),statStack(s.games,names,"Henüz oyun seçen üye yok."));
  const about="Son "+s.window+" günde üye başına ortalama.";
  const plain=rows=>rows.map(([name,value])=>({name,value}));
  return [tiles,group("statGrid",gender,ages),games,
    group("statGrid",statCard("Cinsiyete göre vakit",about,statHabits(s.habits.gender,"Cinsiyet")),statCard("Yaşa göre vakit",about,statHabits(s.habits.age,"Yaş"))),
    group("statGrid",
      statCard("Üyelik süresi","Sunucuya son katılım tarihine göre.",statRows(plain(s.tenure),"n")),
      statCard("💜 Takviyeciler",number.format(s.boost.people)+" üye, toplam "+number.format(s.boost.count)+" takviye.",s.boost.people?statRows(plain(s.boost.tiers),"n"):empty("Henüz takviye yapan üye yok."))),
    item("p","Bu sayfa yalnızca toplamları gösterir. Eski üyelerin yaşı onayda verilen takma addan okunur. Cinsiyetleri, /profil ile yazdıklarında eklenir.")];
}
// Süreler hesaplamaya uygun kalsın diye dosyada saniye olarak yazılır.
// Sıralamayı CSV olarak indirir. Süreler sonradan hesaplanabilsin diye saniye olarak yazılır.
// Çağıran: drawStats.
// Kullandığı: app.js downloadFile, statName.
function statExport(){
  // CSV hücresini tırnaklar ve tablo programında formül olarak çalışmasını önler.
  // Çağıran: statExport.
  const cell=v=>'"'+String(v).replace(/^[=+@\-\t\r]/,"'$&").replaceAll('"','""')+'"';
  const head=["Kimlik","Üye",...statData.metrics.map(([,label,unit])=>label+(unit==="time"?" (saniye)":""))];
  const rows=statData.people.map(([id,...values])=>['="'+id+'"',cell(statName(id)),...values]);
  downloadFile("istatistik-"+statData.period+"-"+statData.start+".csv","\ufeff"+head.map(cell).join(";")+"\r\n"+rows.map(r=>r.join(";")).join("\r\n"),"text/csv");
}
// Sayfanın verisini temizler ve bekleyen istekleri geçersiz sayar.
// Çağıran: manage.js resetManage.
// Kullandığı: hideTip.
function resetStats(){
  statRun++;statData=null;statAsk={view:"server",period:"month",date:null,member:null};
  hideTip();
  el("statPrev").onclick=el("statNext").onclick=el("statCsv").onclick=null;
  el("statOff").hidden=true;
  el("statFlow").hidden=el("statPulse").hidden=false;
  for(const id of ["statViews","statPeriods","statLabel","statSince","statBody","statTip"])el(id).replaceChildren();
}
