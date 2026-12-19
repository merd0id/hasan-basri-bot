"use strict";
const categories=[
  [["yardım","Komut rehberi","Komutları konuya göre gez ve kullanım örneklerini gör."],["kayıt","Topluluğa katıl","Başvurunu gönder, durumunu takip et ve isim rengini seç."],["kullanıcıbilgi","Profiline bak","XP ilerlemeni, sunucu sıranı ve Basri Coin bakiyeni gör."]],
  [["oyuncuara","Takımını kur","Oyun arkadaşları aradığını sunucuya duyur."],["oda","Odanı yönet","Özel ses odanın ayarlarını düzenle."],["odadavet","Arkadaşını çağır","Arkadaşını özel odana davet et."]],
  [["seviye","İlerlemeni izle","Sıradaki seviyeye kaç XP kaldığını gör."],["günlük","Günlük ödül","Ödülünü al veya yeni ödüle kalan süreyi öğren."],["market","Marketi gez","Basri Coin ile alabileceğin ürünleri incele."]],
  [["kayıtlar","Başvuruları incele","Bekleyen başvuruları kayıt masasında değerlendir."],["filtre","Filtreleri yönet","Sohbet kurallarını ve engellenen alan adlarını düzenle."],["ayarlar","Kayıtları bağla","Log kanallarını seç ve izinleri denetle."]]
];
const cards=document.querySelector("#cards"), buttons=[...document.querySelectorAll(".tabs button")];
function show(n){
  buttons.forEach((b,i)=>b.setAttribute("aria-pressed",String(i===n)));
  cards.replaceChildren(...categories[n].map(([cmd,title,text])=>{
    const card=document.createElement("article");
    for(const [tag,val] of [["code","/"+cmd],["h3",title],["p",text]]){
      const node=document.createElement(tag);node.textContent=val;card.append(node);
    }
    return card;
  }));
}
buttons.forEach((b,i)=>b.addEventListener("click",()=>show(i)));show(0);
const login=new URLSearchParams(location.search).get("login");
if(login){
  const notice=document.querySelector("#notice");
  notice.textContent=login==="denied"?"Bu panel yalnızca Discord sunucusunun sahibine açık.":"Oturum sona erdi veya giriş tamamlanamadı. Discord ile tekrar giriş yapabilirsin.";
  notice.hidden=false;history.replaceState(null,"","/");
}
