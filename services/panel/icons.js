// Panelin tek ikon seti. Sunucudan gelen emojiler de aynı çizgi ikonlara çevrilir.
// Sunucu bu dosyayı app.js sonuna ekler. Discord önizlemelerindeki emojiler olduğu gibi kalır.
const glyphs={
  live:"M12 10a2 2 0 1 0 0 4 2 2 0 0 0 0-4M7.5 7.5a6.4 6.4 0 0 0 0 9m9-9a6.4 6.4 0 0 1 0 9M4.5 4.5a10.6 10.6 0 0 0 0 15m15-15a10.6 10.6 0 0 1 0 15",
  user:"M16 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0M4 21v-2a6 5 0 0 1 6-5h4a6 5 0 0 1 6 5v2",
  users:"M13 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0M2 21v-2a6 5 0 0 1 5-5h4a6 5 0 0 1 5 5v2M16 4.5q5 3.5 0 7M18.5 14.5q3.5 1.5 3.5 6.5",
  form:"M5 3h14v18H5zM9 9l2 2 4-4M9 16h6",
  ticket:"M3 6h18v4a2 2 0 0 0 0 4v4H3v-4a2 2 0 0 0 0-4zM14 6v2m0 3v2m0 3v2",
  gift:"M4 10h16v11H4zM2 6h20v4H2zM12 6v15M12 6C9 6 7 5 7 3s4-2 5 3c1-5 5-5 5-3s-2 3-5 3",
  hash:"M9 3 7 21M17 3l-2 18M4 8h17M3 16h17",
  home:"M3 11l9-8 9 8M5 9.5V21h5v-6h4v6h5V9.5",
  grid:"M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  eye:"M2 12q10-14 20 0-10 14-20 0M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6",
  globe:"M12 3a9 9 0 0 0 0 18 9 9 0 0 0 0-18M3 12h18M12 3c-5 5-5 13 0 18 5-5 5-13 0-18",
  gear:"M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M5 19l2-2M17 7l2-2",
  puzzle:"M4 4h5a3 3 0 1 1 6 0h5v5a3 3 0 1 0 0 6v5h-5a3 3 0 1 0-6 0H4v-5a3 3 0 1 1 0-6z",
  chart:"M5 20V10M11 20V4M17 20v-8M22 20H2",
  trend:"M3 17l6-6 4 4 8-9M15 6h6v6",
  book:"M5 3h15v18H5zM8 3v18M11 8h6m-6 4h4",
  chat:"M4 5h16v11H11l-5 4v-4H4zM8 9h8M8 12h5",
  sliders:"M3 6h6m4 0h8M3 17h10m4 0h4M13 6a2 2 0 1 1-4 0 2 2 0 1 1 4 0M17 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0",
  server:"M3 4h18v6H3zM3 14h18v6H3zM7 7h1M7 17h1",
  megaphone:"M3 9h5l12-5v15L8 14H3zM6 14l2 7h4l-2-6",
  shield:"M12 2l9 4v5q0 7-9 11Q3 18 3 11V6zM8 12l3 3 5-6",
  block:"M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M5.7 5.7l12.6 12.6",
  bolt:"m14 2-11 12h7l-1 8 12-13h-8z",
  blocks:"M4 7h9m5 0h2M4 17h2m5 0h9M13 4h5v6h-5zM6 14h5v6H6z",
  terminal:"m4 6 6 6-6 6m9 0h7",
  clipboard:"M8 4H5v17h14V4h-3M8 2h8v4H8zM9 11h6M9 15h6",
  palette:"M12 3a9 9 0 0 0 0 18c5 0-2-6 4-6s6-12-4-12ZM7 12h.5M10 8h.5M15 8h.5",
  history:"M4 5v5h5M4.5 9.5a8.5 8.5 0 1 1-1 5M12 8v5l3 2",
  design:"M4 20l1-5L16 4l4 4L9 19zM13 7l4 4M14 20h6",
  trophy:"M7 4h10v6a5 5 0 0 1-10 0zM7 5H3v2a4 4 0 0 0 4 4M17 5h4v2a4 4 0 0 1-4 4M12 15v3M8 21h8v-3H8z",
  mask:"M4 5q8-3 16 0v7q-1 8-8 9-7-1-8-9zM8 10h2M14 10h2M8.5 15q3.5 2.5 7 0",
  headphones:"M4 14v-2a8 8 0 0 1 16 0v2M4 13h4v7H4zM16 13h4v7h-4z",
  link:"M10 14a4 4 0 0 0 6 0l3-3a4 4 0 0 0-6-6l-1 1M14 10a4 4 0 0 0-6 0l-3 3a4 4 0 0 0 6 6l1-1",
  cake:"M4 21V12h16v9zM4 16q2.7 2 5.3 0t5.3 0 5.4 0M12 12V8M12 3q2 2.5 0 4-2-1.5 0-4",
  dice:"M4 4h16v16H4zM8.5 8.5h.1M15.5 8.5h.1M12 12h.1M8.5 15.5h.1M15.5 15.5h.1",
  tag:"M3 3h9l9 9-9 9-9-9zM7.5 7.5h.1",
  wave:"M7 12V6a1.5 1.5 0 0 1 3 0v5-7a1.5 1.5 0 0 1 3 0v7-6a1.5 1.5 0 0 1 3 0v8l1-2a1.5 1.5 0 0 1 3 1l-3 6q-2 3-5 3-5 0-6-5l-2-5a1.5 1.5 0 0 1 3-1z",
  crown:"M3 7l5 5 4-7 4 7 5-5-2 11H5zM5 21h14",
  scroll:"M7 3h12v15a3 3 0 0 1-3 3H6a3 3 0 0 1-3-3v-1h10v1a3 3 0 0 0 3 3M7 3v14M10 8h6M10 12h6",
  lock:"M5 11h14v10H5zM8 11V7a4 4 0 0 1 8 0v4M12 15v2",
  unlock:"M5 11h14v10H5zM8 11V7a4 4 0 0 1 7.5-2M12 15v2",
  pencil:"M4 20l1-5L16 4l4 4L9 19zM13 7l4 4",
  search:"M10.5 4a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13M15.5 15.5 21 21",
  calendar:"M4 5h16v16H4zM4 10h16M8 2v5M16 2v5",
  siren:"M6 17v-5a6 6 0 0 1 12 0v5M4 21h16v-4H4zM12 2v2M3.5 5.5 5 7M20.5 5.5 19 7",
  alert:"M12 3 2 20h20zM12 10v4M12 17h.1",
  check:"M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M8 12l3 3 5-6",
  mute:"M4 9h4l5-5v16l-5-5H4zM17 9l5 6M22 9l-5 6",
  sound:"M4 9h4l5-5v16l-5-5H4zM16.5 8.5q3 3.5 0 7M19 5.5q6 6.5 0 13",
  mic:"M9 3h6v10a3 3 0 0 1-6 0zM5 11v1a7 7 0 0 0 14 0v-1M12 19v3",
  door:"M5 21V3h11v18M3 21h18M12.5 12h.1",
  gavel:"M13 3l7 7-3 3-7-7zM11.5 8.5 3 17l3 3 8.5-8.5M13 21h8",
  mail:"M3 5h18v14H3zM3 7l9 7 9-7",
  phoneOff:"M3 15q9-8 18 0l-2 3-4-2v-2q-3-1-6 0v2l-4 2z",
  coin:"M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M9 8h4a2 2 0 0 1 0 4H9zm0 4h5a2 2 0 0 1 0 4H9zM9 8v8M11.5 6v2M11.5 16v2",
  star:"M12 3l2.8 6 6.2.7-4.6 4.3 1.3 6.5L12 17.2 6.3 20.5 7.6 14 3 9.7 9.2 9z",
  dove:"M3 5q3 8 9 8V8a4 4 0 0 1 7-2l2 1-2 2v3a7 7 0 0 1-7 7H8l-3 2v-4Q2 12 3 5",
  pin:"M9 3h6l-1 7 4 4H6l4-4zM12 14v7",
  clip:"M20 11l-8 8a5 5 0 0 1-7-7l8-8a3.5 3.5 0 0 1 5 5l-8 8a2 2 0 0 1-3-3l7-7",
  moon:"M20 14A8.5 8.5 0 1 1 10 4a7 7 0 0 0 10 10",
  sun:"M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5 19 19M5 19l1.5-1.5M17.5 6.5 19 5",
  camera:"M3 7h4l2-3h6l2 3h4v13H3zM12 10a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7",
  screen:"M3 4h18v13H3zM8 21h8M12 17v4",
  phone:"M7 2h10v20H7zM11 18h2",
  robot:"M5 8h14v11H5zM12 8V4M9 13h.1M15 13h.1M9.5 16h5M2 12v4M22 12v4",
  handshake:"M2 7l5-2 5 2 5-2 5 2v8l-4 1-6 5-6-5-4-1zM12 7l-4 5q2 2 4 0l5 4",
  medal:"M7 2l5 8 5-8M12 10a5.5 5.5 0 1 0 0 11 5.5 5.5 0 0 0 0-11M12 13.5v4",
  card:"M3 5h18v14H3zM8 9.5a2 2 0 1 0 0 4 2 2 0 0 0 0-4M5.5 16.5q2.5-2.5 5 0M14 10h4M14 14h4",
  cart:"M2 4h3l3 11h10l3-8H6M9 20h.1M17 20h.1",
  up:"M12 20V5M6 11l6-6 6 6",
  numbers:"M4 7l2-1v6M11 7q3-2 4 0t-4 5h4M4 17h16",
  dot:"M12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10",
  gamepad:"M7 7h10a5 5 0 0 1 5 6l-1 5q-3 1-5-3H8q-2 4-5 3l-1-5a5 5 0 0 1 5-6M7 10v4M5 12h4M16 11h.1M18 13h.1",
  archive:"M3 4h18v5H3zM5 9v12h14V9M10 13h4",
  tools:"M14 6a4 4 0 0 1 6-2l-3 3 1 2 3-2a4 4 0 0 1-6 5l-8 8-3-3 8-8a4 4 0 0 1 2-3",
  bell:"M6 16V11a6 6 0 0 1 12 0v5l2 2H4zM10 21h4",
  menu:"M4 7h16M4 12h16M4 17h16",
  trash:"M4 7h16M9 7V4h6v3M6 7l1 14h10l1-14M10 11v6M14 11v6",
  image:"M3 5h18v14H3zM3 16l5-5 4 4 3-3 6 5M15.5 9h.1",
  copy:"M9 9h11v12H9zM5 15H4V3h11v2",
  undo:"M9 14 4 9l5-5M4 9h9a6 6 0 0 1 0 12h-3",
  flag:"M5 22V3h13l-3 5 3 5H5",
  question:"M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M9.5 9.5q0-2.5 2.5-2.5t2.5 2.3q0 1.7-2.5 2.7v1.5M12 17h.1",
  spark:"M12 3q1 8 9 9-8 1-9 9-1-8-9-9 8-1 9-9",
  plus:"M12 5v14M5 12h14",
  casino:"M4 5h16v14H4zM9.3 5v14M14.7 5v14M2 9h2M20 12h2"
};
const emojiGlyphs={"🏆":"trophy","📝":"form","🎫":"ticket","🎭":"mask","🎧":"headphones","🔗":"link","🛡":"shield","📊":"chart","🎂":"cake","🎲":"dice","🏷":"tag","🎉":"gift","👋":"wave","🚫":"block","⚡":"bolt","🎨":"design","🧩":"blocks","⌨":"terminal","✦":"spark","📜":"scroll","🔐":"lock","👑":"crown","✏":"pencil","✅":"check","⬆":"up","⭐":"star","🎖":"medal","💌":"mail","📌":"pin","🔢":"numbers","🔴":"live","🚪":"door","🛒":"cart","🪙":"coin","🪪":"card","🔎":"search","🔍":"search","📣":"megaphone","📅":"calendar","🔒":"lock","🔓":"unlock","🚨":"siren","⚠":"alert","🔇":"mute","🔊":"sound","🔨":"gavel","🕊":"dove","📴":"phoneOff","🟢":"dot","⚫":"dot","🌙":"moon","⛔":"block","🎙":"mic","👁":"eye","👥":"users","📷":"camera","📺":"screen","🙉":"mute","💬":"chat","🤝":"handshake","☀":"sun","📱":"phone","🖥":"screen","✉":"mail","🎮":"gamepad","🎰":"casino","🏠":"home","📈":"trend","📋":"clipboard","🕘":"history","🗄":"archive","🛠":"tools","🗑":"trash","↩":"undo","⚑":"flag","📎":"clip","❓":"question","🤖":"robot"};
const leadingEmoji=/^(\p{Extended_Pictographic}|✦)\uFE0F?\s*/u;
// Adı verilen çizgi ikonu SVG olarak kurar. Bilinmeyen ad için yıldız ikonu kullanır.
// Çağıran: mark, dress, sayfa açılışı, home.js drawPins ve 4 yer daha.
function glyph(name){
  const svg=document.createElementNS("http://www.w3.org/2000/svg","svg"),path=document.createElementNS(svg.namespaceURI,"path");
  svg.setAttribute("viewBox","0 0 24 24");svg.setAttribute("aria-hidden","true");svg.classList.add("glyph");
  path.setAttribute("d",glyphs[name]||glyphs.spark);
  svg.append(path);
  return svg;
}
// Emoji veya ikon adını çizgi ikona çevir. Karşılığı olmayan emoji olduğu gibi yazılır.
// Panelde ve sunucudan gelen veride kullanılan emojiyi ortak ikon görünümüne çevirir.
// Çağıran: app.js moduleCard, app.js drawModules, app.js pageHeader, manage.js paintGuide ve 8 yer
// daha.
// Kullandığı: glyph.
function mark(icon,cls=""){
  const box=item("span","",cls),name=glyphs[icon]?icon:emojiGlyphs[icon.replace("\uFE0F","")];
  if(name){box.append(glyph(name));box.dataset.glyph=name;}
  else box.textContent=icon;
  box.setAttribute("aria-hidden","true");
  return box;
}
// Yazının başındaki emojiyi ikona çevir. Üye ve rol adı taşıyan öğelerde kullanma.
// Düğme ve başlıkların başındaki emojiyi, yazıyı bozmadan ikonla değiştirir.
// Çağıran: app.js paintOps, manage.js press, manage.js tag, manage.js drawTickets ve 11 yer daha.
// Kullandığı: glyph.
function dress(node){
  const first=node.firstChild;
  if(first?.nodeType!==3)return node;
  const m=leadingEmoji.exec(first.data),name=m&&emojiGlyphs[m[1]];
  if(!name)return node;
  first.data=first.data.slice(m[0].length);
  node.classList.add("dressed");
  node.prepend(glyph(name));
  return node;
}
for(const node of document.querySelectorAll("[data-icon]")){
  if(node.textContent.trim())node.classList.add("dressed");
  node.prepend(glyph(node.dataset.icon));
}
