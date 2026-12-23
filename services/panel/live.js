// Canlı durum sayfası ve Discord mesajı önizlemeleri.
// Sunucu bu dosyayı app.js sonuna ekler. call, ask, group, press ve photo manage.js'ten gelir.
const stateNames={online:["Çevrimiçi","🟢"],idle:["Boşta","🌙"],dnd:["Rahatsız etme","⛔"],offline:["Çevrimdışı","⚫"]};
let watchTimer=null,watchData=null,watchKind="active",watchMark="",showRun=0,galleryRows=null,galleryKey="",galleryMember=["",""];

// Avatarın köşesindeki durum noktası. Durum bilinmiyorsa çizilmez.
// Üye resmine çevrimiçi durum noktasını ekler. Durum bilinmiyorsa tahmin göstermez.
// Çağıran: manage.js memberRow, manage.js drawMember, drawWatch.
// Kullandığı: manage.js photo.
function face(m,size=""){
  const box=item("span","","faceBox"+(size?" "+size:""));
  box.append(photo(m.avatar,m.name,size));
  if(m.state){
    const dot=item("i","","stateDot");
    dot.dataset.state=m.state;dot.title=stateNames[m.state][0];
    box.append(dot,item("span",stateNames[m.state][0],"srOnly"));
  }
  return box;
}
// Üyenin seste geçirdiği süreyi dakika veya saat olarak yazar.
// Çağıran: loadWatch, drawWatch.
function lasted(ts){
  const min=Math.max(0,Math.floor((Date.now()/1000-ts)/60));
  return min<1?"yeni girdi":min<60?min+" dk":Math.floor(min/60)+" sa "+min%60+" dk";
}
// Genel bakıştaki canlı şerit
// Genel bakıştaki canlı üye ve ses özetini çizer.
// Çağıran: manage.js paintLive.
// Kullandığı: app.js show, icons.js mark, manage.js press, manage.js group, manage.js tag.
function paintStrip(next){
  const s=next.states,cells=[];
  if(s)cells.push(["🟢",s.online+s.idle+s.dnd,"aktif üye"],["⚫",s.offline,"çevrimdışı"]);
  cells.push(["🔊",next.voice,"kişi seste"]);
  const box=el("liveStrip");
  box.hidden=false;
  box.replaceChildren(group("liveNums",...cells.map(([icon,n,name])=>{
    const cell=group("",mark(icon,name==="çevrimdışı"?"offline":""),item("b",number.format(n)),item("small",name));
    return cell;
  })),group("pills",...(next.rooms||[]).map(([name,n])=>tag("🔊 "+name+" · "+n,"good"))),press("Canlı durumu aç →",()=>show("watch"),"small"));
}

// Canlı durum
// Canlı durum verisini alır, yalnızca değişmişse listeyi yeniden çizer. Böylece odak ve kaydırma
// korunur.
// Çağıran: startWatch.
// Kullandığı: manage.js call, lasted, drawWatch.
async function loadWatch(quiet=false){
  const {watch}=await call("watch",{quiet});
  if(el("watch").hidden)return;
  watchData=watch;
  // Değişmeyen listeyi yeniden çizme. Odak ve kaydırma yerinde kalır.
  const mark=JSON.stringify(watch);
  if(mark!==watchMark){watchMark=mark;drawWatch();}
  for(const node of document.querySelectorAll("#watchRooms [data-since]"))node.textContent=lasted(Number(node.dataset.since));
  el("watchTime").textContent="Canlı · "+new Date().toLocaleTimeString("tr-TR");
}
// Durum sayılarını, dolu ses odalarını ve seçilen üye listesini çizer. Çevrimiçi izni yoksa nasıl
// açılacağını anlatır.
// Çağıran: loadWatch.
// Kullandığı: app.js show, icons.js mark, icons.js dress, manage.js press, manage.js group,
// manage.js tag ve 4 yer daha.
function drawWatch(){
  const d=watchData,s=d.states,talking=d.rooms.reduce((n,r)=>n+r.people.filter(p=>!p.bot).length,0);
  const tiles=s?[["active","Aktif",s.online+s.idle+s.dnd,"✅"],...Object.entries(stateNames).map(([key,[name,icon]])=>[key,name,s[key],icon])]:[["","Üye",d.members,"👥"]];
  el("watchTiles").replaceChildren(...[...tiles,["voice","Seste",talking,"🔊"]].map(([key,name,n,icon])=>{
    const tile=press("",()=>{
      if(key==="voice")return el("watchRooms").scrollIntoView({behavior:"smooth",block:"center"});
      if(!key)return show("roster");
      watchKind=key;drawWatch();el("watchPeople").scrollIntoView({behavior:"smooth",block:"nearest"});
    },"liveTile");
    if(s&&key!=="voice")tile.setAttribute("aria-pressed",String(watchKind===key));
    const title=item("small",name);
    title.prepend(mark(icon));
    tile.dataset.state=key;
    tile.append(title,item("b",number.format(n)));
    return tile;
  }));
  const full=d.rooms.filter(r=>r.people.length),quiet=d.rooms.filter(r=>!r.people.length);
  el("watchVoice").textContent=talking?talking+" kişi · "+full.length+" kanal":"";
  el("watchRooms").replaceChildren(...full.map(r=>{
    const box=item("div","","voiceRoom");
    box.append(group("headline",dress(item("strong",(r.stage?"🎙️ ":"🔊 ")+r.name)),tag(r.people.length+(r.limit?" / "+r.limit:"")+" kişi",r.limit&&r.people.length>=r.limit?"warn":"good")));
    const hint=[r.category,r.afk&&"AFK kanalı"].filter(Boolean).join(" · ");
    if(hint)box.append(item("small",hint));
    box.append(...r.people.map(p=>{
      const row=press("",()=>openMember(p.id),"memberRow"),flags=[p.stream&&["📺","Yayında"],p.video&&["📷","Kamerası açık"],p.deaf?["🙉","Kulaklığı kapalı"]:p.mute&&["🔇","Mikrofonu kapalı"]].filter(Boolean);
      const info=group("grow",item("strong",p.name));
      if(p.bot||p.doing)info.append(item("small",p.bot?"Bot":p.doing));
      row.append(face(p),info,...flags.map(([icon,name])=>{const f=group("flag",mark(icon),item("span",name,"srOnly"));f.title=name;return f;}));
      if(p.since){const time=item("small",lasted(p.since),"when");time.dataset.since=p.since;row.append(time);}
      return row;
    }));
    return box;
  }));
  if(!full.length)el("watchRooms").replaceChildren(empty("Şu anda seste kimse yok."));
  el("watchEmpty").textContent=quiet.length?"Boş kanallar: "+quiet.map(r=>r.name).join(", "):"";
  el("watchNote").hidden=Boolean(s);
  el("watchPeople").hidden=!s;
  el("watchNote").replaceChildren(...(d.loading?[item("span","Üye listesi yükleniyor. Sayılar birazdan görünür.")]:[item("strong","Çevrimiçi bilgisi kapalı"),item("span","Kimin çevrimiçi olduğunu görmek için Discord Developer Portal → Bot sayfasında Presence Intent seçeneğini aç. Sonra bot ortamına ENABLE_PRESENCES=1 ekleyip botu yeniden başlat. Ses kanalları bu izin olmadan da görünür.")]));
  if(!s)return;
  const active=watchKind==="active",keys=active?["online","idle","dnd"]:[watchKind];
  const rows=keys.flatMap(k=>d.lists[k]),total=keys.reduce((n,k)=>n+s[k],0);
  el("watchTitle").textContent=(active?"Aktif üyeler":stateNames[watchKind][0]+" üyeler")+" · "+number.format(total);
  el("watchRows").replaceChildren(...rows.map(p=>{
    const row=press("",()=>openMember(p.id),"memberRow");
    row.append(face(p),group("grow",item("strong",p.name),item("small",p.doing||stateNames[p.state][0])));
    if(p.on){const on=item("span",p.on,"flag");on.title="Bağlı cihazlar";row.append(on);}
    return row;
  }));
  if(!rows.length)el("watchRows").replaceChildren(empty("Bu durumda üye yok."));
  el("watchMore").textContent=total>rows.length?"İlk "+rows.length+" kişi gösteriliyor. Tümü için Üyeler sayfasında ara.":"";
}
// Canlı durumu on saniyede bir yeniler ve sayfadan çıkılınca durur.
// Çağıran: manage.js loadPage.
// Kullandığı: loadWatch.
function startWatch(){
  clearInterval(watchTimer);
  watchMark="";
  watchTimer=setInterval(()=>{
    if(!session||el("watch").hidden){clearInterval(watchTimer);return;}
    if(!document.hidden)loadWatch(true).catch(()=>{el("watchTime").textContent="Bağlantı bekleniyor…";});
  },10000);
  return loadWatch();
}

// Discord metin biçimi. Her parça DOM düğümü olarak eklenir, HTML yorumlanmaz.
const inlineRules=[
  [/^\\([^\p{L}\p{N}\s])/u,m=>[m[1]]],
  [/^```(?:[\w+-]*\n)?([\s\S]+?)```/,m=>[item("pre",m[1])]],
  [/^`([^`\n]+)`/,m=>[item("code",m[1])]],
  [/^\*\*([\s\S]+?)\*\*(?!\*)/,(m,names)=>[wrapText("strong",m[1],names)]],
  [/^__([\s\S]+?)__/,(m,names)=>[wrapText("u",m[1],names)]],
  [/^~~([\s\S]+?)~~/,(m,names)=>[wrapText("s",m[1],names)]],
  [/^\|\|([\s\S]+?)\|\|/,(m,names)=>[wrapText("span",m[1],names,"dcSpoiler")]],
  [/^\*(?!\s)([^*\n]+?)\*/,(m,names)=>[wrapText("em",m[1],names)]],
  [/^_(?!\s)([^_\n]+?)_(?![\p{L}\p{N}])/u,(m,names)=>[wrapText("em",m[1],names)]],
  [/^\[([^\]\n]+)\]\((https?:\/\/[^)\s]+)\)/,(m,names)=>[wrapText("span",m[1],names,"dcLink")]],
  [/^<t:(-?\d+)(?::([tTdDfFR]))?>/,m=>[item("span",stampText(Number(m[1]),m[2]||"f"),"dcTime")]],
  [/^<(@!?|@&|#)(\d+)>/,(m,names)=>[item("span",(m[1]==="#"?"#":"@")+(names[m[1].replace("!","")+m[2]]||"bilinmiyor"),"dcMention")]],
  [/^<a?:(\w+):\d+>/,m=>[item("span",":"+m[1]+":","dcMention")]],
  [/^https?:\/\/[^\s<]+/,m=>[item("span",m[0],"dcLink")]]
];
// Discord zaman etiketini Türkçe tarih, saat veya göreli süreye çevirir.
// Çağıran: sayfa açılışı.
function stampText(at,style){
  if(style==="R"){
    const gap=Math.round(at-Date.now()/1000),size=Math.abs(gap),[unit,n]=size<60?["second",1]:size<3600?["minute",60]:size<86400?["hour",3600]:size<2592000?["day",86400]:size<31536000?["month",2592000]:["year",31536000];
    return new Intl.RelativeTimeFormat("tr").format(Math.round(gap/n),unit);
  }
  const options={t:{timeStyle:"short"},T:{timeStyle:"medium"},d:{dateStyle:"short"},D:{dateStyle:"long"},f:{dateStyle:"long",timeStyle:"short"},F:{dateStyle:"full",timeStyle:"short"}}[style];
  return new Date(at*1000).toLocaleString("tr-TR",{timeZone:"Europe/Istanbul",...options});
}
// Metin parçasını istenen öğeyle sarar ve içindeki biçimleri de işler.
// Çağıran: sayfa açılışı, discordText, mockEmbed, mockPoll ve 1 yer daha.
// Kullandığı: inlineText.
function wrapText(tagName,text,names,cls){
  const node=item(tagName,"",cls);
  node.append(...inlineText(text,names));
  return node;
}
// Discord'un satır içi biçimlerini güvenli DOM düğümlerine çevirir. Eşleşmeyen karakterleri düz
// metin bırakır.
// Çağıran: wrapText, discordText.
function inlineText(text,names){
  const nodes=[];
  let plain="";
  while(text){
    let hit=null;
    // Kelime ortasındaki alt çizgi eğik yazı başlatmaz.
    const inside=/[\p{L}\p{N}]$/u.test(plain);
    if(/[\\`*_~|[<h]/.test(text[0]))for(const [rule,make] of inlineRules){
      const m=!(inside&&text[0]==="_"&&text[1]!=="_")&&rule.exec(text);
      if(m){hit=[m,make];break;}
    }
    if(!hit){
      const c=String.fromCodePoint(text.codePointAt(0));
      plain+=c;text=text.slice(c.length);
      continue;
    }
    if(plain){nodes.push(plain);plain="";}
    nodes.push(...hit[1](hit[0],names));
    text=text.slice(hit[0][0].length);
  }
  if(plain)nodes.push(plain);
  return nodes;
}
// Mesajın başlık, alıntı, liste ve kod satırlarını Discord'daki görünümüne çevirir.
// Çağıran: mockEmbed, drawMock, design.js shown.
// Kullandığı: wrapText, inlineText.
function discordText(text,names,cls=""){
  const box=item("div","","dcText "+cls),code=/(```[\s\S]+?```)/;
  for(const part of String(text).split(code)){
    if(code.test(part)){box.append(...inlineText(part,names));continue;}
    for(const line of part.split("\n")){
      const m=/^(#{1,3}|-#|>|[-*])\s+(.*)$/.exec(line);
      const cls=m?({"#":"dcH1","##":"dcH2","###":"dcH3","-#":"dcSub",">":"dcQuote"}[m[1]]||"dcItem"):"dcLine";
      box.append(wrapText("div",m?m[2]:line,names,cls));
    }
  }
  return box;
}
// Kodlanmış kart görselini tuvale çizer. Görsel açılamazsa öğeyi kaldırır.
// Çağıran: mockEmbed, drawMock, design.js show.
function cardPicture(data){
  const canvas=item("canvas","","dcImage");
  canvas.setAttribute("role","img");canvas.setAttribute("aria-label","Kart görseli");
  createImageBitmap(new Blob([Uint8Array.from(atob(data),c=>c.charCodeAt(0))])).then(img=>{
    canvas.width=img.width;canvas.height=img.height;
    canvas.getContext("2d").drawImage(img,0,0);img.close();
  }).catch(()=>canvas.remove());
  return canvas;
}
// Emojiyi düğme veya seçenek yazısının başına eklenecek metne çevirir.
// Çağıran: mockRow.
function emojiText(e){return e?(e.id?":"+e.name+":":e.name)+" ":"";}
// Mesajın düğme ve seçim satırını çalışmayan bir örnek olarak çizer.
// Çağıran: drawMock.
// Kullandığı: manage.js group, emojiText.
function mockRow(row){
  return group("dcRow",...row.components.map(c=>{
    if(c.type===2)return item("span",emojiText(c.emoji)+(c.label||"")+(c.url?" ↗":""),"dcButton s"+c.style);
    const box=item("details","","dcSelect");
    box.append(item("summary",c.placeholder||"Seçim yap"),...(c.options||[]).map(o=>item("div",emojiText(o.emoji)+o.label)));
    if(!c.options)box.append(item("small","Sunucudaki roller listelenir."));
    return box;
  }));
}
// Discord kartını renk, yazar, metin, alan, görsel ve alt yazısıyla önizler.
// Çağıran: drawMock.
// Kullandığı: manage.js group, manage.js photo, wrapText, discordText, cardPicture.
function mockEmbed(e,image,names){
  const card=item("div","","dcEmbed");
  if(e.color!=null)card.style.borderLeftColor="#"+e.color.toString(16).padStart(6,"0");
  if(e.author)card.append(group("dcAuthor",e.author.icon_url?.startsWith("https://cdn.discordapp.com/")&&photo(e.author.icon_url,e.author.name,"tiny"),item("strong",e.author.name)));
  if(e.title)card.append(wrapText("div",e.title,names,"dcTitle"+(e.url?" dcLink":"")));
  if(e.description)card.append(discordText(e.description,names));
  if(e.fields?.length)card.append(group("dcFields",...e.fields.map(f=>{
    const cell=group(f.inline?"":"wide");
    cell.append(wrapText("strong",f.name,names),discordText(f.value,names));
    return cell;
  })));
  if(image)card.append(cardPicture(image));
  const foot=[e.footer?.text,e.timestamp&&new Date(e.timestamp).toLocaleString("tr-TR",{timeZone:"Europe/Istanbul",dateStyle:"short",timeStyle:"short"})].filter(Boolean).join(" • ");
  if(foot)card.append(item("small",foot,"dcFoot"));
  return card;
}
// Discord anketinin soru ve yanıtlarını önizler.
// Çağıran: drawMock.
// Kullandığı: manage.js group, wrapText.
function mockPoll(p,names){
  return group("dcPoll",wrapText("strong",p.question,names),item("small",p.multiple?"Bir veya daha fazla yanıt seç":"Bir yanıt seç"),...p.answers.map(a=>item("div",a,"dcAnswer")),item("small","0 oy · "+p.hours+" saat kaldı"));
}
// Sunucunun ürettiği mesajları Discord’daki görünümüyle çiz.
// Sunucunun hazırladığı mesajları Discord'daki görünümleriyle çizer. Sorunları ve kısa notu da
// gösterir.
// Çağıran: refresh.
// Kullandığı: icons.js dress, manage.js group, manage.js photo, manage.js empty, discordText,
// cardPicture ve 3 yer daha.
function drawMock({bot,messages,names,problem,note}){
  const nodes=[];
  if(problem)nodes.push(dress(item("p","⚠️ "+problem,"mockProblem")));
  for(const m of messages){
    const box=item("div","","dcMessage");
    if(m.room||m.person){
      box.append(m.room?item("strong","🔊 "+m.room):group("dcPerson",photo("",m.person),item("strong",m.person)));
    }else{
      const body=group("dcBody",group("dcName",item("strong",bot[0]),item("span","UYG","dcApp"),item("small","bugün "+new Date().toLocaleTimeString("tr-TR",{timeStyle:"short"}))));
      if(m.content)body.append(discordText(m.content,names));
      if(m.embed)body.append(mockEmbed(m.embed,m.embed.image&&m.image,names));
      if(m.image&&!m.embed?.image)body.append(cardPicture(m.image));
      if(m.poll)body.append(mockPoll(m.poll,names));
      body.append(...(m.rows||[]).map(mockRow));
      box.append(photo(bot[1],bot[0]),body);
    }
    nodes.push(item("small",m.to,"mockTo"),box);
  }
  if(note)nodes.push(item("p",note,"mockNote"));
  if(!nodes.length)nodes.push(empty("Gösterilecek mesaj yok."));
  return nodes;
}
// Kutuyu forma bağla. Yazma durunca yenilenir, geç kalan eski yanıt atılır.
// Önizleme kutusunu forma bağlayıp yenileme ve kapatma işlevlerini verir.
// Çağıran: askPreview, setupPreview, attachMock.
// Kullandığı: icons.js dress, manage.js call, drawMock.
function liveMock(box,kind,read,wait=350){
  let run=0,timer=null,alive=true;
  // Güncel form değerleriyle önizleme ister. Daha sonra başlayan istek varsa eski yanıtı kullanmaz.
  // Çağıran: liveMock, update.
  // Kullandığı: icons.js dress, manage.js call, drawMock.
  const refresh=async()=>{
    const turn=++run;
    box.classList.add("loading");
    try{
      const {mock}=await call("mock",{kind,...read()});
      if(turn===run&&alive)box.replaceChildren(...drawMock(mock));
    }catch(err){if(turn===run&&alive)box.replaceChildren(dress(item("p","⚠️ "+err.message,"mockProblem")));}
    finally{if(turn===run)box.classList.remove("loading");}
  };
  refresh();
  return {
    // Yazma durunca önizlemeyi yeniler, her tuşta istek atmaz.
    // Kullandığı: refresh.
    update(){clearTimeout(timer);timer=setTimeout(refresh,wait);},
    // Bekleyen isteği geçersiz sayar ve önizleme kutusunu boşaltır.
    stop(){alive=false;run++;clearTimeout(timer);box.classList.remove("loading");box.replaceChildren();}
  };
}

// Pencere formlarının önizlemesi
let askMock=null;
// Ortak soru penceresine mesaj önizlemesi ekler. Yetkililer için bu bölümü kapatır.
// Çağıran: manage.js ask, sayfa açılışı, resetLive.
// Kullandığı: liveMock.
function askPreview(preview,read){
  // Önizleme isteği kurucunun paneline aittir.
  if(staff)preview=null;
  askMock?.stop();askMock=null;
  el("ask").classList.toggle("withMock",Boolean(preview));
  el("askShow").hidden=!preview;
  if(!preview)return;
  const {kind,...extra}=preview;
  askMock=liveMock(el("askMock"),kind,()=>{const {channel,...values}=read();return {...extra,...(channel?{channel}:{}),values};});
}
el("askForm").addEventListener("input",()=>askMock?.update());
el("askForm").addEventListener("change",()=>askMock?.update());
// Kapanma olayı geç gelir. O arada yeni pencere açıldıysa önizlemesine dokunma.
el("ask").addEventListener("close",()=>{if(!el("ask").open)askPreview(null);});

// Kurulum formunun önizlemesi
let setupMock=null;
// Kurulum bölümünün gösterilecek mesaj örneği olup olmadığını söyler.
// Çağıran: manage.js drawSetupGroup, setupPreview.
const setupShows=(id,name="")=>Boolean(setupData?.previews?.some(([g,n])=>g===id&&n===name));
// Açık kurulum formunu mesaj önizlemesine bağlar.
// Çağıran: manage.js drawSetup, manage.js drawSetupGroup, resetLive.
// Kullandığı: liveMock, setupShows.
function setupPreview(id,read){
  setupMock?.stop();setupMock=null;
  el("setupShow").hidden=!id||!setupShows(id);
  if(el("setupShow").hidden)return;
  setupMock=liveMock(el("setupMock"),"setup",()=>({group:id,name:"",values:read()}));
}
el("setupForm").addEventListener("input",()=>setupMock?.update());
el("setupForm").addEventListener("change",()=>setupMock?.update());

// Diğer sayfalardaki formlar. Önizleme düğmesi kutuyu açar, yazdıkça güncellenir.
const formMocks=new Map();
// Diğer ayar formlarına açılıp kapanan önizleme düğmesi ekler.
// Çağıran: sayfa açılışı.
// Kullandığı: icons.js dress, manage.js press, home.js mockTools, liveMock.
function attachMock(id,kind,read,place){
  const form=el(id),box=item("div","","mock"),tools=mockTools(),button=press("👁 Önizle",()=>{
    const open=formMocks.get(id);
    if(open){open.stop();formMocks.delete(id);}
    else formMocks.set(id,liveMock(box,kind,()=>read(form,form.elements)));
    box.hidden=tools.hidden=Boolean(open);
    button.setAttribute("aria-expanded",String(!open));
    button.textContent=open?"👁 Önizle":"Önizlemeyi kapat";dress(button);
  });
  button.setAttribute("aria-expanded","false");
  box.hidden=tools.hidden=true;
  (place||form.querySelector(".actions")).append(button);
  form.append(tools,box);
  // Form değişince yalnızca açık önizlemeyi yeniler.
  // Çağıran: attachMock.
  const update=()=>formMocks.get(id)?.update();
  form.addEventListener("input",update);
  form.addEventListener("change",update);
  formMocks.set("close:"+id,()=>{if(formMocks.has(id))button.click();});
}
// Sayı alanını okur ve boş değeri sıfırdan ayırır.
// Çağıran: sayfa açılışı.
const typed=input=>input.value===""?null:Number(input.value);
attachMock("sysProduct","market",(f,x)=>({values:{name:x.name.value,kind:x.kind.value,price:typed(x.price),days:typed(x.days),stock:typed(x.stock),sale:typed(x.sale)}}));
attachMock("sysCupNew","cup",(f,x)=>({channel:x.channel.value,values:{title:x.title.value,capacity:typed(x.capacity),prize:typed(x.prize),teams:x.teams.checked}}));
attachMock("sysFeed","feed",(f,x)=>({channel:x.channel.value,values:{platform:x.platform.value,target:x.target.value,role:x.role.value}}));
attachMock("sysStar","star",(f,x)=>({channel:x.channel.value,values:{stars:typed(x.stars)}}));
attachMock("announce","announce",()=>{
  const due=new Date(el("due").value).getTime();
  return {channel:el("target").value,values:{body:announcement(),lead:Number(el("lead").value),due:Number.isFinite(due)?Math.floor(due/1000):null}};
},el("announceActs"));
attachMock("talkForm","reply",()=>({channel:talkRow?.id,values:{body:el("talkBody").value}}),el("talkActs"));

// Önizleme sayfası
// Botun mesaj örnekleri listesini açar. Geniş ekranda son bakılan veya ilk örneği hazırlar.
// Çağıran: manage.js loadPage, #arrShow.onclick.
// Kullandığı: icons.js mark, manage.js call, manage.js press, manage.js group, openMock.
async function loadGallery(){
  galleryRows??=(await call("mock",{kind:"list"})).gallery;
  el("galleryRows").replaceChildren(...galleryRows.flatMap(([section,rows])=>[item("h3",section),group("galleryGrid",...rows.map(([key,icon,title,text])=>{
    const card=press("",()=>openMock(key),"memberRow");
    card.dataset.mock=key;
    card.append(mark(icon,"face"),group("grow",item("strong",title),item("small",text)));
    return card;
  }))]));
  // Dar ekranda önizleme ayrı pencerede açılır.
  if(!matchMedia("(max-width:900px)").matches)openMock(galleryKey||galleryRows[0][1][0][0]);
}
// Seçilen mesaj örneğini açar, örnek üye değiştirmeyi ve ilgili ayara gitmeyi sağlar.
// Çağıran: loadGallery, #arrShow.onclick.
// Kullandığı: app.js show, icons.js dress, manage.js call, manage.js press, manage.js group,
// manage.js control ve 3 yer daha.
function openMock(key){
  const row=galleryRows.flatMap(([,rows])=>rows).find(r=>r[0]===key);
  if(!row)return;
  const [,icon,title,text,page]=row,small=matchMedia("(max-width:900px)").matches;
  galleryKey=key;
  for(const node of document.querySelectorAll("#galleryRows [data-mock]"))node.setAttribute("aria-current",String(node.dataset.mock===key));
  const box=item("div","","mock"),who=control({key:"member",label:"Örnek üye",kind:"member",hint:"Boş bırakırsan mesaj senin adınla gösterilir."},galleryMember[0]),turn=++showRun;
  const field=who.node.querySelector("input");
  field.value=galleryMember[1];
  // Örneği seçilen üye için yeniden hazırlar.
  // Çağıran: settleMember, openMock.
  // Kullandığı: icons.js dress, manage.js call, drawMock.
  const refresh=async()=>{
    box.classList.add("loading");
    try{
      const {mock}=await call("mock",{kind:key,...(galleryMember[0]?{member:galleryMember[0]}:{})});
      if(turn===showRun)box.replaceChildren(...drawMock(mock));
    }catch(err){if(turn===showRun)box.replaceChildren(dress(item("p","⚠️ "+err.message,"mockProblem")));}
    box.classList.remove("loading");
  };
  // Seçim, sonuç listesindeki düğmeye basınca veya alan boşaltılınca tamamlanır.
  // Üye seçimi tamamlanınca önizlemeyi yeniler. Yarım yazılmış ad için istek göndermez.
  // Çağıran: openMock.
  // Kullandığı: refresh.
  const settleMember=()=>{const id=who.read(),next=/^\d{1,19}$/.test(id)?id:"";if(next!==galleryMember[0]&&(next||!field.value.trim())){galleryMember=[next,next?field.value:""];refresh();}};
  who.node.addEventListener("click",()=>setTimeout(settleMember));
  field.addEventListener("input",()=>setTimeout(settleMember));
  const edit=page&&press("Ayarını düzenle →",()=>{el("sheet").close();if(page.startsWith("setup:"))openSetup(page.slice(6));else show(page);},"primary");
  const parts=[dress(item("h2",icon+" "+title)),item("p",text),who.node,mockTools(),box,group("deskActs",press("Yenile",refresh),edit)];
  if(small){memberId=null;el("sheetBody").replaceChildren(...parts);if(!el("sheet").open)el("sheet").showModal();}
  else el("galleryShow").replaceChildren(...parts);
  refresh();
}
// Karşılama düzenleyicisinden aynı mesajın tam önizlemesini açar.
// Kullandığı: app.js show, manage.js guard, loadGallery, openMock.
el("arrShow").onclick=()=>{galleryKey={dm:"hello"}[el("arrKind").value]||el("arrKind").value;show("previews");if(matchMedia("(max-width:900px)").matches)guard(loadGallery().then(()=>openMock(galleryKey)));};
// Oturum kapanınca canlı sayaçları, önizlemeleri ve üye verilerini temizler.
// Çağıran: manage.js resetManage.
// Kullandığı: askPreview, setupPreview.
function resetLive(){
  clearInterval(watchTimer);
  askPreview(null);setupPreview(null);
  for(const [id,close] of [...formMocks])if(id.startsWith("close:"))close();
  showRun++;
  watchTimer=watchData=galleryRows=null;watchMark=galleryKey="";watchKind="active";galleryMember=["",""];
  for(const id of ["watchTiles","watchRooms","watchRows","watchEmpty","watchTitle","watchMore","watchTime","watchVoice","galleryRows","galleryShow","liveStrip"])el(id).replaceChildren();
  el("liveStrip").hidden=true;
}
