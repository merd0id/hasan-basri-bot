// Açılır listeler. Sunucu bu dosyayı app.js sonuna ekler.
// Sayfadaki select öğeleri değeri tutmayı sürdürür. Fare veya klavyeyle açılınca tarayıcının kendi
// listesi yerine panelin aranabilir listesi gösterilir. Dokunmatikte telefonun seçicisi kalır.
const picker=item("div",""),pickerFind=document.createElement("input"),pickerList=item("div","");
let pickFor=null,pickRows=[],pickAt=-1,touched=false;
picker.id="picker";
picker.popover="manual";
pickerFind.type="search";
pickerFind.placeholder="Listede ara";
pickerFind.autocomplete="off";
pickerList.id="pickerList";
pickerList.tabIndex=-1;
pickerList.setAttribute("role","listbox");
pickerFind.setAttribute("aria-label","Listede ara");
pickerFind.setAttribute("role","combobox");
pickerFind.setAttribute("aria-expanded","true");
pickerFind.setAttribute("aria-controls","pickerList");
picker.append(pickerFind,pickerList);
// Bu sayıdan uzun listelerde arama kutusu çıkar.
const PICK_FIND=8;
// Büyük harf ve Türkçe karakter farkını aramada yok sayar.
// Çağıran: drawPicker, picker.onkeydown.
const plainText=text=>text.toLocaleLowerCase("tr-TR").normalize("NFD").replace(/\p{M}/gu,"").replaceAll("ı","i");
// Klavyeyle üzerinde durulan satırı işaretler ve görünür alana getirir.
// Çağıran: drawPicker, picker.onkeydown.
function pickMove(at,scroll=true){
  pickRows[pickAt]?.node.classList.remove("now");
  pickAt=at;
  const row=pickRows[at];
  for(const node of [pickerFind,pickerList])row?node.setAttribute("aria-activedescendant",row.node.id):node.removeAttribute("aria-activedescendant");
  row?.node.classList.add("now");
  if(scroll)row?.node.scrollIntoView({block:"nearest"});
}
// Listeyi aramaya uyan seçeneklerle çizer, kayıtlı seçimi işaretler.
// Çağıran: openPicker, pickerFind.oninput.
// Kullandığı: plainText, pickMove, closePicker.
function drawPicker(){
  const q=plainText(pickerFind.value.trim()),nodes=[];
  let heading="";
  pickRows=[];
  for(const option of pickFor.options){
    if(option.hidden||q&&!plainText(option.text).includes(q))continue;
    const parent=option.parentElement.tagName==="OPTGROUP"?option.parentElement.label:"";
    if(parent!==heading&&parent)nodes.push(item("div",parent,"pickGroup"));
    heading=parent;
    const node=item("div","","pickRow"),off=option.disabled||option.parentElement.disabled;
    node.append(item("span",option.text||"—"));
    node.id="pick"+option.index;
    node.setAttribute("role","option");
    node.setAttribute("aria-selected",String(option.selected));
    if(off)node.setAttribute("aria-disabled","true");
    else{
      const at=pickRows.length;
      // Fareyle üzerine gelinen satırı klavye satırıyla eşitler.
      // Kullandığı: pickMove.
      node.onmousemove=()=>{if(pickAt!==at)pickMove(at,false);};
      // Satırı seçer.
      // Kullandığı: choosePick.
      node.onclick=()=>choosePick(option);
      pickRows.push({node,option});
    }
    nodes.push(node);
  }
  pickerList.replaceChildren(...(nodes.length?nodes:[item("div","Eşleşen seçenek yok.","pickNone")]));
  pickAt=-1;
  const chosen=pickRows.findIndex(row=>row.option.selected);
  pickMove(q||chosen<0?(pickRows.length?0:-1):chosen);
}
// Seçimi asıl alana yazar. Sayfanın dinlediği olaylar tarayıcının kendi listesindeki gibi çalışır.
// Çağıran: drawPicker, picker.onkeydown.
// Kullandığı: closePicker.
function choosePick(option){
  const select=pickFor,changed=!option.selected;
  option.selected=true;
  closePicker(true);
  if(!changed||!select.isConnected)return;
  select.dispatchEvent(new Event("input",{bubbles:true}));
  select.dispatchEvent(new Event("change",{bubbles:true}));
}
// Listeyi alanın altına, yer yoksa üstüne yerleştirir.
// Çağıran: openPicker, sayfa açılışı.
function placePicker(){
  const box=pickFor.getBoundingClientRect(),gap=6,below=innerHeight-box.bottom-gap-8,above=box.top-gap-8;
  const up=below<240&&above>below;
  const width=Math.min(Math.max(box.width,220),innerWidth-16);
  picker.style.width=width+"px";
  picker.style.maxHeight=Math.min(360,up?above:below)+"px";
  picker.style.left=Math.max(8,Math.min(box.left,innerWidth-width-8))+"px";
  picker.style.top=up?"auto":box.bottom+gap+"px";
  picker.style.bottom=up?innerHeight-box.top+gap+"px":"auto";
}
// Listeyi verilen alan için açar. Pencere içindeki alanda listeyi o pencereye koyar, yoksa
// tarayıcı tıklamaları engeller.
// Çağıran: sayfa açılışı.
// Kullandığı: closePicker, drawPicker, placePicker.
function openPicker(select){
  closePicker();
  pickFor=select;
  (select.closest("dialog,[popover]")||document.body).append(picker);
  pickerFind.value="";
  pickerFind.hidden=select.options.length<=PICK_FIND;
  pickerList.setAttribute("aria-label",select.getAttribute("aria-label")||select.labels?.[0]?.firstChild?.textContent.trim()||"Seçenekler");
  select.setAttribute("aria-expanded","true");
  picker.showPopover();
  placePicker();
  drawPicker();
  (pickerFind.hidden?pickerList:pickerFind).focus({preventScroll:true});
}
// Açık listeyi kapatır, istenirse odağı alana geri verir.
// Çağıran: openPicker, choosePick, picker.onkeydown, resetForms, sayfa açılışı.
function closePicker(back=false){
  const select=pickFor;
  if(!select)return;
  pickFor=null;pickRows=[];pickAt=-1;
  select.removeAttribute("aria-expanded");
  if(picker.matches(":popover-open"))picker.hidePopover();
  pickerList.replaceChildren();
  picker.remove();
  if(back&&select.isConnected)select.focus({preventScroll:true});
}
// Oturum kapanınca açık listeyi ve içindeki adları kaldırır.
// Çağıran: manage.js resetManage.
// Kullandığı: closePicker.
const resetForms=()=>closePicker();
pickerFind.oninput=drawPicker;
// Ok tuşları, Enter, Escape ve harfle gezinme. Olay sayfanın kısayollarına ulaşmaz.
// Kullandığı: pickMove, choosePick, closePicker, plainText.
picker.onkeydown=e=>{
  e.stopPropagation();
  const last=pickRows.length-1,step={ArrowDown:1,ArrowUp:-1,PageDown:8,PageUp:-8}[e.key];
  if(e.key==="Escape"||e.key==="Tab"){e.preventDefault();closePicker(true);}
  else if(step){e.preventDefault();pickMove(Math.max(0,Math.min(last,pickAt+step)));}
  else if(pickerFind.hidden&&(e.key==="Home"||e.key==="End")){e.preventDefault();pickMove(e.key==="Home"?0:last);}
  else if(e.key==="Enter"||e.key===" "&&pickerFind.hidden){e.preventDefault();if(pickRows[pickAt])choosePick(pickRows[pickAt].option);}
  else if(pickerFind.hidden&&e.key.length===1&&!e.ctrlKey&&!e.metaKey&&!e.altKey){
    const starts=i=>plainText(pickRows[i].option.text).replace(/^[^\p{L}\p{N}]+/u,"").startsWith(plainText(e.key));
    for(let n=1;n<=pickRows.length;n++){const i=(pickAt+n)%pickRows.length;if(starts(i)){pickMove(i);break;}}
  }
};
document.addEventListener("pointerdown",e=>{touched=e.pointerType==="touch";},true);
document.addEventListener("mousedown",e=>{
  if(picker.contains(e.target))return;
  const select=e.target.closest?.("select"),same=select&&select===pickFor;
  closePicker(same);
  if(!select||touched||e.button||select.disabled||select.multiple){return;}
  e.preventDefault();
  if(!same){select.focus({preventScroll:true});openPicker(select);}
},true);
document.addEventListener("keydown",e=>{
  const select=e.target;
  if(select.tagName!=="SELECT"||select.multiple||e.ctrlKey||e.metaKey||!["Enter"," ","ArrowDown","ArrowUp","F4"].includes(e.key))return;
  e.preventDefault();
  openPicker(select);
});
// Sayfa kayınca liste alanı izler, alan ekrandan çıkınca kapanır.
// Kullandığı: placePicker, closePicker.
window.addEventListener("scroll",e=>{
  if(!pickFor||picker.contains(e.target))return;
  const box=pickFor.getBoundingClientRect();
  if(box.bottom<0||box.top>innerHeight)closePicker();
  else placePicker();
},true);
window.addEventListener("resize",()=>closePicker());
window.addEventListener("blur",()=>closePicker());
picker.addEventListener("focusout",e=>{if(pickFor&&e.relatedTarget&&!picker.contains(e.relatedTarget))closePicker();});
