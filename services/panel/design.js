// Görsel mesaj tasarımcısı. Mesaj Discord görünümünün üstünde düzenlenir.
// Sunucu bu dosyayı app.js sonuna ekler. Önizleme parçaları live.js'ten gelir.
const designTexts=["content","title","description","footer"];
const blankDesign=()=>({id:null,name:"",content:"",card:true,title:"",description:"",color:"#5865f2",footer:"",fields:[],buttons:[],image:"",imageId:null});
let designData=null,design=blankDesign(),designBase=blankDesign(),designInput=null;
const designText=d=>JSON.stringify([...designTexts.map(k=>d[k]),d.card,d.color,d.fields,d.buttons,d.image,d.imageId]);

async function loadDesigner(){
  const {designs}=await call("designs");
  designData=designs;
  drawDesignTargets();
  drawDesignRows();
  // Yarım kalan tasarım yenilemede silinmez.
  if(!isDirty("designForm")){settleDesign();drawDesign();}
}
function settleDesign(){
  designBase=structuredClone(design);
  settle("designForm",()=>{design=structuredClone(designBase);settleDesign();drawDesign();});
}
// Her değişiklikte kaydetme çubuğunu ve sayacı güncelle.
function designTouched(){
  const form=el("designForm");
  if(designText(design)===designText(designBase))delete form.dataset.touched;else form.dataset.touched=designText(design);
  const size=design.title.length+design.description.length+design.footer.length+design.fields.reduce((n,f)=>n+f.name.length+f.value.length,0);
  el("designSize").textContent="Kart "+number.format(size)+" / 6.000 karakter";
  el("designSize").classList.toggle("over",size>6000);
  syncBar();
}
diffMakers.designForm=()=>{
  const a=designBase,b=design,names={content:"Mesaj",title:"Başlık",description:"Açıklama",footer:"Alt yazı"};
  const rows=designTexts.filter(k=>a[k]!==b[k]).map(k=>[names[k],a[k],b[k]]);
  if(a.card!==b.card)rows.push(["Kart",a.card?"Açık":"Kapalı",b.card?"Açık":"Kapalı"]);
  if(a.color!==b.color)rows.push(["Kart rengi",a.color,b.color,true]);
  const list=(part,name,text)=>{if(JSON.stringify(a[part])!==JSON.stringify(b[part]))rows.push([name,a[part].map(text).join("\n"),b[part].map(text).join("\n")]);};
  list("fields","Alanlar",f=>f.name+": "+f.value);
  list("buttons","Düğmeler",x=>x.label+" → "+x.url);
  if(a.image!==b.image||a.imageId!==b.imageId)rows.push(["Görsel",a.image||a.imageId?"Var":"Yok",b.image||b.imageId?"Yeni görsel":"Yok"]);
  return rows;
};
el("designForm").onsubmit=e=>{e.preventDefault();saveDesign();};

// Dokununca yazı alanına dönen metin. Alandan çıkınca Discord biçimiyle çizilir.
function editable({value,label,placeholder,max,multi=false,cls=""},change){
  const box=item("div","","dcEdit "+cls);
  const shown=()=>{
    box.tabIndex=0;
    box.setAttribute("role","button");
    box.setAttribute("aria-label",label+(value?": "+value.slice(0,80):", boş")+". Düzenle");
    box.classList.toggle("blank",!value);
    box.replaceChildren(!value?item("span",placeholder):multi?discordText(value,{}):wrapText("div",value,{}));
  };
  const open=()=>{
    if(box.querySelector("textarea"))return;
    const input=document.createElement("textarea"),count=item("small","","dcCount");
    input.value=value;input.maxLength=max;input.rows=1;input.setAttribute("aria-label",label);
    const fit=()=>{input.style.height="auto";input.style.height=input.scrollHeight+"px";count.textContent=value.length+" / "+max;};
    input.oninput=()=>{value=multi?input.value:input.value.replace(/\n/g," ");change(value);fit();designTouched();};
    input.onkeydown=e=>{if(e.key==="Escape"||e.key==="Enter"&&!multi){e.preventDefault();input.blur();box.focus();}};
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
  box.onmousedown=e=>{if(e.button===0&&!box.querySelector("textarea")){e.preventDefault();open();}};
  box.onclick=open;
  box.onkeydown=e=>{if(e.target===box&&["Enter"," "].includes(e.key)){e.preventDefault();open();}};
  shown();
  return box;
}
const formats=[["K","Kalın","**","**"],["E","Eğik","*","*"],["A","Altı çizili","__","__"],["Ü","Üstü çizili","~~","~~"],["Kod","Kod","`","`"],["Gizli","Gizli metin","||","||"],["Alıntı","Alıntı","> ",""],["Bağlantı","Bağlantı","[","](https://)"]];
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
    button.onpointerdown=e=>e.preventDefault();
    button.title=name;button.setAttribute("aria-label",name);button.disabled=true;
    return button;
  }));
}

function drawDesign(){
  const d=design,limits=designData.limits,[name,avatar]=designData.bot;
  const field=(key,label,placeholder,cls,multi)=>editable({value:d[key],label,placeholder,max:limits[key],multi,cls},v=>{d[key]=v;});
  const body=group("dcBody",group("dcName",item("strong",name),item("span","UYG","dcApp"),item("small","bugün "+new Date().toLocaleTimeString("tr-TR",{timeStyle:"short"}))),field("content","Mesaj","Kartın üstünde görünecek mesaj","",true));
  const picture=item("div","","dcPicture");
  if(d.image||d.imageId){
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
function remove(label,act){
  const button=press("×",()=>{act();drawDesign();},"dcRemove");
  button.title=label;button.setAttribute("aria-label",label);
  return button;
}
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
function drawDesignCard(){
  const d=design,limits=designData.limits,check=item("label","","check"),box=document.createElement("input"),color=document.createElement("input"),file=document.createElement("input"),pick=item("label","","filePick");
  box.type="checkbox";box.checked=d.card;box.onchange=()=>{d.card=box.checked;drawDesign();};
  check.append(box,item("span","Mesajı kartla gönder"));
  color.type="color";color.value=d.color||"#5865f2";color.disabled=!d.card;color.setAttribute("aria-label","Kart rengi");
  color.oninput=()=>{d.color=color.value;const card=el("designMock").querySelector(".dcEmbed");if(card)card.style.borderLeftColor=d.color;designTouched();};
  const swatches=group("designColors",...["#5865f2","#2fa871","#f0b232","#e5484d","#eb6fa0","#9274ff","#25b7d3","#95a5a6"].map(tone=>{
    const button=press("",()=>{d.color=tone;drawDesign();});
    button.style.background=tone;button.disabled=!d.card;button.setAttribute("aria-label","Renk "+tone);button.setAttribute("aria-pressed",String(d.color===tone));
    return button;
  }),color);
  file.type="file";file.accept="image/png,image/jpeg,image/webp";file.className="srOnly";
  file.onchange=()=>{const f=file.files[0];file.value="";if(f)guard(shrink(f).then(data=>{if(design!==d)return;d.image=data;d.imageId=null;drawDesign();}));};
  pick.append(glyph("image"),item("span",d.image||d.imageId?"Görseli değiştir":"Görsel ekle"),file);
  const add=press("Alan ekle",()=>{d.card=true;d.fields.push({name:"",value:"",inline:d.fields.at(-1)?.inline??false});drawDesign();el("designMock").querySelector(".dcCell:last-child .dcEdit")?.click();}),button=press("Düğme ekle",()=>buttonForm(null));
  add.prepend(glyph("plus"));button.prepend(glyph("link"));
  add.classList.add("dressed");button.classList.add("dressed");
  add.disabled=d.fields.length>=limits.fields;button.disabled=d.buttons.length>=limits.buttons;
  el("designCard").replaceChildren(check,swatches,group("deskActs",pick,add,button));
}
// Görseli tarayıcıda küçült. Panel isteği sınırlı boyut kabul eder.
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
function drawDesignTargets(){
  const old=el("designTarget").value;
  el("designTarget").replaceChildren(new Option("Kanal seç",""),...designData.targets.map(([id,name])=>new Option("#"+name,id)));
  if(designData.targets.some(([id])=>id===old))el("designTarget").value=old;
}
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
function openDesign(t){
  if(held())return;
  const {id,name,image,updated,...body}=t;
  design={...blankDesign(),...structuredClone(body),id,name,imageId:image?id:null};
  settleDesign();drawDesign();drawDesignRows();
  if(matchMedia("(max-width:1000px)").matches)el("designStage").scrollIntoView({behavior:"smooth"});
}
// imageId kayıtlı şablonun görselini gösterir. Görsel tarayıcıya geri yüklenmez.
async function designBody(){
  const {id,name,image,imageId,...body}=design;
  if(image)return {design:body,image};
  if(imageId&&imageId!==id)return {design:body,image:(await call("design",{id:imageId})).image};
  return imageId?{design:body,keep:true}:{design:body};
}
function saveDesign(copy=false){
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
el("designSave").onclick=()=>saveDesign();
el("designCopy").onclick=()=>saveDesign(true);
el("designNew").onclick=()=>{if(held())return;design=blankDesign();settleDesign();drawDesign();drawDesignRows();};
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
function resetDesign(){
  designData=designInput=null;
  design=blankDesign();designBase=blankDesign();
  delete el("designForm").dataset.touched;
  for(const id of ["designMock","designCard","designRows","designTarget","designSize"])el(id).replaceChildren();
  el("designName").textContent="Yeni mesaj";
}
