// Site görünümü: palet, renkler, yazılar ve canlı önizleme. Sunucu bu dosyayı app.js sonuna ekler.
let lookData=null,lookWait=null,lookRun=0,lookReady=false,lookPhone=false,lookDark=matchMedia("(prefers-color-scheme:dark)").matches,lookSheet=null;

// Site görünümü formundaki alanı adıyla bulur.
// Çağıran: drawLook, readLook, markPalette.
const lookField=name=>el("lookForm").elements[name];
// Palet, tema, yazı, soru ve bölüm ayarlarını son kayıtla forma çizer.
// Çağıran: loadLook.
// Kullandığı: app.js settle, manage.js when, manage.js press, manage.js group, lookField,
// markPalette ve 3 yer daha.
function drawLook(){
  const {look,palettes,colors,modes,fields,sections,texts,faq,maxFaq,past,linked}=lookData,form=el("lookForm");
  // Ayarların bir bölümünü başlığı ve açıklamasıyla kutuya koyar.
  // Çağıran: drawLook.
  const card=(title,text,...nodes)=>{const box=document.createElement("article");box.append(item("h2",title),...(text?[item("p",text)]:[]),...nodes);return box;};
  // Açık veya koyu tema için seçim alanı kurar.
  // Çağıran: drawLook.
  const choice=(name,label,value)=>{
    const line=item("label","","field"),input=document.createElement("select");
    input.name=name;input.append(...modes.map(([id,title])=>new Option(title,id)));input.value=value;
    line.append(item("span",label),input);return line;
  };
  // Görünüm ayarı için açıklamalı onay kutusu kurar.
  // Çağıran: drawLook.
  const check=(name,label,value,hint="")=>{
    const line=item("label","","field check"),input=document.createElement("input"),words=item("span",label);
    input.type="checkbox";input.name=name;input.checked=value;
    if(hint)words.append(item("small",hint));
    line.append(input,words);return line;
  };
  // Paletler
  const swatches=group("lookPalettes",...palettes.map(([key,name,...tones])=>{
    const button=press("",()=>{colors.forEach(([id],i)=>{lookField("c-"+id).value=tones[i];});lookField("rgb").checked=key==="rgb";lookChanged();},"lookPalette");
    const dots=item("span","","lookDots");
    dots.append(...[tones[3],tones[0],tones[1],tones[2],tones[4]].map(color=>{const dot=item("i","");dot.style.background=color;return dot;}));
    button.dataset.tones=tones.join()+(key==="rgb");
    if(key==="rgb")dots.classList.add("rgb");
    button.append(dots,item("strong",name));
    return button;
  }));
  const pickers=group("lookColors",...colors.map(([id,label])=>{
    const line=item("label","","field"),input=document.createElement("input");
    input.type="color";input.name="c-"+id;input.value=look.colors[id];
    line.append(input,item("span",label));return line;
  }));
  // Yazılar
  const words=fields.map(([title,rows])=>{
    const fold=document.createElement("details");
    fold.append(item("summary",title),...rows.map(([key,label,limit,many])=>{
      const line=item("label","","field"),input=document.createElement(many?"textarea":"input");
      if(many)input.rows=limit>250?4:2;else input.type="text";
      input.name="t-"+key;input.maxLength=limit;input.value=look.texts[key]??texts[key];input.placeholder=texts[key].replace(/\n/g," ");
      line.append(item("span",label),input);return line;
    }));
    return fold;
  });
  // Sorular
  const list=item("div","");
  list.id="lookFaq";
  // Sık sorulan sorular listesine düzenlenebilir satır ekler.
  // Çağıran: drawLook.
  // Kullandığı: manage.js press, manage.js group, lookChanged, limit.
  const add=(question="",answer="")=>{
    const row=item("div","","lookQuestion"),q=document.createElement("input"),a=document.createElement("textarea");
    q.type="text";q.maxLength=150;q.value=question;q.placeholder="Soru";q.setAttribute("aria-label","Soru");
    a.rows=3;a.maxLength=900;a.value=answer;a.placeholder="Yanıt";a.setAttribute("aria-label","Yanıt");
    // Soru sırası veya sayısı değişince formu değişmiş sayar. Bu değişiklik alan değerlerinden tek
    // başına anlaşılmaz.
    // Çağıran: add.
    // Kullandığı: lookChanged, limit.
    const touch=()=>{form.dataset.touched="1";limit();lookChanged();};
    row.append(q,a,group("deskActs",press("↑ Yukarı",()=>{if(row.previousElementSibling){row.previousElementSibling.before(row);touch();}},"small"),press("Sil",()=>{row.remove();touch();},"small danger")));
    list.append(row);
  };
  const plus=press("+ Soru ekle",()=>{add();form.dataset.touched="1";limit();list.lastElementChild.querySelector("input").focus();});
  // Soru sınırına gelince ekleme düğmesini kapatır.
  // Çağıran: touch, drawLook.
  const limit=()=>{plus.disabled=list.childElementCount>=maxFaq;};
  for(const row of look.faq??faq)add(...row);
  limit();
  const questions=document.createElement("details");
  questions.append(item("summary","Sık sorulan sorular"),list,plus);
  form.replaceChildren(
    card("Palet","Birini seç veya renkleri kendin ayarla.",swatches,pickers,check("rgb","Renkler dönsün (RGB)",look.rgb,"Ana ve karşı renk sürekli değişir. Zemin renkleri senin seçtiğin gibi kalır."),press("Koyu zemini siyah, açık zemini beyaz yap",()=>{lookField("c-dark").value="#050506";lookField("c-light").value="#ffffff";lookChanged();},"small")),
    card("Açık ve koyu tema","Cihaza uy seçiliyse ziyaretçinin bilgisayarı koyuysa koyu, açıksa beyaz zemin görünür.",choice("mode","Tanıtım sitesi",look.mode),choice("panelMode","Web paneli",look.panelMode),check("panel","Paleti web panelinde de kullan",look.panel)),
    card("Yazılar","Boş bıraktığın alan ilk haline döner. `kod` ve [yazı](https://adres) kullanabilirsin.",...words,questions),
    card("Görünen bölümler","Kapattığın bölüm menüden de kalkar.",...sections.map(([id,label])=>check("s-"+id,label,!look.hide.includes(id)))),
    card("Eski görünümler",past.length?"Son "+past.length+" kayıt duruyor. Son kayıt: "+when(past[0][0])+" · "+past[0][1]:"Kaydettikçe önceki görünümler burada durur.",
      group("deskActs",past.length&&press("↩ Öncekine dön",()=>lookBack("undo")),press("İlk haline döndür",()=>lookBack("reset"),"danger"))));
  el("lookLink").hidden=linked;
  if(!linked)el("lookLink").replaceChildren(item("strong","Site bağlantısı kurulmadı"),item("span","Kaydettiğin görünüm saklanır ama siteye geçmez. VPS’te bir kez şu komutu çalıştır:"),item("code","bash /opt/hasan-basri-bot/current/deploy/setup-site.sh --tema"));
  settle("lookForm",()=>{drawLook();showLook();});
  markPalette();
}
// Formdaki bütün görünüm ayarlarını önizleme ve kayıt için tek nesnede toplar.
// Çağıran: #lookForm.onsubmit, showLook.
// Kullandığı: lookField.
function readLook(){
  // Adı aynı ön ekle başlayan alanları kısa adlarıyla toplar.
  // Çağıran: readLook.
  const pick=(prefix,read)=>Object.fromEntries([...el("lookForm").elements].filter(f=>f.name.startsWith(prefix)).map(f=>[f.name.slice(2),read(f)]));
  const shown=pick("s-",f=>f.checked);
  return {rgb:lookField("rgb").checked,colors:pick("c-",f=>f.value),mode:lookField("mode").value,panelMode:lookField("panelMode").value,panel:lookField("panel").checked,
    texts:pick("t-",f=>f.value),hide:Object.keys(shown).filter(id=>!shown[id]),
    faq:[...document.querySelectorAll(".lookQuestion")].map(row=>[row.querySelector("input").value,row.querySelector("textarea").value])};
}
// Seçili renklerle birebir eşleşen hazır paleti işaretler.
// Çağıran: drawLook, lookChanged.
// Kullandığı: lookField.
function markPalette(){
  const now=lookData.colors.map(([id])=>lookField("c-"+id).value).join()+lookField("rgb").checked;
  for(const button of document.querySelectorAll(".lookPalette"))button.setAttribute("aria-pressed",String(button.dataset.tones===now));
}
// Değişikliği kaydetme çubuğuna yansıtır ve kısa bekleyişten sonra önizlemeyi yeniler.
// Çağıran: drawLook, touch, sayfa açılışı.
// Kullandığı: app.js syncBar, markPalette, showLook.
function lookChanged(){
  markPalette();syncBar();
  clearTimeout(lookWait);
  lookWait=setTimeout(()=>showLook(),300);
}
// Önceki görünüme veya ilk hâline dönmeden önce onay ister.
// Çağıran: drawLook.
// Kullandığı: app.js held, manage.js ask, saveLook.
async function lookBack(op){
  if(held())return;
  const undo=op==="undo";
  ask({title:undo?"Önceki görünüme dönülsün mü?":"Site ilk haline dönsün mü?",text:undo?"Şu anki görünümün yerine bir önceki kayıt gelir.":"Renkler ve yazılar ilk haline döner. Şu anki görünüm eski görünümlerde kalır.",ok:undo?"Geri dön":"İlk haline döndür",danger:!undo},()=>saveLook({op}));
}
// Görünümü kaydeder, formu yeniden yükler ve panelin renklerini yeniler.
// Çağıran: lookBack, #lookForm.onsubmit.
// Kullandığı: manage.js call, manage.js say, paintPanel, loadLook.
async function saveLook(data){
  const {note}=await call("siteSave",data);
  baselines.delete("lookForm");
  await loadLook();
  paintPanel();
  say(note,6);
}
// Panelin kendi renkleri stil dosyasıyla gelir. Kayıttan sonra yenisini al.
// Panelin stil dosyasını yeniden yükler. Yenisi hazır olana kadar eskisi durduğu için ekran çıplak
// kalmaz.
// Çağıran: saveLook.
function paintPanel(){
  const old=document.querySelector('link[rel=stylesheet]'),next=old.cloneNode();
  next.href="/app.css?r="+Date.now();
  // Yeni stil yüklenince eskisini kaldırır.
  next.onload=()=>old.remove();
  old.after(next);
}
el("lookForm").addEventListener("input",lookChanged);
// Bütün görünüm formunu sayfadan ayrılmadan kaydeder.
// Kullandığı: manage.js guard, readLook, saveLook.
el("lookForm").onsubmit=e=>{e.preventDefault();guard(saveLook({op:"save",look:readLook()}));};

// Önizleme
// Kaydedilmemiş görünümü tanıtım sayfasının içinde gösterir. Yalnızca en son isteğin sonucunu
// kullanır.
// Çağıran: drawLook, lookChanged, drawLookBar, loadLook ve 1 yer daha.
// Kullandığı: manage.js call, readLook, fitLook.
async function showLook(){
  if(!lookData||el("look").hidden)return;
  const turn=++lookRun,frame=el("lookFrame"),fresh=!lookReady;
  try{
    const {mock}=await call("siteMock",{look:readLook(),mode:lookDark?"dark":"light",page:fresh,quiet:true});
    if(turn!==lookRun)return;
    if(fresh){
      await new Promise(done=>{frame.onload=done;frame.srcdoc=mock.page;});
      if(turn!==lookRun&&lookReady)return;
      lookReady=true;
      // Önizlemedeki bağlantılar paneli başka sayfaya götürmesin.
      frame.contentDocument.addEventListener("click",e=>{
        const link=e.target.closest("a");
        if(!link)return;
        e.preventDefault();
        const spot=link.getAttribute("href");
        if(spot.startsWith("#"))frame.contentDocument.getElementById(spot.slice(1))?.scrollIntoView();
      },true);
    }
    const inside=frame.contentDocument,sheet=new frame.contentWindow.CSSStyleSheet();
    sheet.replaceSync(mock.css);
    inside.adoptedStyleSheets=[sheet];
    for(const [key,body] of Object.entries(mock.texts)){const node=inside.querySelector(`[data-t="${key}"]`);if(node&&node.dataset.was!==body){node.innerHTML=body;node.dataset.was=body;}}
    const rows=[...inside.querySelectorAll("#sss .split>div:first-child details")],holder=rows[0]?.parentNode||inside.querySelector("#sss .split>div");
    if(holder.dataset.was!==mock.faq){rows.forEach(row=>row.remove());holder.insertAdjacentHTML("beforeend",mock.faq);holder.dataset.was=mock.faq;}
    el("lookNote").textContent=mock.notes.join(" ");
    fitLook();
  }catch(err){if(turn===lookRun)el("lookNote").textContent="⚠️ "+err.message;}
}
// Bilgisayar görünümü geniş çizilip kutuya sığdırılır.
// Telefon veya bilgisayar genişliğindeki önizlemeyi bulunan alana sığdırır.
// Çağıran: showLook, sayfa açılışı, drawLookBar.
function fitLook(){
  const stage=el("lookStage"),frame=el("lookFrame"),wide=lookPhone?390:1280,scale=Math.min(1,stage.clientWidth/wide);
  if(!stage.clientWidth)return;
  frame.style.width=wide+"px";
  frame.style.height=stage.clientHeight/scale+"px";
  frame.style.transform=`scale(${scale})`;
  frame.style.marginLeft=Math.max(0,(stage.clientWidth-wide*scale)/2)+"px";
}
new ResizeObserver(fitLook).observe(el("lookStage"));
// Önizlemenin cihaz ve tema düğmelerini seçili hâlleriyle çizer.
// Çağıran: loadLook, #lookOpen.onclick.
// Kullandığı: manage.js press, showLook, fitLook.
function drawLookBar(){
  // Seçili durumu ekran okuyucuya da bildiren düğme kurar.
  // Çağıran: drawLookBar.
  // Kullandığı: manage.js press.
  const chip=(text,on,act)=>{const button=press(text,act);button.setAttribute("aria-pressed",String(on));return button;};
  el("lookBar").replaceChildren(
    chip("🖥 Bilgisayar",!lookPhone,()=>{lookPhone=false;drawLookBar();fitLook();}),chip("📱 Telefon",lookPhone,()=>{lookPhone=true;drawLookBar();fitLook();}),
    chip("☀️ Açık",!lookDark,()=>{lookDark=false;drawLookBar();showLook();}),chip("🌙 Koyu",lookDark,()=>{lookDark=true;drawLookBar();showLook();}));
}
// Kayıtlı görünümü sunucudan alıp formu ve önizlemeyi açar. Yazılmakta olan formu korur.
// Çağıran: manage.js loadPage, saveLook.
// Kullandığı: app.js canFill, manage.js call, drawLook, showLook, drawLookBar.
async function loadLook(){
  lookData=(await call("site")).site;
  // Yazılmakta olan form yenilemede silinmesin.
  if(canFill("lookForm")||!el("lookForm").childElementCount)drawLook();
  drawLookBar();
  await showLook();
}
// Dar ekranda önizleme pencerede açılır. Pencere kapanınca yerine döner.
// Dar ekranda önizlemeyi pencereye taşır, pencere kapanınca eski yerine koyar.
// Kullandığı: showLook, drawLookBar.
el("lookOpen").onclick=()=>{
  lookPhone=true;drawLookBar();lookReady=false;memberId=null;
  el("sheetBody").replaceChildren(el("lookShow"));
  el("sheet").showModal();
  showLook();
  el("sheet").addEventListener("close",()=>{document.querySelector("#look .split").append(el("lookShow"));lookReady=false;},{once:true});
};
// Oturum kapanınca görünüm formunu ve önizlemeyi temizler.
// Çağıran: manage.js resetManage.
function resetLook(){
  clearTimeout(lookWait);lookRun++;lookData=null;lookReady=false;
  el("lookForm").replaceChildren();el("lookFrame").removeAttribute("srcdoc");el("lookNote").textContent="";
}
