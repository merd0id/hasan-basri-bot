// Görsel mesaj tasarımcısı. Mesaj Discord görünümünün üstünde düzenlenir.
// Sunucu bu dosyayı app.js sonuna ekler. Önizleme parçaları live.js'ten gelir.
const designTexts=["content","title","description","footer"];
// Boş mesaj taslağının bütün alanlarını verir. Yeni tasarım ve çıkıştaki temizlik aynı başlangıcı
// kullanır.
// Çağıran: sayfa açılışı, drawDesignRows, openDesign, #designNew.onclick ve 1 yer daha.
const blankDesign=()=>({id:null,name:"",content:"",card:true,title:"",description:"",color:"#5865f2",footer:"",fields:[],buttons:[],image:"",imageId:null});
let designData=null,design=blankDesign(),designBase=blankDesign(),designInput=null;
// Tasarımın içeriğini karşılaştırılabilir metne çevirir. Şablon adı içerik değişikliği sayılmaz.
// Çağıran: designTouched.
const designText=d=>JSON.stringify([...designTexts.map(k=>d[k]),d.card,d.color,d.fields,d.buttons,d.image,d.imageId]);

// Kanalları, sınırları ve kayıtlı şablonları sunucudan alıp tasarım sayfasını açar.
// Çağıran: manage.js loadPage.
// Kullandığı: app.js isDirty, manage.js call, settleDesign, drawDesign, drawDesignTargets,
// drawDesignRows.
async function loadDesigner(){
  const {designs}=await call("designs");
  designData=designs;
  drawDesignTargets();
  drawDesignRows();
  // Yarım kalan tasarım yenilemede silinmez.
  if(!isDirty("designForm")){settleDesign();drawDesign();}
}
// Şu anki tasarımı son kayıt kabul eder ve vazgeçince ona dönülmesini sağlar.
// Çağıran: loadDesigner, drawDesignRows, openDesign, run ve 1 yer daha.
// Kullandığı: app.js settle, drawDesign.
function settleDesign(){
  designBase=structuredClone(design);
  settle("designForm",()=>{design=structuredClone(designBase);settleDesign();drawDesign();});
}
// Her değişiklikte kaydetme çubuğunu ve sayacı güncelle.
// Değişen tasarımın kaydetme çubuğunu ve Discord'un 6000 karakterlik kart sayacını günceller.
// Çağıran: open, drawDesign, drawDesignCard.
// Kullandığı: app.js syncBar, designText.
function designTouched(){
  const form=el("designForm");
  if(designText(design)===designText(designBase))delete form.dataset.touched;else form.dataset.touched=designText(design);
  const size=design.title.length+design.description.length+design.footer.length+design.fields.reduce((n,f)=>n+f.name.length+f.value.length,0);
  el("designSize").textContent="Kart "+number.format(size)+" / 6.000 karakter";
  el("designSize").classList.toggle("over",size>6000);
  syncBar();
}
// Kaydetme penceresinde gösterilecek eski ve yeni tasarım farklarını hazırlar. Alanlar form öğesi
// olmadığı için ortak karşılaştırma yetmez.
diffMakers.designForm=()=>{
  const a=designBase,b=design,names={content:"Mesaj",title:"Başlık",description:"Açıklama",footer:"Alt yazı"};
  const rows=designTexts.filter(k=>a[k]!==b[k]).map(k=>[names[k],a[k],b[k]]);
  if(a.card!==b.card)rows.push(["Kart",a.card?"Açık":"Kapalı",b.card?"Açık":"Kapalı"]);
  if(a.color!==b.color)rows.push(["Kart rengi",a.color,b.color,true]);
  // Alan ve düğme listelerini okunur metne çevirip farkı ekler.
  // Çağıran: sayfa açılışı.
  const list=(part,name,text)=>{if(JSON.stringify(a[part])!==JSON.stringify(b[part]))rows.push([name,a[part].map(text).join("\n"),b[part].map(text).join("\n")]);};
  list("fields","Alanlar",f=>f.name+": "+f.value);
  list("buttons","Düğmeler",x=>x.label+" → "+x.url);
  if(a.image!==b.image||a.imageId!==b.imageId)rows.push(["Görsel",a.image||a.imageId?"Var":"Yok",b.image||b.imageId?"Yeni görsel":"Yok"]);
  return rows;
};
// Kaydetme çubuğundan gelen isteği şablon kaydına yönlendirir.
// Kullandığı: saveDesign.
el("designForm").onsubmit=e=>{e.preventDefault();saveDesign();};

// Dokununca yazı alanına dönen metin. Alandan çıkınca Discord biçimiyle çizilir.
// Önizlemedeki metni yerinde düzenlenebilir yapar. Kapalıyken Discord biçimini, açıkken ham metni
// gösterir.
// Çağıran: field, drawDesign.
// Kullandığı: live.js wrapText, live.js discordText, designTouched, drawDesignFormat.
function editable({value,label,placeholder,max,multi=false,cls=""},change){
  const box=item("div","","dcEdit "+cls);
  // Metnin çizilmiş, dokununca açılan hâlini gösterir.
  // Çağıran: open, editable.
  // Kullandığı: live.js wrapText, live.js discordText.
  const shown=()=>{
    box.tabIndex=0;
    box.setAttribute("role","button");
    box.setAttribute("aria-label",label+(value?": "+value.slice(0,80):", boş")+". Düzenle");
    box.classList.toggle("blank",!value);
    box.replaceChildren(!value?item("span",placeholder):multi?discordText(value,{}):wrapText("div",value,{}));
  };
  // Metnin yerine yazı alanını koyar ve biçim düğmelerini ona bağlar.
  // Çağıran: editable.
  // Kullandığı: designTouched, drawDesignFormat, shown.
  const open=()=>{
    if(box.querySelector("textarea"))return;
    const input=document.createElement("textarea"),count=item("small","","dcCount");
    input.value=value;input.maxLength=max;input.rows=1;input.setAttribute("aria-label",label);
    // Alanın yüksekliğini metne uydurup karakter sayacını yeniler.
    // Çağıran: open.
    const fit=()=>{input.style.height="auto";input.style.height=input.scrollHeight+"px";count.textContent=value.length+" / "+max;};
    // Yazılan metni taslağa işler. Tek satırlık alanlarda satır sonunu boşluğa çevirir.
    // Kullandığı: designTouched, fit.
    input.oninput=()=>{value=multi?input.value:input.value.replace(/\n/g," ");change(value);fit();designTouched();};
    // Escape ile alanı kapatır. Tek satırlık alanda Enter da aynı işi yapar.
    input.onkeydown=e=>{if(e.key==="Escape"||e.key==="Enter"&&!multi){e.preventDefault();input.blur();box.focus();}};
    // Alandan çıkınca metni yeniden Discord görünümüyle çizer.
    // Kullandığı: drawDesignFormat, shown.
    input.onblur=()=>{
      // Yeni açılan alan sırayı devraldıysa onu kapatma.
      if(designInput===input){designInput=null;drawDesignFormat();}
      shown();
    };
    box.removeAttribute("role");box.removeAttribute("aria-label");box.tabIndex=-1;
    box.classList.remove("blank");
    box.replaceChildren(input,count);
    designInput=input;
    input.focus();fit();
    drawDesignFormat();
  };
  // Açık olan alan kapanınca sayfa kayabilir. Tıklamanın bitmesini beklemeden aç.
  // Alanı tıklama tamamlanmadan açar.
  // Kullandığı: open.
  box.onmousedown=e=>{if(e.button===0&&!box.querySelector("textarea")){e.preventDefault();open();}};
  box.onclick=open;
  // Alanın klavyeyle de açılmasını sağlar.
  // Kullandığı: open.
  box.onkeydown=e=>{if(e.target===box&&["Enter"," "].includes(e.key)){e.preventDefault();open();}};
  shown();
  return box;
}
const formats=[["K","Kalın","**","**"],["E","Eğik","*","*"],["A","Altı çizili","__","__"],["Ü","Üstü çizili","~~","~~"],["Kod","Kod","`","`"],["Gizli","Gizli metin","||","||"],["Alıntı","Alıntı","> ",""],["Bağlantı","Bağlantı","[","](https://)"]];
// Kalın, eğik ve bağlantı gibi biçim düğmelerini kurar. Yazı alanı açık değilken onları kapatır.
// Çağıran: open, drawDesign.
// Kullandığı: manage.js say, manage.js press.
function drawDesignFormat(){
  if(el("designFormat").childElementCount){
    for(const button of el("designFormat").children)button.disabled=!designInput;
    return;
  }
  el("designFormat").replaceChildren(...formats.map(([text,name,before,after])=>{
    const button=press(text,()=>{
      const input=designInput;
      if(!input)return;
      const {selectionStart:a,selectionEnd:b}=input,chosen=input.value.slice(a,b);
      if(input.value.length+before.length+after.length>input.maxLength)return say("Bu bölümde yer kalmadı.");
      input.setRangeText(before+chosen+after,a,b,"end");
      if(!chosen)input.setSelectionRange(a+before.length,a+before.length);
      input.dispatchEvent(new Event("input"));
      input.focus();
    });
    // Düğmeye basmak yazı alanındaki seçimi kaldırmasın.
    // Düğmeye basılınca yazı alanının odağını ve seçimini korur.
    button.onpointerdown=e=>e.preventDefault();
    button.title=name;button.setAttribute("aria-label",name);button.disabled=true;
    return button;
  }));
}

// Tasarımı Discord mesajı gibi baştan çizer ve değişiklik durumunu günceller.
// Çağıran: loadDesigner, settleDesign, remove, buttonForm ve 5 yer daha.
// Kullandığı: manage.js call, manage.js press, manage.js group, manage.js photo, live.js
// cardPicture, designTouched ve 5 yer daha.
function drawDesign(){
  const d=design,limits=designData.limits,[name,avatar]=designData.bot;
  // Mesajın verilen metin alanını kendi sınırı ve etiketiyle kurar.
  // Çağıran: drawDesign.
  // Kullandığı: editable.
  const field=(key,label,placeholder,cls,multi)=>editable({value:d[key],label,placeholder,max:limits[key],multi,cls},v=>{d[key]=v;});
  const body=group("dcBody",group("dcName",item("strong",name),item("span","UYG","dcApp"),item("small","bugün "+new Date().toLocaleTimeString("tr-TR",{timeStyle:"short"}))),field("content","Mesaj","Kartın üstünde görünecek mesaj","",true));
  const picture=item("div","","dcPicture");
  if(d.image||d.imageId){
    // Kart görselini kaldırma düğmesiyle gösterir.
    // Çağıran: drawDesign.
    // Kullandığı: live.js cardPicture, remove.
    const show=data=>picture.replaceChildren(cardPicture(data),remove("Görseli kaldır",()=>{d.image="";d.imageId=null;}));
    if(d.image)show(d.image);
    else{
      picture.append(item("small","Görsel yükleniyor…"));
      const id=d.imageId;
      call("design",{id,quiet:true}).then(({image})=>{if(design===d&&d.imageId===id&&!d.image)show(image);}).catch(err=>picture.replaceChildren(item("small",err.message)));
    }
  }
  if(d.card){
    const card=item("div","","dcEmbed dcLive");
    if(d.color)card.style.borderLeftColor=d.color;
    card.append(field("title","Kart başlığı","Kart başlığı","dcTitle"),field("description","Kart açıklaması","Kart açıklaması","",true));
    card.append(group("dcFields",...d.fields.map((f,i)=>{
      const cell=group(f.inline?"dcCell":"dcCell wide"),side=press(f.inline?"Tam satır":"Yan yana",()=>{f.inline=!f.inline;drawDesign();},"small");
      cell.append(editable({value:f.name,label:"Alan başlığı",placeholder:"Alan başlığı",max:256,cls:"dcStrong"},v=>{f.name=v;}),editable({value:f.value,label:"Alan metni",placeholder:"Alan metni",max:1024,multi:true},v=>{f.value=v;}),group("dcTools",side,remove("Alanı sil",()=>d.fields.splice(i,1))));
      return cell;
    })));
    card.append(picture,field("footer","Alt yazı","Alt yazı","dcFoot"));
    body.append(card);
  }else body.append(picture);
  if(d.buttons.length)body.append(group("dcRow",...d.buttons.map((b,i)=>{
    const chip=group("dcButton s5",press(b.label+" ↗",()=>buttonForm(b),"plainLink"),remove("Düğmeyi sil",()=>d.buttons.splice(i,1)));
    return chip;
  })));
  el("designMock").replaceChildren(group("dcMessage",photo(avatar,name),body));
  el("designName").textContent=d.name||"Yeni mesaj";
  el("designCopy").hidden=!d.id;
  drawDesignFormat();
  drawDesignCard();
  designTouched();
}
// Alan, düğme veya görsel için küçük silme düğmesi kurar ve silince önizlemeyi yeniler.
// Çağıran: show, drawDesign.
// Kullandığı: manage.js press, drawDesign.
function remove(label,act){
  const button=press("×",()=>{act();drawDesign();},"dcRemove");
  button.title=label;button.setAttribute("aria-label",label);
  return button;
}
// Bağlantı düğmesinin yazısını ve adresini sorar. Yalnızca geçerli https adreslerini kabul eder.
// Çağıran: drawDesign, drawDesignCard.
// Kullandığı: manage.js ask, drawDesign.
function buttonForm(old){
  ask({title:old?"Düğmeyi düzenle":"Bağlantı düğmesi ekle",text:"Düğme, üyeyi yazdığın adrese götürür.",fields:[{key:"label",label:"Yazı",kind:"text",low:1,high:80,required:true},{key:"url",label:"Bağlantı",kind:"text",low:1,high:512,required:true,hint:"https:// ile başlamalı."}],values:old||{url:"https://"},ok:old?"Uygula":"Ekle"},async v=>{
    const next={label:v.label.trim(),url:v.url.trim()};
    let valid=false;
    try{valid=new URL(next.url).protocol==="https:"&&new URL(next.url).hostname.includes(".");}catch{/* Geçersiz adres aşağıda bildirilir. */}
    if(!next.label||!valid)throw Error("Bir yazı ve https:// ile başlayan geçerli bir adres gir.");
    if(old)Object.assign(old,next);else design.buttons.push(next);
    drawDesign();
  });
}
// Kart rengi, görsel, alan ve düğmeler
// Kart rengi, görsel, alan ve düğme ekleme araçlarını çizer. Sınıra ulaşan aracı kapatır.
// Çağıran: drawDesign.
// Kullandığı: icons.js glyph, manage.js guard, manage.js press, manage.js group, designTouched,
// drawDesign ve 2 yer daha.
function drawDesignCard(){
  const d=design,limits=designData.limits,check=item("label","","check"),box=document.createElement("input"),color=document.createElement("input"),file=document.createElement("input"),pick=item("label","","filePick");
  // Mesajın kartla mı düz metinle mi gönderileceğini değiştirir.
  // Kullandığı: drawDesign.
  box.type="checkbox";box.checked=d.card;box.onchange=()=>{d.card=box.checked;drawDesign();};
  check.append(box,item("span","Mesajı kartla gönder"));
  color.type="color";color.value=d.color||"#5865f2";color.disabled=!d.card;color.setAttribute("aria-label","Kart rengi");
  // Kart rengini önizlemeyi baştan kurmadan değiştirir.
  // Kullandığı: designTouched.
  color.oninput=()=>{d.color=color.value;const card=el("designMock").querySelector(".dcEmbed");if(card)card.style.borderLeftColor=d.color;designTouched();};
  const swatches=group("designColors",...["#5865f2","#2fa871","#f0b232","#e5484d","#eb6fa0","#9274ff","#25b7d3","#95a5a6"].map(tone=>{
    const button=press("",()=>{d.color=tone;drawDesign();});
    button.style.background=tone;button.disabled=!d.card;button.setAttribute("aria-label","Renk "+tone);button.setAttribute("aria-pressed",String(d.color===tone));
    return button;
  }),color);
  file.type="file";file.accept="image/png,image/jpeg,image/webp";file.className="srOnly";
  // Seçilen görseli küçültüp tasarıma ekler. Bu sırada başka tasarım açıldıysa sonucu kullanmaz.
  // Kullandığı: manage.js guard, drawDesign, shrink.
  file.onchange=()=>{const f=file.files[0];file.value="";if(f)guard(shrink(f).then(data=>{if(design!==d)return;d.image=data;d.imageId=null;drawDesign();}));};
  pick.append(glyph("image"),item("span",d.image||d.imageId?"Görseli değiştir":"Görsel ekle"),file);
  const add=press("Alan ekle",()=>{d.card=true;d.fields.push({name:"",value:"",inline:d.fields.at(-1)?.inline??false});drawDesign();el("designMock").querySelector(".dcCell:last-child .dcEdit")?.click();}),button=press("Düğme ekle",()=>buttonForm(null));
  add.prepend(glyph("plus"));button.prepend(glyph("link"));
  add.classList.add("dressed");button.classList.add("dressed");
  add.disabled=d.fields.length>=limits.fields;button.disabled=d.buttons.length>=limits.buttons;
  el("designCard").replaceChildren(check,swatches,group("deskActs",pick,add,button));
}
// Görseli tarayıcıda küçült. Panel isteği sınırlı boyut kabul eder.
// Görseli istek sınırına sığana kadar boyut ve kaliteyi düşürerek küçültür.
// Çağıran: drawDesignCard.
async function shrink(file){
  let image;
  try{image=await createImageBitmap(file);}catch{throw Error("PNG, JPEG veya WebP görseli seç.");}
  const canvas=document.createElement("canvas");
  try{
    for(const [side,quality] of [[1280,.84],[1280,.7],[1000,.72],[800,.7],[640,.65],[480,.6]]){
      const rate=Math.min(1,side/Math.max(image.width,image.height));
      canvas.width=Math.max(1,Math.round(image.width*rate));canvas.height=Math.max(1,Math.round(image.height*rate));
      const ctx=canvas.getContext("2d");
      // JPEG saydamlığı siyah gösterir.
      ctx.fillStyle="#fff";ctx.fillRect(0,0,canvas.width,canvas.height);
      ctx.drawImage(image,0,0,canvas.width,canvas.height);
      const data=canvas.toDataURL("image/jpeg",quality).split(",")[1];
      if(data.length<=170000)return data;
    }
  }finally{image.close();}
  throw Error("Görsel küçültülemedi. Daha küçük bir dosya seç.");
}

// Gönderme ve şablonlar
// Gönderilebilecek kanalları listeler ve önceki seçimi korur.
// Çağıran: loadDesigner.
function drawDesignTargets(){
  const old=el("designTarget").value;
  el("designTarget").replaceChildren(new Option("Kanal seç",""),...designData.targets.map(([id,name])=>new Option("#"+name,id)));
  if(designData.targets.some(([id])=>id===old))el("designTarget").value=old;
}
// Kayıtlı şablonları açma ve silme düğmeleriyle listeler.
// Çağıran: loadDesigner, openDesign, run, #designNew.onclick.
// Kullandığı: icons.js glyph, manage.js call, manage.js ago, manage.js press, manage.js group,
// manage.js empty ve 5 yer daha.
function drawDesignRows(){
  const rows=designData.templates;
  el("designRows").replaceChildren(...rows.map(t=>{
    const open=press("",()=>openDesign(t),"memberRow"),dot=item("span","","designDot");
    dot.style.background=t.card&&t.color?t.color:"#95a5a6";
    open.setAttribute("aria-current",String(design.id===t.id));
    open.append(dot,group("grow",item("strong",t.name),item("small",ago(t.updated)+(t.image?" · görselli":"")+(t.buttons.length?" · "+t.buttons.length+" düğme":""))));
    const bin=press("",()=>ask({title:t.name+" silinsin mi?",text:"Gönderilmiş mesajlar etkilenmez.",ok:"Şablonu sil",danger:true},async()=>{
      const {note,designs}=await call("designAct",{op:"delete",id:t.id});
      designData=designs;
      if(design.id===t.id){design.id=designBase.id=null;if(design.imageId){design=blankDesign();settleDesign();}drawDesign();}
      drawDesignRows();
      return note;
    }),"small");
    bin.append(glyph("trash"));bin.setAttribute("aria-label",t.name+" şablonunu sil");
    return group("designRow",open,bin);
  }));
  if(!rows.length)el("designRows").replaceChildren(empty("Kaydettiğin mesajlar burada durur."));
}
// Kayıtlı şablonu kopyalayarak düzenleyiciye açar. Kaydedilmemiş değişiklik varsa durur.
// Çağıran: drawDesignRows.
// Kullandığı: app.js held, blankDesign, settleDesign, drawDesign, drawDesignRows.
function openDesign(t){
  if(held())return;
  const {id,name,image,updated,...body}=t;
  design={...blankDesign(),...structuredClone(body),id,name,imageId:image?id:null};
  settleDesign();drawDesign();drawDesignRows();
  if(matchMedia("(max-width:1000px)").matches)el("designStage").scrollIntoView({behavior:"smooth"});
}
// imageId kayıtlı şablonun görselini gösterir. Görsel tarayıcıya geri yüklenmez.
// Tasarımı gönderilecek pakete çevirir. Değişmeyen görseli yeniden yüklemek yerine saklanmasını
// ister.
// Çağıran: run, #designSend.onclick.
// Kullandığı: manage.js call.
async function designBody(){
  const {id,name,image,imageId,...body}=design;
  if(image)return {design:body,image};
  if(imageId&&imageId!==id)return {design:body,image:(await call("design",{id:imageId})).image};
  return imageId?{design:body,keep:true}:{design:body};
}
// Şablonu günceller, yeni adla kaydeder veya kopyasını oluşturur.
// Çağıran: #designForm.onsubmit, #designSave.onclick, #designCopy.onclick.
// Kullandığı: manage.js call, manage.js say, manage.js guard, manage.js ask, settleDesign,
// drawDesign ve 2 yer daha.
function saveDesign(copy=false){
  // Kaydı sunucuya yazar ve gelen kimlikle düzenleyiciyi eşitler.
  // Çağıran: saveDesign.
  // Kullandığı: manage.js call, settleDesign, drawDesign, drawDesignRows, designBody.
  const run=async name=>{
    const old=copy?null:design.id,data=await designBody();
    if(copy&&data.keep){delete data.keep;data.image=(await call("design",{id:design.imageId})).image;}
    const {note,id,designs}=await call("designAct",{op:"save",name,...data,...(old?{id:old}:{})});
    designData=designs;
    const saved=designs.templates.find(t=>t.id===id);
    Object.assign(design,{id,name:saved.name,image:"",imageId:saved.image?id:null});
    settleDesign();drawDesign();drawDesignRows();
    return note;
  };
  if(design.id&&!copy)return guard(run(design.name).then(say));
  ask({title:copy?"Farklı kaydet":"Şablonu kaydet",fields:[{key:"name",label:"Şablon adı",kind:"text",low:1,high:60,required:true}],values:{name:copy?design.name+" (kopya)":""},ok:"Kaydet"},v=>run(v.name));
}
// Açık şablonu kaydeder.
// Kullandığı: saveDesign.
el("designSave").onclick=()=>saveDesign();
// Açık şablonu farklı adla kaydeder.
// Kullandığı: saveDesign.
el("designCopy").onclick=()=>saveDesign(true);
// Boş tasarım açar.
// Kullandığı: app.js held, blankDesign, settleDesign, drawDesign, drawDesignRows.
el("designNew").onclick=()=>{if(held())return;design=blankDesign();settleDesign();drawDesign();drawDesignRows();};
// Seçilen kanalı denetler ve onaydan sonra mesajı bot adına gönderir.
// Kullandığı: manage.js call, manage.js say, manage.js ask, designBody.
el("designSend").onclick=()=>{
  const target=el("designTarget"),channel=target.value;
  if(!channel){target.focus();return say("Önce kanal seç.");}
  ask({title:"Mesaj gönderilsin mi?",text:target.selectedOptions[0].text+" kanalına bot hesabından gider.",ok:"Gönder"},async()=>{
    const data=await designBody();
    if(data.keep)data.id=design.id;
    const {note}=await call("designAct",{op:"send",channel,...data});
    return note;
  });
};
// Tasarımı seçilen kanalda ileri bir tarihte yayımlanmak üzere takvime ekler.
// Kullandığı: manage.js call, manage.js say, manage.js ask, designBody, archive.js readMoment,
// archive.js writeMoment.
el("designPlan").onclick=()=>{
  const target=el("designTarget"),channel=target.value;
  if(!channel){target.focus();return say("Önce kanal seç.");}
  ask({title:"Mesajı planla",text:target.selectedOptions[0].text+" kanalına bot hesabından gider. Yayın takviminden zamanı değiştirebilir veya iptal edebilirsin.",fields:[{key:"name",label:"Takvimdeki ad",kind:"text",low:1,high:60,required:true},planField],values:{name:design.name||design.title.slice(0,60),due:writeMoment(Math.ceil(Date.now()/3600000+1)*3600)},ok:"Planla"},async v=>{
    const data=await designBody();
    if(data.keep)data.id=design.id;
    const {note}=await call("designAct",{op:"plan",channel,name:v.name,due:readMoment(v.due),...data});
    return note;
  });
};
// Oturum kapanınca tasarımı ve şablon listesini temizler.
// Çağıran: manage.js resetManage.
// Kullandığı: blankDesign.
function resetDesign(){
  designData=designInput=null;
  design=blankDesign();designBase=blankDesign();
  delete el("designForm").dataset.touched;
  for(const id of ["designMock","designCard","designRows","designTarget","designSize"])el(id).replaceChildren();
  el("designName").textContent="Yeni mesaj";
}
